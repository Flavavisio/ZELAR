"""Private single-home FP2 pilot. Python 3.11+."""
import hashlib, hmac, json, os, sqlite3, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import secrets
from urllib.request import Request, build_opener, HTTPRedirectHandler

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

import threading
from contextlib import closing

lock=threading.RLock()

class AqaraError(OSError):
    pass

def call_api(cfg,intent,data):
    payload=dict(intent=intent,data=data)
    api=cfg['api']
    headers=dict(appid=api['appid'],keyid=api['keyid'],
                 nonce=secrets.token_hex(12),time=str(int(time.time()*1000)))
    if not intent.startswith('config.auth.'):
        if not cfg.get('token'):
            raise ValueError()
        headers['accesstoken']=cfg['token']
    fields='&'.join(f'{k}={headers[k]}' for k in sorted(headers))
    headers['sign']=hashlib.md5((fields+api['appkey']).lower().encode()).hexdigest()
    headers['Content-Type']='application/json'
    req=Request('https://open-ger.aqara.com/v3.0/open/api',json.dumps(payload).encode(),headers)
    with build_opener(NoRedirect).open(req,timeout=10) as response:
        reply=json.load(response)
    if reply.get('code')!=0:
        raise AqaraError()
    return reply.get('result')

def persist(cfg,**values):
    # Private single-home store, scoped to this developer project.
    state={k:cfg.get(k) for k in ('token','refresh','expires','devices')}
    state.update(values)
    with closing(database(cfg['db'])) as db, db:
        db.execute('INSERT OR REPLACE INTO connection VALUES(?,?)',
                   (cfg['api']['appid'],json.dumps(state)))
    cfg.update(values)

def restore(cfg):
    with closing(database(cfg['db'])) as db:
        row=db.execute('SELECT state FROM connection WHERE project=?',(cfg['api']['appid'],)).fetchone()
        if row:
            cfg.update(json.loads(row[0]))

def save_grant(cfg,result,**extra):
    if not result['accessToken'] or not result['refreshToken'] or int(result['expiresIn'])<=0:
        raise ValueError()
    persist(cfg,token=result['accessToken'],refresh=result['refreshToken'],
            expires=time.time()+int(result['expiresIn']),**extra)

def refresh(cfg):
    if cfg.get('refresh') and time.time()+900>=cfg['expires']:
        result=call_api(cfg,'config.auth.refreshToken',dict(refreshToken=cfg['refresh']))
        save_grant(cfg,result)

def discover(cfg):
    found={}
    for page in range(1,21):
        rows=call_api(cfg,'query.device.info',dict(pageNum=page,pageSize=50))['data']
        for item in rows:
            if item.get('model')=='lumi.motion.agl001':
                found[item['did']]=item.get('name') or 'FP2'
        if len(rows)<50:
            break
    return found

def link_action(cfg,data):
    action=data['action']
    now=time.time()
    if action=='send':
        email=data['email'].strip()
        if not email or '@' not in email or len(email)>254 or now<cfg.get('_retry',0):
            raise ValueError()
        cfg['_retry']=now+60
        call_api(cfg,'config.auth.getAuthCode',dict(account=email,accountType=0,accessTokenValidity='7d'))
        cfg['_pending']=(email,now+600)
        return {'message':'Código enviado. Usa o e-mail mais recente.'}
    if action=='verify':
        email,until=cfg.get('_pending',('',0))
        code=data['code'].strip()
        if now>=until or not code or len(code)>32:
            raise ValueError()
        result=call_api(cfg,'config.auth.getToken',dict(account=email,accountType=0,authCode=code))
        # Never silently transfer device access to a newly authorised account.
        save_grant(cfg,result,devices={})
        cfg.pop('_pending',None)
        cfg.pop('_found',None)
        cfg['_sync']='Seleciona o sensor.'
        return {'message':'Conta autorizada. Pesquisa os FP2.'}
    refresh(cfg)
    if action=='find':
        found=discover(cfg)
        cfg['_found']=found
        return {'items':found,'message':'Escolhe o FP2.' if found else 'Nenhum FP2 encontrado na Europa.'}
    if action=='bind':
        did=data['device']
        room=data['room'].strip()
        if did not in cfg.get('_found',{}) or not 1<=len(room)<=60:
            raise ValueError()
        devices=dict(cfg['devices'])
        devices[did]=dict(model='lumi.motion.agl001',room=room)
        persist(cfg,devices=devices)
        cfg['_sync']='A aguardar leitura.'
        return {'message':'FP2 associado. A primeira consulta pode demorar um minuto.'}
    raise ValueError()

def sync(cfg):
    refresh(cfg)
    ids=[d for d,s in cfg['devices'].items() if s.get('model')=='lumi.motion.agl001']
    if not ids or not cfg.get('token'):
        return
    resources=[dict(subjectId=d,resourceIds=['3.51.85','4.31.85','14.49.85','14.57.85']) for d in ids]
    rows=call_api(cfg,'query.resource.value',dict(resources=resources))
    reports=[dict(r,time=r['timeStamp'],statusCode=0) for r in rows
             if r.get('subjectId') in ids and r.get('timeStamp') and r.get('value') is not None]
    with closing(database(cfg['db'])) as db:
        receive(db,cfg,dict(msgType='resource_report',msgId='poll',data=reports))
    cfg['_sync']='Consulta efetuada às '+time.strftime('%H:%M:%S',time.gmtime())+' UTC' if reports else 'Aqara sem leituras.'

