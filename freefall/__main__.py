"""Local-only Freefall preview server. Run with python -m freefall."""
import argparse
import base64
import binascii
import json
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .model import ModelError, ground, settings
from .folder import choose
from .native import Session
from .file_tasks import Organizer
from . import voice

ROOT = Path(__file__).with_name('static')
STATIC = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css', '/desk.js': 'desk.js'}
STATIC.update({'/practice':'practice.html','/native.js':'native.js','/native.css':'native.css'})
STATIC.update({'/companion.js':'companion.js','/companion.css':'companion.css'})
NATIVE = {'/native/'+name:name for name in
          ('windows','scratch','observe','plan','apply','pause','resume','stop',
           'watch','tick','unwatch','reference')}
FILES = {'/files/'+name:name for name in ('scan','plan','apply','undo','cancel','show')}
VOICE = {'/voice/'+name:name for name in ('start','poll','stop')}
STATIC['/geist.woff2'] = 'geist.woff2'
TYPES = {'.html':'text/html', '.js':'text/javascript', '.css':'text/css', '.woff2':'font/woff2'}
SLOT = threading.BoundedSemaphore(1)


class LocalServer(ThreadingHTTPServer):
    def server_close(self):
        if hasattr(self, 'session'):
            self.session.interrupt('stop')
            if sys.platform == 'darwin' and self.session.driver:
                self.session.driver.disconnect()
            self.files_task.interrupt('stop')
            voice.run('stop', {})
        super().server_close()


class App(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # No request URLs, tasks, routes or screenshots in logs.

    def respond(self, status, data, mime='application/json'):
        if mime == 'application/json':
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; script-src 'self'; style-src 'self'; "
                         "img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def trusted(self):
        return self.headers.get('Host') == self.server.authority

    def do_GET(self):
        if not self.trusted():
            return self.respond(403, {'error':'Use the printed loopback URL.'})
        path = urlsplit(self.path).path
        if path == '/config':
            folder = self.server.folder
            return self.respond(200, dict(settings(), token=self.server.token,
                                           platform=sys.platform,
                                           native=bool(self.server.session.driver), paused=self.server.session.paused,
                                           files=folder.public() if folder else None))
        if path not in STATIC:
            return self.respond(404, {'error':'Unknown page.'})
        file = ROOT / STATIC[path]
        self.respond(200, file.read_bytes(), TYPES[file.suffix])

    def do_POST(self):
        if (not self.trusted() or self.headers.get('Origin') != 'http://'+self.server.authority
                or self.headers.get('X-Freefall') != self.server.token):
            return self.respond(403, {'error':'Reload the local app and try again.'})
        native = NATIVE.get(self.path)
        files = FILES.get(self.path)
        mic = VOICE.get(self.path)
        if not (native or files or mic) and self.path not in ('/preview', '/reveal'):
            return self.respond(404, {'error':'Unknown route.'})
        if self.headers.get_content_type() != 'application/json':
            return self.respond(415, {'error':'Expected JSON.'})
        interrupted = native in ('pause','resume','stop','unwatch') or files == 'cancel' or mic == 'stop'
        needs_slot = not interrupted and not mic
        if needs_slot and not SLOT.acquire(blocking=False):
            return self.respond(409, {'error':'One preview is already running.'})
        try:
            self.connection.settimeout(10)
            length = int(self.headers.get('Content-Length',0))
            if not 1 <= length <= 11_000_000:
                return self.respond(413, {'error':'Screen data is missing or too large.'})
            msg = json.loads(self.rfile.read(length))
            if not isinstance(msg,dict):
                raise ModelError('Expected an object.')
            if not interrupted and self.server.session.paused:
                raise ModelError('Resume Freefall before starting a task.')
            if native:
                result = self.server.session.run(native,msg)
                if native in ('pause','resume','stop'):
                    self.server.files_task.interrupt(native)
                    if self.server.folder:
                        self.server.folder.pending = None
                    if native != 'resume':
                        voice.run('stop', {})
                return self.respond(200, result)
            if files:
                return self.respond(200, self.server.files_task.run(files, msg))
            if mic:
                # Dictated stop must be able to interrupt a long planning call.
                epoch = self.server.session.epoch
                result = voice.run(mic, msg)
                if mic == 'start' and (self.server.session.epoch != epoch or self.server.session.paused):
                    voice.run('stop', {})
                    raise ModelError('Voice recording cancelled.')
                return self.respond(200, result)
            folder = self.server.folder
            if self.path == '/reveal':
                if not folder or msg.get('confirm') is not True:
                    raise ModelError('Windows folder selection is disabled or unconfirmed.')
                return self.respond(200, folder.reveal(msg['token'],msg['name']))
            if folder:
                folder.pending = None
                if (msg['mode'] != 'local' or msg['source'] != 'folder'
                        or (msg['width'],msg['height']) != (1200,680)):
                    raise ModelError('Folder selection requires the local 1200 × 680 view.')
            elif msg['source'] == 'folder':
                raise ModelError('Restart with --folder to enable local folder selection.')
            if msg['mode'] in ('hybrid','cloud') and msg.get('approve') is not True:
                raise ModelError('Confirm this individual OpenRouter request.')
            png = base64.b64decode(msg['image'],validate=True)
            result = ground(task=msg['task'],png=png,width=msg['width'],height=msg['height'],
                            mode=msg['mode'], source=msg['source'])
            self.respond(200, folder.propose(result) if folder else result)
        except ModelError as exc:
            self.respond(400, {'error':str(exc)})
        except (KeyError, ValueError, TypeError, binascii.Error, RecursionError, OverflowError):
            self.respond(400, {'error':'Invalid preview request.'})
        except (TimeoutError, ConnectionError):
            return
        except OSError:
            self.respond(400, {'error':'The editor is unavailable. Refresh your window list.'
                                      if native else 'The folder or Explorer is unavailable. Restart and try again.'})
        finally:
            if needs_slot:
                SLOT.release()


def server(port, folder=None):
    app = LocalServer(('127.0.0.1', port), App)
    app.folder = folder
    app.files_task = Organizer()
    app.session = Session()
    app.authority = '127.0.0.1:' + str(app.server_port)
    app.token = secrets.token_urlsafe(32)
    return app


def main():
    parser = argparse.ArgumentParser(description='Run the local Freefall interface.')
    parser.add_argument('--port', type=int, default=8787)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--folder', action='store_true', help='Select files locally on Windows.')
    args = parser.parse_args()
    try:
        folder = choose() if args.folder else None
    except (OSError, ModelError) as exc:
        parser.error(str(exc))
    with server(args.port,folder) as app:
        url = 'http://' + app.authority + ('/practice' if folder else '/')
        print('Freefall is ready at ' + url + '\nPress Ctrl+C to stop.', flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
