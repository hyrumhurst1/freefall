"""Offline regressions, including the Windows confirmation boundary."""
import base64
import http.client
import json
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock, patch

from freefall import folder, model
from freefall.__main__ import server, SLOT

# Valid 1x1 PNG header and image, no files or credentials required.
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIW2P4////fwAJ+wP9KobjigAAAABJRU5ErkJggg==')
TASK=dict(task='Find the file', png=PNG, width=1, height=1)
ONE=folder.File('Report.pdf', 100, 12, 43)
TWO=folder.File('Song.wav', 500, 14, 45)


class ModelTest(unittest.TestCase):
    def test_northcua_point_variants(self):
        single = ('<tool_call>\n<function>click>\n<parameter=x>\n433\n</parameter>\n'
                  '<parameter=y>\n544\n</parameter>\n</function>\n</tool_call>')
        self.assertEqual(model.point(single,1200,680),(520,370))
        self.assertEqual(model.point('```json\n[{"x":159,"y":533}]\n```',1200,680),(191,362))
        for unsafe in [single+single, single.replace('click','type'),single+' another action',
                       single.replace('544','1001'),'[{"x":2,"y":1},{"x":2,"y":1}]']:
            with self.assertRaises(model.ModelError):
                model.point(unsafe,1200,680)

    def test_protocol(self):
        for response in ('{"x":500,"y":750}','[500,750]','click(x=500, y=750)','(500,750)'):
            self.assertEqual(model.point(response,1200,680),(600,510))
        self.assertEqual(model.point('[1000,1000]',1200,680),(1199,679))

    def test_untrusted_model_never_runs_code(self):
        for response in ('[1,2,3]','[1001,2]','[-1,5]','[true,2]', 'null',
                         '[NaN,0]', 'click(5,5);print("bad")','{"x":1,"y":2,"run":"file"}'):
            with self.assertRaises(model.ModelError):
                model.point(response,1200,680)

    def test_png(self):
        model.validate_png(PNG,1,1)
        for params in ((PNG,10,1),(PNG,1,True),(b'bad',1,1)):
            with self.assertRaises(model.ModelError):
                model.validate_png(*params)

    @patch.dict(os.environ, {}, clear=True)
    @patch('freefall.model.chat', return_value=('[500,499]',{}))
    def test_local(self, chat):
        result = model.ground(**TASK)
        self.assertEqual(result['model'],'northcua-nano')
        self.assertEqual(chat.call_count,1)
        self.assertFalse(chat.call_args.kwargs['cloud'])

    @patch.dict(os.environ, {'OPENROUTER_API_KEY':'dummy',
        'FREEFALL_PLANNER_MODEL':'planner','FREEFALL_CLOUD_MODEL':'vision'}, clear=True)
    @patch('freefall.model.chat')
    def test_routes(self, chat):
        for mode in ('hybrid','cloud'):
            chat.reset_mock()
            chat.side_effect=[('Report.pdf',{}),('{"x":500,"y":700}',{})]
            result=model.ground(**TASK, mode=mode)
            planner,vision=chat.call_args_list
            self.assertTrue(planner.kwargs['cloud'])
            self.assertNotIn('image_url', repr(planner))
            self.assertEqual(vision.kwargs['cloud'],mode=='cloud')
            self.assertIn('data:image/png', repr(vision))
            self.assertEqual(len(result['steps']),2)
            self.assertEqual(result['plan'],'Report.pdf')

    @patch('freefall.model.chat')
    def test_no_remote_real_screens(self, chat):
        for source in ('folder','screenshot','other'):
            for mode in ('hybrid','cloud'):
                with self.assertRaises(model.ModelError):
                    model.ground(**TASK, mode=mode,source=source)
        chat.assert_not_called()

    @patch.dict(os.environ,{'FREEFALL_LOCAL_URL':'https://example.com/v1'})
    def test_no_remote_local_url(self):
        with self.assertRaises(model.ModelError):
            model.ground(**TASK)

    @patch.dict(os.environ,{'OPENROUTER_API_KEY':'dummy'},clear=True)
    @patch('http.client.HTTPConnection')
    def test_local_no_credentials_or_redirects(self, connection):
        conn=connection.return_value
        conn.getresponse.return_value.status=302
        with self.assertRaises(model.ModelError):
            model.ground(**TASK)
        conn.request.assert_called_once()
        self.assertNotIn('Authorization',conn.request.call_args.args[3])
        self.assertNotIn('dummy',str(conn.request.call_args))


