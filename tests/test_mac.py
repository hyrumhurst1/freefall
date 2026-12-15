"""Mac adapter policy everywhere. Native tests use only self-created notes and files."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

from freefall import file_tasks, mac_editor
from freefall.model import ModelError
from freefall.native import Session


class MacPolicy(unittest.TestCase):
    def setUp(self):
        self.driver = mac_editor.MacEditor()
        self.snapshot = dict(text='Hi 🌎\nTeam',rect=[600,400,0,0,0,0,1],selection=[0,0])

    def test_ranges_use_utf16(self):
        self.assertEqual(self.driver.find_range(None,self.snapshot['text'],'Team'),(6,10))
        self.assertEqual(self.driver.appended_range(None,'🌎','🌎\na'),(3,4))
        with self.assertRaises(ModelError):
            self.driver.find_range(None,'Test','other')

    def test_no_arbitrary_command_or_unverified_result(self):
        with patch.object(self.driver,'_call',return_value=self.snapshot) as rpc:
            for action in ('launch','close','shell','save'):
                with self.assertRaises(ModelError):
                    self.driver.perform(None,self.snapshot,dict(action=action),lambda:None)
            rpc.assert_not_called()
            with self.assertRaisesRegex(ModelError,'approved change'):
                self.driver.perform(None,self.snapshot,dict(action='replace',after='new'),lambda:None)
            self.assertEqual(rpc.call_args.args[1],'perform')

    def test_stop_blocks_dispatch(self):
        def abort():
            raise ModelError('Paused')
        with patch.object(self.driver,'_call') as rpc:
            with self.assertRaisesRegex(ModelError,'Paused'):
                self.driver.perform(None,self.snapshot,dict(action='append',after='new'),abort)
            rpc.assert_not_called()


@unittest.skipUnless(sys.platform=='darwin' and os.getenv('FREEFALL_TEST_MAC')=='1',
                     'Run on a Mac with FREEFALL_TEST_MAC=1 for disposable AppKit tests.')
class MacNative(unittest.TestCase):
    def test_real_notes(self):
        session = Session()
        driver = session.driver
        self.assertIsInstance(driver,mac_editor.MacEditor)
        def cleanup():
            for t in driver.targets:
                # Only processes created by this test harness can be in this list.
                if t.process.poll() is None:
                    t.process.terminate()
                    t.process.wait(10)
            driver.disconnect()
        self.addCleanup(cleanup)
        def apply(p):
            return session.run('apply',dict(token=p['token'],confirm=True))
        def plan(frame,action,**values):
            return session.run('plan',dict(frame=frame['frame'],mode='direct',action=action)|values)
        source = session.run('scratch',{})
        dest = session.run('scratch',{})
        self.assertEqual(len(session.run('windows',{})['windows']),2)
        frame = session.run('observe',source)
        self.assertTrue(frame['image'].startswith('iVBOR'))
        original = 'Meeting 🌎\nMaya owes us the report Friday.'
        frame = apply(plan(frame,'append',text=original))
        self.assertEqual(frame['text'],original)
        frame = apply(plan(frame,'find',text='Maya'))
        self.assertEqual(driver.state(session.windows[source['id']])['selection'],[11,15])
        frame = apply(plan(frame,'replace',text=original.replace('Friday','Monday')))
        self.assertIn('Monday',frame['text'])
        frame = session.run('watch',dest)
        self.assertEqual(frame['text'],'')
        self.assertEqual(session.run('tick',dict(watch=frame['watch']))['watch'],frame['watch'])
        ref = session.run('reference',source)
        p = plan(frame,'transfer',source=source['id'],reference=ref['reference'])
        self.assertEqual(driver.read(session.windows[dest['id']]),'')
        result = apply(p)
        self.assertTrue(result['verified'])
        self.assertEqual(result['text'],ref['text'])
        with self.assertRaises(ModelError):
            apply(p)
        with patch('freefall.model.chat',return_value=('[ ] Maya, Monday',{})):
            p = plan(result,'transfer',mode='local',task='Extract the tasks.',
                     source=source['id'],reference=ref['reference'])
        self.assertTrue(apply(p)['text'].endswith('[ ] Maya, Monday'))
        session.run('stop',{})

    def test_real_rename_and_undo(self):
        base = Path(__file__).resolve().parents[1]/'artifacts'
        base.mkdir(exist_ok=True)
        parent = Path(tempfile.mkdtemp(dir=base))
        src = parent/'Interview.mov'
        src.write_bytes(b'synthetic')
        org = file_tasks.Organizer()
        with patch.object(file_tasks,'_pick',return_value=parent):
            scan = org.run('scan',dict(source='choose',task='Latest video'))
        proposal = org.run('plan',dict(id=scan['files'][0]['id']))
        result = org.run('apply',dict(token=proposal['token'],confirm=True))
        self.assertTrue(result['verified'])
        with patch.object(file_tasks.subprocess,'Popen') as reveal:
            org.run('show',dict(undo=result['undo'],confirm=True))
            self.assertEqual(reveal.call_args.args[0][:2],['/usr/bin/open','-R'])
        self.assertTrue(org.run('undo',dict(undo=result['undo'],confirm=True))['verified'])
        self.assertEqual(src.read_bytes(),b'synthetic')
