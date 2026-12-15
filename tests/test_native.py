"""Exercise consent, stale proposals and a real disposable Windows edit control."""
import ctypes
from contextlib import chdir
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock, skipUnless

from freefall.native import Session, ModelError, win_editor


class NativePolicy(TestCase):
    def setUp(self):
        self.driver = mock.Mock()
        self.target = SimpleNamespace(root=1,label='Test')
        self.driver.scratch.return_value = self.target
        self.shot = dict(text='A private note', image=b'pixels',
                         rect=(180,120,0,0), selection=(0,0))
        self.driver.observe.side_effect = lambda t: self.shot.copy()
        self.driver.state.side_effect = lambda t: {k:self.shot[k] for k in ('text','selection','rect')}
        self.s = Session(self.driver)
        self.window = self.s.run('scratch',{})
        self.frame = self.s.run('observe',self.window)['frame']

    def plan(self, action='append', mode='direct', **extra):
        args = dict(frame=self.frame, mode=mode, action=action, text='more', task='Describe this')
        return self.s.run('plan',args|extra)

    def apply(self, plan, confirm=True):
        return self.s.run('apply',dict(confirm=confirm,token=plan['token']))

    def test_consent_required_once(self):
        plan = self.plan()
        with self.assertRaises(ModelError):
            self.apply(plan,False)
        with self.assertRaises(ModelError):
            self.apply(plan)
        self.driver.perform.assert_not_called()

    def test_no_text_overrides_and_no_replay(self):
        plan = self.plan()
        def apply(_,snapshot,proposal,guard):
            guard()
            self.assertEqual(proposal['after'],'A private notemore')
            self.shot['text'] = proposal['after']
            return ['Verified.']
        self.driver.perform.side_effect = apply
        result = self.s.run('apply',dict(confirm=True,token=plan['token'],text='injected'))
        self.assertEqual(result['text'],'A private notemore')
        with self.assertRaises(ModelError):
            self.apply(plan)

    def test_stale_text_and_window(self):
        for k,v in [('text','Other'),('image',b'changed'),('rect',(180,120,4,4)),('selection',(0,3))]:
            self.frame = self.s.run('observe',self.window)['frame']
            plan = self.plan('point' if k=='image' else 'append')
            self.shot[k] = v
            with self.assertRaises(ModelError):
                self.apply(plan)
        self.driver.perform.assert_not_called()

    def test_bad_postcondition(self):
        with self.assertRaisesRegex(ModelError,'changed after'):
            self.apply(self.plan())

    def test_pause_stop_and_timeout(self):
        plan = self.plan()
        self.s.run('pause',{})
        self.s.run('resume',{})
        with self.assertRaises(ModelError):
            self.apply(plan)
        self.frame = self.s.run('observe',self.window)['frame']
        plan = self.plan()
        with mock.patch('freefall.native.time.monotonic',return_value=1e20):
            with self.assertRaises(ModelError):
                self.apply(plan)
        self.s.run('stop',{})
        with self.assertRaises(ModelError):
            self.s.run('observe',self.window)
        self.driver.perform.assert_not_called()

    @mock.patch('freefall.model.chat')
    def test_no_accidental_sharing(self, chat):
        for action in ('answer','write','point','append'):
            for mode in ('hybrid','cloud'):
                with self.assertRaises(ModelError):
                    self.plan(action,mode)
        chat.assert_not_called()

    @mock.patch.dict(os.environ,{'OPENROUTER_API_KEY':'stub','FREEFALL_PLANNER_MODEL':'writer'},clear=True)
    @mock.patch('freefall.model.chat',return_value=('A checklist',{}))
    def test_answer_and_write_text_only(self, chat):
        response = self.plan('answer','cloud',approve=True)
        self.assertIsNone(response['token'])
        self.assertEqual(response['answer'],'A checklist')
        self.assertEqual(response['before'],response['after'])
        proposal = self.plan('write','hybrid',approve=True)
        self.assertEqual(proposal['after'],'A checklist')
        self.assertEqual(chat.call_count,2)
        for call in chat.call_args_list:
            self.assertIn(self.shot['text'],repr(call))
            self.assertNotIn('image_url',repr(call))
            self.assertTrue(call.kwargs['cloud'])
        self.driver.perform.assert_not_called()

    @mock.patch('freefall.model.chat')
    def test_stop_while_planning(self, chat):
        def stop(*args,**kwargs):
            self.s.run('stop',{})
            return 'obsolete text',{}
        chat.side_effect = stop
        with self.assertRaisesRegex(ModelError,'cancelled'):
            self.plan('write','local')
        self.assertIsNone(self.s.pending)

    def test_constraints(self):
        for action, text in [('append',''),('replace',' '),('replace','\0'),('append','a'*15000)]:
            with self.assertRaises(ModelError):
                self.plan(action,text=text)
        for action in ('send','run','delete','write','answer'):
            with self.assertRaises(ModelError):
                self.plan(action)


@skipUnless(os.name=='nt' and os.getenv('FREEFALL_TEST_PAD')=='1',
            'Set FREEFALL_TEST_PAD=1 to launch a disposable Windows editor.')
class ScratchIntegration(TestCase):
    def test_real_editor(self):
        s = Session()
        # MCP hosts commonly run from a project outside this checkout.
        with chdir(Path(__file__).resolve().parents[2]):
            window = s.run('scratch',{})
        target = s.windows[window['id']]
        w = win_editor
        try:
            frame = s.run('observe',window)
            for action,text,expected in [
                ('append','Hello 🌎\nWorld','Hello 🌎\nWorld'),
                ('find','World','Hello 🌎\nWorld'),
                ('replace','Reviewed\nVersion two','Reviewed\nVersion two'),
                ('point','','Reviewed\nVersion two')]:
                p = s.run('plan',dict(action=action,text=text,mode='direct',frame=frame['frame']))
                frame = s.run('apply',dict(token=p['token'],confirm=True))
                self.assertEqual(frame['text'], expected)
                self.assertTrue(frame['verified'])
                if action=='find':
                    self.assertEqual(w.selection(target),(10,15))
            self.assertEqual(w.read(target),'Reviewed\nVersion two')
        finally:
            # This editor belongs exclusively to this test and holds only its fixture.
            if w.owner(target.root)[0] == target.pid:
                blank = ctypes.create_unicode_buffer('')
                w.message(target.edit,0xC,0,ctypes.addressof(blank))
                w.message(target.root,0x10)
