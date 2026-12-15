"""Exercise the capture lifecycle without ever opening an audio device."""
import queue
import threading
import time
import unittest
from unittest.mock import patch

from freefall import voice
from freefall.model import ModelError


class FakeRecognizer:
    def __init__(self):
        self.stdout = self
        self.lines = queue.Queue()
        self.killed = threading.Event()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def __iter__(self):
        return iter(self.lines.get, None)

    def poll(self):
        return 0 if self.killed.is_set() else None

    def wait(self, timeout):
        return self.killed.wait(timeout)

    def kill(self):
        self.killed.set()
        self.lines.put(None)


class SpeechTest(unittest.TestCase):
    def setUp(self):
        self.engine = FakeRecognizer()
        fake = patch.object(voice, '_launch', return_value=self.engine)
        self.launch = fake.start()
        self.addCleanup(fake.stop)
        self.addCleanup(voice.run, 'stop', {})

    def start(self):
        return voice.run('start', {'confirm': True})['id']

    def test_opt_in_and_stop(self):
        with self.assertRaises(ModelError):
            voice.run('start', {})
        self.launch.assert_not_called()
        key = self.start()
        with self.assertRaises(ModelError):
            self.start()
        with self.assertRaises(ModelError):
            voice.run('poll', {'id': 'unrelated'})
        voice.run('stop', {'id': 'stale'})
        self.assertFalse(self.engine.killed.is_set())
        voice.run('stop', {})
        self.assertTrue(self.engine.killed.is_set())
        with self.assertRaises(ModelError):
            voice.run('poll', {'id': key})

    def test_transcripts_are_consumed_once(self):
        session = {'id': self.start()}
        self.engine.lines.put('READY')
        self.engine.lines.put('{"text":"append notes","confidence":0.91}')
        for _ in range(100):
            result = voice.run('poll', session)
            if result['phrases']:
                break
            time.sleep(.01)
        self.assertTrue(result['ready'])
        self.assertEqual(result['phrases'], [{'text': 'append notes', 'confidence': .91}])
        self.assertEqual(voice.run('poll', session)['phrases'], [])

    def test_deadline_without_browser(self):
        with patch.object(voice, '_LIMIT', .1):
            self.start()
            self.assertTrue(self.engine.killed.wait(2))

    def test_unavailable(self):
        session = {'id': self.start()}
        self.engine.lines.put(None)
        self.assertTrue(self.engine.killed.wait(2))
        with self.assertRaisesRegex(ModelError, 'dictation is unavailable'):
            voice.run('poll', session)
