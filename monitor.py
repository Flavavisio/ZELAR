"""Private single-home FP2 pilot. Python 3.11+."""
import hashlib, hmac, json, os, sqlite3, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import secrets
from urllib.request import Request, build_opener, HTTPRedirectHandler

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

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
    payload=dict(intent='write.resource.device',data=[dict(subjectId=device,resources=resources)])
    api=cfg['api']
    headers=dict(accesstoken=cfg['token'],appid=api['appid'],keyid=api['keyid'],
                 nonce=secrets.token_hex(12),time=str(int(time.time()*1000)))
    fields='&'.join(f'{k}={headers[k]}' for k in sorted(headers))
    headers['sign']=hashlib.md5((fields+api['appkey']).lower().encode()).hexdigest()
    headers['Content-Type']='application/json'
    req=Request('https://open-ger.aqara.com/v3.0/open/api',json.dumps(payload).encode(),headers)
    with build_opener(NoRedirect).open(req,timeout=10) as response:
        if json.load(response).get('code')!=0:
            raise OSError()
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
    return dict(sensors=installations(db,cfg),enabled=bool(cfg.get('api')),channels=channels,events=events[:30],raw=raw)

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
        if self.path != '/aqara'  or not verified(self.headers,config):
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

if __name__ == '__main__':
    os.umask(0o077)
    config = json.loads(Path(os.environ['ZELAR_CONFIG']).read_text())
    if not all(config.get(k) for k in ('token','appkey','secret','viewer','devices','db')) or len(config['viewer'])<32 or config['viewer'] in [config[k] for k in ('token','appkey','secret')]:
        raise SystemExit('Configuração incompleta ou chave de leitura inválida')
    for s in config['devices'].values():
        if s.get('presence') and s.get('fall') and s['presence']['id']==s['fall']['id']:
            raise SystemExit('Recursos de queda e presença têm de ser distintos')
        for k in ('presence','fall'):
            if s.get(k) and (not s[k]['id'] or s[k]['on']==s[k]['off']):
                raise SystemExit('Verificar mapeamento')
    database(config['db']).close()
    ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