def worker(cfg):
    while True:
        try:
            with lock:
                sync(cfg)
        except Exception:
            cfg['_sync']='Falha na consulta. Verifica a ligação e a autorização.'
        time.sleep(60)

def apply_settings(cfg,device,position,mode):
    if cfg['devices'][device].get('model')!='lumi.motion.agl001':
        raise ValueError()
    walls={'wall':'1','left':'2','right':'3'}
    if position not in (*walls,'ceiling') or mode not in ('1','3','5'):
        raise ValueError()
    if (mode=='5') != (position=='ceiling'):
        raise ValueError()
    resources=[dict(resourceId='14.49.85',value=mode)]
    if position in walls:
        resources.append(dict(resourceId='14.57.85',value=walls[position]))
    call_api(cfg,'write.resource.device',[dict(subjectId=device,resources=resources)])
    return int(time.time()*1000)

def installations(db,cfg):
    result=[]
    for device,s in cfg['devices'].items():
        if s.get('model')!='lumi.motion.agl001':
            continue
        row=db.execute('SELECT position,mode,sent FROM setup WHERE device=?',(device,)).fetchone()
        position,mode,sent=row or ('','',0)
        def reported(resource):
            val=db.execute('SELECT val FROM reports WHERE device=? AND resource=? AND stamp>=? ORDER BY stamp DESC,rowid DESC LIMIT 1',(device,resource,sent)).fetchone()
            return val[0] if val else None
        result.append(dict(device=device,room=s['room'],position=position,mode=mode,
                           reported=reported('14.49.85'),wall=reported('14.57.85')))
    return result

def signature(headers, secret):
    fields = '&'.join(f'{k}={headers[k]}' for k in ('appkey','nonce','time','token'))
    return hashlib.md5((fields + secret).lower().encode()).hexdigest()

def verified(h, cfg):
    try:
        return (bool(h['nonce']) and abs(int(h['time']) - time.time()*1000) < 300000
                and hmac.compare_digest(h['token'], cfg['token'])
                and hmac.compare_digest(h['appkey'], cfg['appkey'])
                and hmac.compare_digest(signature(h,cfg['secret']), h['sign'].lower()))
    except (TypeError, ValueError, KeyError, AttributeError):
        return False

