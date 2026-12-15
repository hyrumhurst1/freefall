"""Exercise the real Windows rename API on isolated synthetic media only."""
from datetime import date, datetime, timedelta
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from freefall import file_tasks as files
from freefall.model import ModelError


@unittest.skipUnless(os.name == 'nt', 'Windows file workflow')
class OrganizerTests(unittest.TestCase):
    def setUp(self):
        artifacts = Path(__file__).resolve().parents[1] / 'artifacts'
        artifacts.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(dir=artifacts))
        self.source = self.root / 'Sample (1).MP4'
        self.source.write_bytes(b'video')
        self.day = date.today() - timedelta(days=1)
        noon = datetime.combine(self.day, datetime.min.time()) + timedelta(hours=12)
        os.utime(self.source, (noon.timestamp(), noon.timestamp()))
        self.target = self.root / 'Recordings' / self.day.isoformat() / self.source.name
        self.tasks = files.Organizer()
        picker = patch.object(files, '_pick', return_value=self.root)
        self.pick = picker.start()
        self.addCleanup(picker.stop)

    def scan(self, task="Open my Downloads folder, find yesterday's recording and organize it."):
        return self.tasks.run('scan', dict(task=task, source='downloads'))

    def plan(self):
        return self.tasks.run('plan', dict(id=self.scan()['files'][0]['id']))

    def apply(self, plan):
        return self.tasks.run('apply', dict(token=plan['token'], confirm=True))

    def test_preview_apply_show_undo(self):
        plan = self.plan()
        self.assertFalse(self.target.parent.parent.exists())
        self.assertNotIn(str(self.root), str(plan))
        with self.assertRaises(ModelError):
            self.tasks.run('apply', dict(token=plan['token'], confirm=1))
        result = self.apply(plan)
        self.assertTrue(result['verified'])
        self.assertEqual(self.target.read_bytes(), b'video')
        self.assertFalse(self.source.exists())
        with self.assertRaises(ModelError):
            self.apply(plan)
        undo = dict(undo=result['undo'], confirm=True)
        with patch.object(files.subprocess, 'Popen') as explorer:
            self.tasks.run('show', undo)
            self.assertEqual(explorer.call_args.args[0][1:], ['/select,', str(self.target)])
            self.assertIs(explorer.call_args.kwargs['shell'], False)
        self.tasks.interrupt('stop')
        restored = self.tasks.run('undo', undo)
        self.assertEqual(restored['to'], result['from'])
        self.assertEqual(self.source.read_bytes(), b'video')
        self.assertTrue(self.target.parent.exists())
        with self.assertRaises(ModelError):
            self.tasks.run('undo', undo)

    def test_filters_and_distinct_candidates(self):
        for name in ('A.mov', 'B.mov', 'audio.m4a', '.hidden.mp4', 'login.mov', 'danger.mp4.exe'):
            (self.root / name).write_bytes(b'sample')
        os.link(self.root / 'B.mov', self.root / 'other.mov')
        self.assertEqual(self.scan()['total'], 1)
        self.assertEqual(self.scan('Today')['total'], 2)
        self.assertEqual(self.scan('Latest video')['files'][0]['name'], 'A.mov')
        self.assertEqual(self.scan('Audio today')['files'][0]['name'], 'audio.m4a')
        self.assertEqual(self.scan('Audio yesterday')['total'], 0)

    def test_stale_previews(self):
        for operation in ('pause', 'stop', 'cancel', 'resume'):
            plan = self.plan()
            self.tasks.interrupt(operation)
            with self.assertRaises(ModelError):
                self.apply(plan)
            self.tasks.interrupt('resume')
        plan = self.plan()
        with patch.object(files.time, 'monotonic', return_value=float('inf')):
            with self.assertRaises(ModelError):
                self.apply(plan)
        plan = self.plan()
        self.source.write_bytes(b'changed')
        with self.assertRaises(ModelError):
            self.apply(plan)
        self.assertFalse(self.target.exists())

    def test_rejects_path_inputs_and_cloud_or_network(self):
        with self.assertRaises(ModelError):
            self.tasks.run('scan', dict(source='downloads', task='Yesterday', path='..'))
        self.pick.assert_not_called()
        for path in (self.root / '..', self.root / 'OneDrive', self.root / 'Dropbox',
                     Path(r'\\example.invalid\share\Media'), Path('D:relative')):
            with self.assertRaises(ModelError):
                files._validate_root(path)
        self.scan()
        with self.assertRaises(ModelError):
            self.tasks.run('plan', dict(id='../sample.mp4'))

    def test_folder_changed_after_preview(self):
        plan = self.plan()
        self.root.rename(self.root.with_name(self.root.name + '-changed'))
        self.root.mkdir()
        self.source.write_bytes(b'new')
        with self.assertRaises(ModelError):
            self.apply(plan)
        self.assertEqual(self.source.read_bytes(), b'new')

    def test_target_collision_at_rename_time(self):
        plan = self.plan()
        rename = files._rename

        def concurrent_create(handle, destination):
            destination.write_bytes(b'other')
            rename(handle, destination)

        with patch.object(files, '_rename', concurrent_create):
            with self.assertRaises(ModelError):
                self.apply(plan)
        self.assertEqual(self.source.read_bytes(), b'video')
        self.assertEqual(self.target.read_bytes(), b'other')

    def test_undo_wont_replace_or_restore_changed_media(self):
        result = self.apply(self.plan())
        undo = dict(undo=result['undo'], confirm=True)
        self.source.write_bytes(b'new')
        with self.assertRaises(ModelError):
            self.tasks.run('undo', undo)
        self.assertEqual(self.source.read_bytes(), b'new')
        self.source.rename(self.root / 'new.mp4')
        self.target.write_bytes(b'modified')
        with self.assertRaises(ModelError):
            self.tasks.run('undo', undo)
        self.assertFalse(self.source.exists())

    def test_pause_during_picker(self):
        def paused(source):
            self.tasks.interrupt('pause')
            return self.root
        self.pick.side_effect = paused
        with patch.object(files, '_find') as find:
            with self.assertRaises(ModelError):
                self.scan()
            find.assert_not_called()
