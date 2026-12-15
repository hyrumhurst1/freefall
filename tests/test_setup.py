"""Setup tests use temporary loopback listeners, no desktop or cloud requests."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

import setup_freefall as setup
from freefall.__main__ import server


class SetupTests(unittest.TestCase):
    def test_budget(self):
        self.assertIn('optional', setup.recommendation(None))
        self.assertIn('Direct', setup.recommendation(2048))
        self.assertIn('smaller', setup.recommendation(8192))
        self.assertIn('NorthCUA', setup.recommendation(14000))

    def test_probe_never_opens_browser_or_contacts_a_model(self):
        with patch('webbrowser.open') as browser, patch('freefall.model.chat') as call:
            with contextlib.redirect_stdout(io.StringIO()):
                setup.launch(0, True, False)
            browser.assert_not_called()
            call.assert_not_called()

    def test_reuse_does_not_disclose_session_token(self):
        with server(0) as app:
            t = threading.Thread(target=app.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True)
            t.start()
            try:
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    setup.launch(app.server_port, False, True)
                self.assertIn('already running', buffer.getvalue())
                self.assertNotIn(app.token, buffer.getvalue())
            finally:
                app.shutdown()
                t.join()

    def test_check_cmd(self):
        command = ['cmd.exe', '/d', '/c', 'Setup.cmd', '--check'] if os.name == 'nt' else [
            sys.executable, '-B', 'setup_freefall.py', '--check']
        result = subprocess.run(command, capture_output=True, text=True, timeout=25,
                                cwd=Path(__file__).resolve().parents[1],
                                env={**os.environ, 'OPENROUTER_API_KEY': 'TEST_KEY_NEVER_PRINT'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('checks passed', result.stdout)
        self.assertNotIn('TEST_KEY_NEVER_PRINT', result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