def database(path):
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE IF NOT EXISTS connection(project TEXT PRIMARY KEY,state TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS reports(mid TEXT, device TEXT, resource TEXT, stamp INTEGER, val TEXT, PRIMARY KEY(mid,device,resource,stamp,val))')
    db.execute("CREATE TABLE IF NOT EXISTS setup(device TEXT PRIMARY KEY, position TEXT, mode TEXT, sent INTEGER)")
    return db

def receive(db, cfg, body):
    if not isinstance(body,dict) or not body.get('msgType'):
        raise ValueError()
    if body['msgType'] != 'resource_report':
        return
    if not isinstance(body.get('data'),list) or not isinstance(body.get('msgId'),str) or not body['msgId']:
        raise ValueError()
    now = int(time.time()*1000)
    with db:
        for item in body['data']:
            if not isinstance(item,dict) or item.get('statusCode') != 0:
                continue
            device = item['subjectId']
            if device not in cfg['devices']:
                continue
            stamp = int(item['time'])
            if not now-7*86400000 <= stamp <= now+30000:
                continue
            db.execute('INSERT OR IGNORE INTO reports VALUES(?,?,?,?,?)',
                       (body['msgId'], device, item['resourceId'], stamp, str(item['value'])))
        db.execute('DELETE FROM reports WHERE stamp < ?', (now-7*86400000,))

FP2 = {
    'presence': dict(id='3.51.85',on='1',off='0'),
    'fall': dict(id='4.31.85',on='1',off='0',suspected='2')
}

def snapshot(db,cfg):
    events, channels, raw = [], [], []
    for device, sensor in cfg['devices'].items():
        room = sensor['room']
        for kind in ('presence','fall'):
            rule = sensor.get(kind, FP2[kind] if sensor.get('model')=='lumi.motion.agl001' else None)
            last = None
            if rule:
                rows = db.execute('SELECT stamp,val FROM reports WHERE device=? AND resource=? AND val IN (?,?,?) ORDER BY stamp DESC,rowid DESC LIMIT 30',
                                  (device,rule['id'],rule['on'],rule['off'],rule.get('suspected') if kind=='fall' else None))
                for stamp,val in rows:
                    event = dict(room=room,kind=kind,time=stamp,on=val!=rule['off'],suspected=kind=='fall' and val==rule.get('suspected'))
                    events.append(event)
                    last = last or event
            channels.append(dict(room=room,kind=kind,mapped=bool(rule),last=last))
        for rid,stamp,val in db.execute('SELECT resource,stamp,val FROM reports WHERE device=? ORDER BY stamp DESC,rowid DESC LIMIT 20',(device,)):
            raw.append([room,rid,stamp,val[:80]])
    events.sort(key=lambda e:e['time'],reverse=True)
    return dict(sync=cfg.get('_sync',''),sensors=installations(db,cfg),enabled=bool(cfg.get('api')),channels=channels,events=events[:30],raw=raw)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass

    def send(self,status,data=None):
        self.send_response(status)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Type','application/json' if data is not None else 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode() if data is not None else Path(__file__).with_name('monitor.html').read_bytes())

    def do_GET(self):
        if self.path in ('/','/monitor.html'):
            return self.send(200)
        if self.path != '/api/state':
            return self.send(404,{})
        if not hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+config['viewer']).encode()):
            return self.send(401,{})
        db = database(config['db'])
        try:
            self.send(200,snapshot(db,config))
        finally:
            db.close()

    def do_POST(self):
        if self.path=='/api/link':
            admin=config.get('installer','')
            if not config.get('api') or len(admin)<32 or admin==config['viewer'] or not hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+admin).encode()):
                return self.send(403,{})
            try:
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=2048:
                    raise ValueError()
                data=json.loads(self.rfile.read(size))
                with lock:
                    result=link_action(config,data)
            except AqaraError:
                return self.send(400,{'message':'Aqara recusou o pedido. Verifica o código mais recente e a conta europeia.'})
            except (ValueError,TypeError,KeyError,AttributeError):
                return self.send(400,{'message':'Verifica os campos. Para novo envio aguarda 60 segundos.'})
            except (OSError,sqlite3.Error):
                return self.send(502,{'message':'Falha de comunicação ou armazenamento.'})
            return self.send(200,result)
        if self.path == '/api/setup':
            admin=config.get('installer','')
            if not config.get('api') or len(admin)<32 or admin in (config['viewer'],config['token']) or not hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+admin).encode()):
                return self.send(403,{})
            try:
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=2048:
                    raise ValueError()
                data=json.loads(self.rfile.read(size))
                args=data['device'],data['position'],data['mode']
                sent=apply_settings(config,*args)
                db=database(config['db'])
                try:
                    with db:
                        db.execute('INSERT OR REPLACE INTO setup VALUES(?,?,?,?)',(*args,sent))
                finally:
                    db.close()
            except (ValueError,TypeError,KeyError):
                return self.send(400,{})
            except (OSError,sqlite3.Error):
                return self.send(502,{})
            return self.send(200,{'accepted':True})
        if self.path != '/aqara' or not all(config.get(k) for k in ('token','appkey','secret')) or not verified(self.headers,config):
            return self.send(403,{'code':1})
        try:
            size = int(self.headers.get('Content-Length',0))
            if not 0 < size <= 131072:
                raise ValueError()
            body = json.loads(self.rfile.read(size))
            db = database(config['db'])
            try:
                receive(db,config,body)
            finally:
                db.close()
        except (ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError,sqlite3.ProgrammingError):
            return self.send(400,{'code':1})
        self.send(200,{'code':0})

def initialise(folder):
    from getpass import getpass
    folder=Path(folder).expanduser().resolve()
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    api=dict(appid=input('App ID: ').strip(),keyid=getpass('Key ID: ').strip(),
             appkey=getpass('App Key: ').strip())
    if not all(api.values()):
        raise SystemExit('Faltam dados do projeto.')
    cfg=dict(api=api,direct=True,viewer=secrets.token_urlsafe(32),
             installer=secrets.token_urlsafe(32),db=str(folder/'zelar.sqlite'))
    with (folder/'config.json').open('x') as out:
        json.dump(cfg,out,indent=2)
    print('Configuração privada criada. Consulta viewer e installer no ficheiro local.')

if __name__ == '__main__':
    os.umask(0o077)
    import sys
    folder=Path.home()/'.zelar-fp2'
    if sys.argv[1:]==['--init']:
        initialise(folder)
        sys.exit(0)
    config=json.loads(Path(os.environ.get('ZELAR_CONFIG',folder/'config.json')).read_text())
    config.setdefault('devices',{})
    config.setdefault('token','')
    config.setdefault('secret','')
    config.setdefault('appkey','')
    if not all(config.get(k) for k in ('viewer','db')) or len(config['viewer'])<32 or config['viewer'] in [config[k] for k in ('token','appkey','secret')]:
        raise SystemExit('Configuração incompleta ou chave de leitura inválida')
    for s in config['devices'].values():
        if s.get('presence') and s.get('fall') and s['presence']['id']==s['fall']['id']:
            raise SystemExit('Recursos de queda e presença têm de ser distintos')
        for k in ('presence','fall'):
            if s.get(k) and (not s[k]['id'] or s[k]['on']==s[k]['off']):
                raise SystemExit('Verificar mapeamento')
    if config.get('api'):
        restore(config)
        if config.get('direct'):
            threading.Thread(target=worker,args=(config,),daemon=True).start()
    database(config['db']).close()
    ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
