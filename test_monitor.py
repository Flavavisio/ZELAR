import unittest,time
from monitor import database,receive,snapshot,signature,verified

class Pilot(unittest.TestCase):
    def setUp(self):
        self.db=database(':memory:')
        self.cfg=dict(token='abc',appkey='key',secret='xyz',devices={'fp':dict(room='Sala',presence=dict(id='p',on='1',off='0'),fall=dict(id='f',on='1',off='0'))})
        self.t=int(time.time()*1000)

    def push(self,r,v='1',offset=0,device='fp',status=0):
        receive(self.db,self.cfg,dict(msgType='resource_report',msgId=str(offset),data=[
            dict(subjectId=device,resourceId=r,value=v,time=str(self.t+offset),statusCode=status)]))

    def test_duplicates_and_order(self):
        self.push('p');self.push('p');self.push('p','0',-1000)
        state=snapshot(self.db,self.cfg)
        self.assertEqual(len(state['events']),2)
        self.assertTrue(state['channels'][0]['last']['on'])
        self.assertIsNone(state['channels'][1]['last'])

    def test_filter(self):
        self.push('f',device='other');self.push('f',status=1);self.push('f','?');self.push('unknown')
        self.assertFalse(snapshot(self.db,self.cfg)['events'])

    def test_fall(self):
        self.push('f');self.push('f','0',100)
        self.assertEqual([e['on'] for e in snapshot(self.db,self.cfg)['events']],[False,True])

    def test_auth(self):
        h=dict(nonce='abc',time=str(self.t),appkey='key',token='abc')
        h['sign']=signature(h,'xyz')
        self.assertTrue(verified(h,self.cfg))
        h['nonce']='changed'
        self.assertFalse(verified(h,self.cfg))

    def test_http(self):
        import monitor, threading, tempfile, json, http.client
        with tempfile.TemporaryDirectory() as tmp:
            monitor.config=dict(self.cfg,db=tmp+'/test.db',viewer='v'*32)
            server=monitor.ThreadingHTTPServer(('127.0.0.1',0),monitor.Handler)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            client=http.client.HTTPConnection(*server.server_address,timeout=3)
            client.request('GET','/api/state')
            self.assertEqual(client.getresponse().status,401)
            h=dict(nonce='abc',time=str(self.t),appkey='key',token='abc')
            h['sign']=signature(h,'xyz')
            body=dict(msgType='resource_report',msgId='123',data=[dict(subjectId='fp',resourceId='f',value='1',time=str(self.t),statusCode=0)])
            client.request('POST','/aqara',json.dumps(body),h)
            self.assertEqual(json.load(client.getresponse()),{'code':0})
            client.request('GET','/api/state',headers={'Authorization':'Bearer '+'v'*32})
            self.assertEqual(json.load(client.getresponse())['events'][0]['kind'],'fall')

    def test_fp2_europe(self):
        self.cfg['devices']['fp']=dict(room='Sala',model='lumi.motion.agl001')
        self.push('3.51.85')
        self.push('4.31.85','2',1)
        self.push('3.51.85','0',2)
        self.push('4.31.85','9',3)
        presence,fall=snapshot(self.db,self.cfg)['channels']
        self.assertFalse(presence['last']['on'])
        self.assertTrue(fall['last']['suspected'])
        self.assertTrue(fall['last']['on'])
        self.push('4.31.85','1',4)
        event=snapshot(self.db,self.cfg)['events'][0]
        self.assertFalse(event['suspected'])
        self.assertTrue(event['on'])

    def test_setup(self):
        from monitor import apply_settings
        from unittest.mock import patch
        import json, io
        self.cfg.update(api=dict(appid='demo',keyid='fake',appkey='test'))
        self.cfg['devices']['fp']['model']='lumi.motion.agl001'
        with patch('monitor.build_opener') as opener:
            for pos,mode,count in [('ceiling','5',1),('left','3',2),('wall','1',2)]:
                opener.return_value.open.return_value=io.BytesIO(b'{"code":0}')
                apply_settings(self.cfg,'fp',pos,mode)
                request=opener.return_value.open.call_args.args[0]
                resources=json.loads(request.data)['data'][0]['resources']
                self.assertEqual(len(resources),count)
                self.assertEqual(resources[0]['value'],mode)
            with self.assertRaises(ValueError):
                apply_settings(self.cfg,'fp','wall','5')
            opener.return_value.open.return_value=io.BytesIO(b'{"code":123}')
            with self.assertRaises(OSError):
                apply_settings(self.cfg,'fp','wall','1')
