"""Opt-in, time-limited Windows dictation. No audio leaves the recognizer."""
import atexit
from collections import deque
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time

from .model import ModelError

# Constant script only. Recognized text is data, never a command to execute.
_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Speech
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new()
try {
    $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    function Add-Commands([string[]] $phrases, [bool] $withText) {
        $builder = [System.Speech.Recognition.GrammarBuilder]::new()
        $builder.Culture = $engine.RecognizerInfo.Culture
        $builder.Append([System.Speech.Recognition.Choices]::new($phrases))
        if ($withText) { $builder.AppendDictation() }
        $engine.LoadGrammar([System.Speech.Recognition.Grammar]::new($builder))
    }
    Add-Commands @('preview','pause','stop','stop listening','mic off','discard','cancel') $false
    Add-Commands @('append','find','ask','rewrite') $true
    $engine.SetInputToDefaultAudioDevice()
    [Console]::WriteLine('READY')
    $timer = [Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt 45) {
        $phrase = $engine.Recognize([TimeSpan]::FromSeconds(2))
        if ($phrase -and $phrase.Text) {
            $data = @{text=$phrase.Text; confidence=$phrase.Confidence}
            [Console]::WriteLine(($data | ConvertTo-Json -Compress))
        }
    }
} finally {
    $engine.Dispose()
}
"""

_LIMIT = 45
_LOCK = threading.RLock()
_active = None
_UNAVAILABLE = ('Windows dictation is unavailable. Check your microphone and Windows '
                'speech language pack, or type your task.')


def _launch():
    if os.name != 'nt':
        raise ModelError('Local dictation requires Windows. Type your task instead.')
    ps = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        return subprocess.Popen(
            [str(ps), '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', _SCRIPT],
            creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            encoding='utf-8', errors='replace')
    except OSError as exc:
        raise ModelError(_UNAVAILABLE) from exc


class _Capture:
    def __init__(self):
        self.id = secrets.token_urlsafe(24)
        self.ready = False
        self.done = False
        self.phrases = deque(maxlen=12)
        self.deadline = time.monotonic() + _LIMIT
        self.last_poll = time.monotonic()
        self.process = _launch()

    def start(self):
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._expire, daemon=True).start()

    def _read(self):
        try:
            with self.process.stdout as stream:
                for line in stream:
                    with _LOCK:
                        if self.done:
                            break
                        if line.strip() == 'READY':
                            self.ready = True
                            continue
                        if not self.ready:
                            continue
                        value = json.loads(line)
                        self.phrases.append({'text': value['text'][:500],
                                             'confidence': float(value['confidence'])})
        except (OSError, KeyError, TypeError, ValueError):
            pass
        finally:
            with _LOCK:
                self.close()

    def _expire(self):
        # Reap the child even if the page disappears or stops polling.
        while True:
            time.sleep(.5)
            with _LOCK:
                now = time.monotonic()
                if now >= self.deadline or now - self.last_poll >= 6:
                    self.close()
                    self.phrases.clear()
                if self.done:
                    return

    def close(self):
        self.done = True
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait(timeout=2)


def run(command, body):
    global _active
    with _LOCK:
        if command == 'stop':
            if _active and ('id' not in body or body['id'] == _active.id):
                _active.close()
                _active = None
            return {'listening': False}
        if command == 'start':
            if body.get('confirm') is not True:
                raise ModelError('Use the microphone button to enable local dictation.')
            if _active and not _active.done:
                raise ModelError('A microphone session is already active. Stop it first.')
            _active = _Capture()
            _active.start()
            return {'id': _active.id, 'seconds': _LIMIT}
        if command != 'poll' or not _active or body.get('id') != _active.id:
            raise ModelError('Microphone session ended. Press Listen to start again.')
        if _active.done and not _active.ready:
            _active = None
            raise ModelError(_UNAVAILABLE)
        _active.last_poll = time.monotonic()
        result = dict(ready=_active.ready, listening=not _active.done,
                      phrases=list(_active.phrases),
                      seconds=max(0, round(_active.deadline - _active.last_poll)))
        _active.phrases.clear()
        if _active.done:
            _active = None
        return result


atexit.register(run, 'stop', {})
