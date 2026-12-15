"""Reference approval, streaming observation and one-shot transfer checks."""
import ctypes
import os
from types import SimpleNamespace
from unittest import TestCase, mock, skipUnless

from freefall.native import Session, ModelError, win_editor


class TransferTests(TestCase):
    def setUp(self):
        self.driver = mock.Mock()
        self.s = Session(self.driver)
        self.docs = {1: 'Private destination', 2: 'Public source'}
        self.windows = [self.s.register(SimpleNamespace(root=i, label='Fixture')) for i in self.docs]
        self.dest, self.src = self.windows
        self.driver.read.side_effect = lambda t: self.docs[t.root]
        self.driver.state.side_effect = lambda t: dict(
            text=self.docs[t.root], selection=(0,0), rect=(100,120,0,0))
        self.driver.observe.side_effect = lambda t: dict(self.driver.state(t), image=b'pixels')
        self.driver.appended_range.side_effect = lambda t, before, after: (len(before)+1, len(after))
        self.driver.perform.side_effect = self.perform
        self.observed = self.s.run('watch', self.dest)
        self.ref = self.s.run('reference', self.src)['reference']

    def perform(self, target, state, plan, guard):
        guard()
        if plan['action'] == 'find':
            start, end = plan['range']
            self.assertEqual(state['text'][start:end], self.docs[1].split('\n',1)[1])
        else:
            self.assertEqual(plan['action'], 'append')
            self.docs[target.root] = plan['after']
        return [plan['action']]

    def plan(self, **overrides):
        msg = dict(mode='direct', action='transfer', task='Get tasks',
                   frame=self.observed['frame'], reference=self.ref, source=self.src['id'])
        return self.s.run('plan', msg|overrides)

    def apply(self, p):
        return self.s.run('apply', dict(token=p['token'], confirm=True))

    def tick(self):
        return self.s.run('tick', dict(watch=self.observed['watch']))

    def test_one_append_then_select(self):
        p = self.plan()
        self.assertFalse(self.tick()['changed'])
        self.driver.perform.assert_not_called()
        result = self.apply(p)
        self.assertEqual(self.docs[1], 'Private destination\nPublic source')
        self.assertEqual(self.docs[2], 'Public source')
        self.assertEqual(result['events'][-2:], ['append','find'])
        with self.assertRaises(ModelError):
            self.apply(p)
        with self.assertRaisesRegex(ModelError,'already'):
            self.plan(frame=result['frame'])
        self.assertEqual(self.driver.perform.call_count, 2)

    def test_changed_watch_invalidates_old_approval(self):
        p = self.plan()
        self.docs[1] += ' Updated'
        update = self.tick()
        self.assertTrue(update['changed'])
        self.assertEqual(update['text'],self.docs[1])
        with self.assertRaises(ModelError):
            self.apply(p)
        self.assertTrue(self.plan(frame=update['frame'])['token'])
        self.driver.perform.assert_not_called()

    def test_watch_expires_and_unwatch_preserves_pause(self):
        with mock.patch('freefall.native.time.monotonic',return_value=1e20):
            with self.assertRaisesRegex(ModelError,'expired'):
                self.tick()
        self.assertIsNone(self.s.frame)
        self.s.run('pause',{})
        self.assertTrue(self.s.run('unwatch',{})['paused'])

    def test_wrong_source_stale_or_stopped(self):
        for invalid in (dict(source=self.dest['id']),dict(reference='old')):
            with self.assertRaises(ModelError):
                self.plan(**invalid)
        p = self.plan()
        self.docs[2] = 'Changed'
        with self.assertRaisesRegex(ModelError,'source changed'):
            self.apply(p)
        self.observed = self.s.run('watch',self.dest)
        self.ref = self.s.run('reference', self.src)['reference']
        p = self.plan()
        self.s.run('stop',{})
        with self.assertRaises(ModelError):
            self.apply(p)
        with self.assertRaises(ModelError):
            self.tick()
        self.driver.perform.assert_not_called()

    @mock.patch('freefall.model.chat')
    def test_approval_stale_and_target_switch(self, chat):
        with self.assertRaises(ModelError):
            self.plan(mode='cloud')
        self.docs[2] += ' changed'
        with self.assertRaises(ModelError):
            self.plan(mode='cloud',approve=True)
        chat.assert_not_called()
        self.ref = self.s.run('reference',self.src)['reference']
        p = self.plan()
        self.s.run('observe',self.src)
        with self.assertRaises(ModelError):
            self.apply(p)
        self.assertIsNone(self.s.watch)
        self.driver.perform.assert_not_called()

    @mock.patch.dict(os.environ,{'OPENROUTER_API_KEY':'stub','FREEFALL_PLANNER_MODEL':'writer'},clear=True)
    @mock.patch('freefall.model.chat',return_value=('Transformed',{}))
    def test_consent_covers_only_source_and_task(self, chat):
        p = self.plan(mode='cloud',approve=True)
        self.assertIn('Public source', repr(chat.call_args))
        self.assertNotIn('Private destination', repr(chat.call_args))
        self.assertNotIn('image_url', repr(chat.call_args))
        self.assertEqual(p['after'], 'Private destination\nTransformed')
        self.driver.perform.assert_not_called()

    @mock.patch('freefall.model.chat')
    def test_stop_during_inference(self,chat):
        def stop(*a,**kw):
            self.s.run('stop',{})
            return 'stale',{}
        chat.side_effect = stop
        with self.assertRaisesRegex(ModelError,'cancelled'):
            self.plan(mode='local')
        self.assertIsNone(self.s.pending)
        self.driver.perform.assert_not_called()

    def test_stop_between_steps_never_retries_write(self):
        def stop(*args):
            outcome = self.perform(*args)
            self.s.run('stop',{})
            return outcome
        self.driver.perform.side_effect = stop
        p = self.plan()
        with self.assertRaisesRegex(ModelError, 'appended'):
            self.apply(p)
        self.assertEqual(self.driver.perform.call_count, 1)
        self.assertIsNone(self.s.pending)


@skipUnless(os.name=='nt' and os.getenv('FREEFALL_TEST_PAD')=='1',
            'Set FREEFALL_TEST_PAD=1 for two disposable native editors.')
class CrossWindowIntegration(TestCase):
    def test_native_transfer(self):
        s = Session()
        editors = []
        w = win_editor
        try:
            src = s.run('scratch',{})
            editors.append(s.windows[src['id']])
            dst = s.run('scratch',{})
            editors.append(s.windows[dst['id']])
            for window, text in ((src,'Call Maya 🌎\nOrder coffee'), (dst,'Todo')):
                note = s.run('observe',window)
                p = s.run('plan', dict(frame=note['frame'], mode='direct',action='append',text=text))
                s.run('apply',dict(token=p['token'],confirm=True))
            frame = s.run('watch',dst)
            r = s.run('reference',src)
            plan = s.run('plan',dict(action='transfer',mode='direct',frame=frame['frame'],
                                      source=src['id'],reference=r['reference']))
            result = s.run('apply',dict(token=plan['token'],confirm=True))
            self.assertEqual(result['text'],'Todo\nCall Maya 🌎\nOrder coffee')
            self.assertEqual(w.selection(editors[1]), (6,32))
            self.assertEqual(w.read(editors[0]), 'Call Maya 🌎\nOrder coffee')
            s.run('unwatch',{})
        finally:
            for t in editors:
                if w.owner(t.root)[0] == t.pid:
                    blank = ctypes.create_unicode_buffer('')
                    w.message(t.edit,0xC,0,ctypes.addressof(blank))
                    w.message(t.root,0x10)
