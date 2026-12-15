"""An AppKit note per isolated pipe. No global accessibility or screen APIs."""
import base64
from dataclasses import dataclass, field
import importlib.util
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import threading
import time

from .model import ModelError, validate_png


def installed():
    return sys.platform == 'darwin' and importlib.util.find_spec('AppKit') is not None


def units(text):
    return len(text.encode('utf-16-le')) // 2


@dataclass(frozen=True)
class Target:
    root: int
    process: subprocess.Popen = field(repr=False)
    label: str = 'Mac scratchpad'


class MacEditor:
    """Each session can see only its own scratchpads, never personal apps."""

    def __init__(self):
        self.targets = []
        self.next_id = 1
        self.lock = threading.RLock()

    def list_windows(self):
        with self.lock:
            self.targets = [t for t in self.targets if t.process.poll() is None]
            return list(self.targets)

    def scratch(self):
        with self.lock:
            if len(self.list_windows()) >= 4:
                raise ModelError('Close a scratchpad before opening another.')
            env = {k:v for k,v in os.environ.items() if k in
                   ('HOME','USER','LOGNAME','LANG','LC_ALL','TMPDIR','__CF_USER_TEXT_ENCODING')}
            env['PATH'] = '/usr/bin:/bin:/usr/sbin:/sbin'
            child = subprocess.Popen(
                [sys.executable, '-I', str(Path(__file__).with_name('mac_pad.py')), str(self.next_id)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                start_new_session=True, env=env, bufsize=0)
            t = Target(self.next_id, child)
            self.next_id += 1
            self.targets.append(t)
            self._call(t, 'ready', timeout=20)
            return t

    def disconnect(self):
        # Never terminate a user's editor. EOF detaches its control channel.
        with self.lock:
            for t in self.targets:
                t.process.stdin.close()
                t.process.stdout.close()
            self.targets.clear()

    def _call(self, t, op, timeout=5, **params):
        with self.lock:
            if t not in self.list_windows():
                raise ModelError('Scratchpad closed. Choose another note.')
            end = time.monotonic()+timeout
            message = json.dumps(dict(op=op, deadline=end, **params)).encode()+b'\n'
            try:
                pending = memoryview(message)
                while pending:
                    if not select.select([], [t.process.stdin], [], max(0, end-time.monotonic()))[1]:
                        raise TimeoutError
                    n = os.write(t.process.stdin.fileno(), pending[:4096])
                    if not n:
                        raise EOFError
                    pending = pending[n:]
                data = bytearray()
                while not data.endswith(b'\n'):
                    if not select.select([t.process.stdout], [], [], max(0,end-time.monotonic()))[0]:
                        raise TimeoutError
                    piece = os.read(t.process.stdout.fileno(), 65536)
                    if not piece or len(data)+len(piece) > 12_000_000:
                        raise EOFError
                    data.extend(piece)
                reply = json.loads(data)
            except (OSError, EOFError, ValueError) as exc:
                self.targets.remove(t)
                t.process.stdin.close()
                t.process.stdout.close()
                raise ModelError('The Mac scratchpad disconnected. Check it before retrying. '
                                 'For setup help run python3 setup_freefall.py --check.') from exc
            if 'error' in reply:
                raise ModelError(reply['error'])
            return reply

    def state(self, t):
        return self._call(t,'state')

    def read(self, t):
        return self.state(t)['text']

    def observe(self, t):
        shot = self._call(t, 'observe')
        shot['image'] = base64.b64decode(shot['image'],validate=True)
        validate_png(shot['image'],*shot['rect'][:2])
        return shot

    def find_range(self, t, before, query):
        pos = before.find(query)
        if pos < 0:
            raise ModelError('No exact match. Check spelling and capitalization.')
        return units(before[:pos]), units(before[:pos+len(query)])

    def appended_range(self, t, before, after):
        return units(before)+int(bool(before) and not before.endswith('\n')), units(after)

    def perform(self, t, snapshot, proposal, boundary):
        expected = {k:snapshot[k] for k in ('rect','selection','text')}
        action = proposal['action']
        data = {'before': expected, 'action': action}
        if action == 'find':
            data['selection'] = list(proposal['range'])
        elif action == 'point':
            data['x'],data['y'] = proposal['x'],proposal['y']
        elif action in ('append','write','replace'):
            data['after'] = proposal['after']
        else:
            raise ModelError('Unsupported scratchpad action.')
        boundary()
        outcome = self._call(t,'perform',**data)
        if (outcome['text'] != proposal['after'] or
                action == 'find' and outcome['selection'] != data['selection']):
            raise ModelError('Check the scratchpad. The result did not match the approved change.')
        if action == 'find':
            return ['Selected the text and verified its range in the scratchpad.']
        if action == 'point':
            return ['Moved the insertion point inside the note and checked its text.']
        return ['Inserted the approved text.', 'Verified the entire note against the preview.']
