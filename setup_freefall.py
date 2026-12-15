"""Start Freefall with standard-library checks. No installation, editing or model calls."""
import argparse
import http.client
import json
import os
from pathlib import Path
import platform
import socket
import sys
import threading
import webbrowser

from freefall.hardware import report, summary


def probe(port):
    """Verify the Desktop interface on loopback without returning credentials."""
    def read(route):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
        try:
            conn.request('GET', route)
            response = conn.getresponse()
            body = response.read(1024 * 1024)
            if response.status != 200:
                raise RuntimeError(f'Unable to load {route}.')
            return body
        finally:
            conn.close()

    config = json.loads(read('/config'))
    if (not isinstance(config, dict) or not isinstance(config.get('native'), bool)
            or not config.get('token') or b'/native.js' not in read('/')
            or not read('/native.js') or not read('/native.css')
            or not read('/companion.js') or not read('/companion.css')):
        raise RuntimeError('The endpoint is not the Freefall Desktop app.')
    if sys.platform == 'win32' and not config['native']:
        raise RuntimeError('The Windows driver did not load.')
    return config['native']


def launch(port, check, no_browser):
    from freefall.__main__ import server
    if check:
        # Use an ephemeral port. Never confuse the old instance with this checkout.
        port = 0
    try:
        # Windows may let two HTTPServer instances bind the same address.
        # Detect an existing listener before trying to claim this port.
        if port:
            with socket.socket() as sock:
                sock.settimeout(1)
                if sock.connect_ex(('127.0.0.1',port)) == 0:
                    raise OSError('Port occupied')
        app = server(port)
    except OSError:
        if not port:
            raise
        try:
            probe(port)
        except (OSError, ValueError, RuntimeError, http.client.HTTPException) as exc:
            raise RuntimeError(f'Port {port} is unavailable. Retry with --port 0.') from exc
        print(f'Freefall is already running at http://127.0.0.1:{port}/', flush=True)
        print('Restart the original process to load new code or settings.')
        if not no_browser:
            webbrowser.open(f'http://127.0.0.1:{port}/')
        return
    with app:
        worker = threading.Thread(target=app.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True)
        worker.start()
        try:
            native = probe(app.server_port)
            print('Desktop UI and loopback checks passed.', flush=True)
            if sys.platform == 'darwin':
                if native:
                    print('Mac scratchpads enabled. No global screen or accessibility permissions needed.')
                else:
                    print('Mac scratchpads need PyObjC. Run bash Start-Mac.command --install to set up.')
                    if check:
                        raise RuntimeError('Mac scratchpad runtime missing. See docs/MAC.md.')
            elif not native:
                print('Use /practice on this system. Native editors support Windows and macOS.')
            if check:
                return
            url = f'http://127.0.0.1:{app.server_port}/'
            print(f'Freefall is ready at {url}', flush=True)
            print('Keep this process running. Press Ctrl+C to stop.', flush=True)
            if not no_browser:
                webbrowser.open(url)
            while worker.is_alive():
                worker.join(0.5)
        finally:
            app.shutdown()
            worker.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Run a temporary offline smoke test and exit.')
    parser.add_argument('--no-browser', action='store_true', help='Print the local URL without opening a browser.')
    parser.add_argument('--port', type=int, default=8787, help='Use 0 for a free local port.')
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('Use a port between 0 and 65535.')
    if sys.version_info < (3, 11):
        parser.error('Python 3.11 or newer is required.')
    print(f'Python {platform.python_version()} on {platform.system()}.')
    print(*summary(report()), sep="\n")
    if os.environ.get('OPENROUTER_API_KEY') and os.environ.get('FREEFALL_PLANNER_MODEL'):
        print('OpenRouter planning is configured. No remote calls made.')
    try:
        launch(args.port, args.check, args.no_browser)
    except KeyboardInterrupt:
        pass
    except (OSError, ImportError, RuntimeError, ValueError, http.client.HTTPException) as exc:
        print(f'Freefall startup failed. {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