class FolderTest(unittest.TestCase):
    def setUp(self):
        scan=patch('freefall.folder.scan', return_value=(ONE,TWO))
        self.scan=scan.start()
        self.addCleanup(scan.stop)
        self.folder=folder.Folder('practice')
        self.reveal=patch('freefall.folder.subprocess.Popen').start()
        self.addCleanup(patch.stopall)

    @patch.dict(os.environ,{'SystemRoot':'system'})
    def test_confirmed_selection_used_once(self):
        result=self.folder.propose(dict(x=470,y=300))
        self.assertEqual(result['name'],TWO.name)
        self.reveal.assert_not_called()
        self.folder.reveal(result['token'],result['name'])
        args=self.reveal.call_args.args[0]
        self.assertEqual(args[1],'/select,')
        self.assertEqual(Path(args[-1]).name,TWO.name)
        self.assertFalse(self.reveal.call_args.kwargs['shell'])
        with self.assertRaises(model.ModelError):
            self.folder.reveal(result['token'],result['name'])
        self.reveal.assert_called_once()

    def test_expired_selection(self):
        result=self.folder.propose(dict(x=470,y=300))
        with patch('freefall.folder.time.monotonic', return_value=1e30):
            with self.assertRaises(model.ModelError):
                self.folder.reveal(result['token'],result['name'])
        self.reveal.assert_not_called()

    def test_reordered_or_changed(self):
        result=self.folder.propose(dict(x=500,y=240))
        self.scan.return_value=(TWO,ONE)
        with self.assertRaises(model.ModelError):
            self.folder.reveal(result['token'],result['name'])
        self.reveal.assert_not_called()

    def test_reject_substitution(self):
        result=self.folder.propose(dict(x=500,y=240))
        with self.assertRaises(model.ModelError):
            self.folder.reveal(result['token'],TWO.name)
        self.reveal.assert_not_called()

    def test_reject_blank(self):
        for x,y in [(0,230),(640,274),(520,408),(1089,240)]:
            with self.assertRaises(model.ModelError):
                self.folder.propose(dict(x=x,y=y))
        self.reveal.assert_not_called()


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.server=server(0)
        self.thread=threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        self.thread.start()
        self.headers={'Origin':'http://'+self.server.authority,
                      'Content-Type':'application/json','X-Freefall':self.server.token}

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def send(self,path,data=None,headers=None):
        c=http.client.HTTPConnection(self.server.authority)
        try:
            c.request('GET' if data is None else 'POST',path,json.dumps(data),headers or self.headers)
            r=c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    @patch.dict(os.environ,{'OPENROUTER_API_KEY':'dummy-secret'})
    def test_static(self):
        self.assertEqual(self.send('/')[0],200)
        self.assertEqual(self.send('/../.env')[0],404)
        self.assertEqual(self.send('/geist.woff2')[0],200)
        self.assertNotIn(b'dummy-secret',self.send('/config')[1])

    def test_request_boundary(self):
        for field in ('Host','Origin','X-Freefall'):
            self.assertEqual(self.send('/preview',{},self.headers|{field:'wrong'})[0],403)
        self.assertEqual(self.send('/preview',{},self.headers|{'Content-Type':'text/plain'})[0],415)
        self.assertEqual(self.send('/reveal',{'confirm':True})[0],400)

    def test_companion_routes_require_loopback_auth(self):
        for path in ('/files/scan','/voice/start','/native/watch','/native/reference'):
            self.assertEqual(self.send(path,{},self.headers|{'Origin':'https://untrusted.invalid'})[0],403)

    @patch('freefall.__main__.voice.run',return_value={'listening': False})
    def test_interrupt_does_not_wait_for_planner(self, voice):
        files = self.server.files_task = Mock()
        files.run.return_value = {'cancelled':True}
        with SLOT:
            self.assertEqual(self.send('/native/plan',{})[0],409)
            self.assertEqual(self.send('/voice/poll',{})[0],200)
            self.assertEqual(self.send('/native/pause',{})[0],200)
            files.interrupt.assert_called_with('pause')
            voice.assert_called_with('stop',{})
            self.assertEqual(self.send('/files/cancel',{})[0],200)
        self.assertEqual(self.send('/voice/start',{})[0],400)
        self.assertEqual(self.send('/files/scan',{})[0],400)
        files.run.assert_called_once_with('cancel',{})
        self.assertEqual(self.send('/native/resume',{})[0],200)
        files.interrupt.assert_called_with('resume')
        self.assertEqual(self.send('/native/stop',{})[0],200)
        files.interrupt.assert_called_with('stop')

    @patch('freefall.__main__.ground', return_value={'x':0,'y':0})
    def test_opt_in(self, ground):
        data=dict(task='Find the file',mode='cloud',source='demo',width=1,height=1,
                  image=base64.b64encode(PNG).decode())
        self.assertEqual(self.send('/preview',data)[0],400)
        ground.assert_not_called()
        self.assertEqual(self.send('/preview',data|{'approve':True})[0],200)
        ground.assert_called_once()
