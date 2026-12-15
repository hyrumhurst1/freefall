"""A scoped Windows editor driver. No global input injection or desktop capture."""
import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys
import struct
import time
import zlib

from .model import ModelError

U = c.WinDLL('user32', use_last_error=True)
G = c.WinDLL('gdi32', use_last_error=True)
K = c.WinDLL('kernel32', use_last_error=True)
HW, UINT, DWORD, BOOL = w.HWND, w.UINT, w.DWORD, w.BOOL
UP, LP = c.c_size_t, c.c_ssize_t
P = c.c_void_p
ENUM = c.WINFUNCTYPE(BOOL, HW, LP)
PROC = c.WINFUNCTYPE(LP, HW, UINT, UP, LP)
LIMIT = 15000
PAD = 'FreefallLocalNotes1'


def fn(dll, name, returns, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = returns, args
    return f


classname = fn(U, 'GetClassNameW', c.c_int, HW, w.LPWSTR, c.c_int)
identity = fn(U, 'GetWindowThreadProcessId', DWORD, HW, c.POINTER(DWORD))
visible = fn(U, 'IsWindowVisible', BOOL, HW)
enabled = fn(U, 'IsWindowEnabled', BOOL, HW)
minimized = fn(U, 'IsIconic', BOOL, HW)
style = fn(U, 'GetWindowLongW', c.c_long, HW, c.c_int)
client = fn(U, 'GetClientRect', BOOL, HW, c.POINTER(w.RECT))
bounds = fn(U, 'GetWindowRect', BOOL, HW, c.POINTER(w.RECT))
parent = fn(U, 'GetAncestor', HW, HW, UINT)
foreground = fn(U, 'GetForegroundWindow', HW)
enum_windows = fn(U, 'EnumWindows', BOOL, ENUM, LP)
enum_children = fn(U, 'EnumChildWindows', BOOL, HW, ENUM, LP)
open_process = fn(K, 'OpenProcess', HW, DWORD, BOOL, DWORD)
image_path = fn(K, 'QueryFullProcessImageNameW', BOOL, HW, DWORD, w.LPWSTR, c.POINTER(DWORD))
close = fn(K, 'CloseHandle', BOOL, HW)
request = fn(U, 'SendMessageTimeoutW', LP, HW, UINT, UP, LP, UINT, UINT, c.POINTER(UP))
set_dpi = fn(U, 'SetThreadDpiAwarenessContext', P, P)


def message(hwnd, msg, a=0, b=0):
    result = UP()
    # Block reentrancy and give a hung or destroyed window a short timeout.
    if not request(hwnd, msg, a, b, 0x23, 1200, c.byref(result)):
        raise ModelError('The editor did not respond. Check the document before trying again.')
    return result.value


def kind(hwnd):
    name = c.create_unicode_buffer(128)
    classname(hwnd, name, len(name))
    return name.value.lower()


def owner(hwnd):
    pid = DWORD()
    tid = identity(hwnd, c.byref(pid))
    return pid.value, tid


def notepad(pid):
    process = open_process(0x1000, False, pid)
    if not process:
        return False
    try:
        path, size = c.create_unicode_buffer(32768), DWORD(32768)
        if not image_path(process, 0, path, c.byref(size)):
            return False
        exe = os.path.normcase(path.value)
        base = os.path.normcase(os.environ['SystemRoot'])
        apps = os.path.normcase(os.environ['ProgramFiles']) + '\\windowsapps\\microsoft.windowsnotepad_'
        return (exe in (base + '\\system32\\notepad.exe', base + '\\notepad.exe',
                        base + '\\syswow64\\notepad.exe') or
                exe.startswith(apps) and exe.endswith('\\notepad\\notepad.exe'))
    finally:
        close(process)


def handles(root=None):
    found = []

    @ENUM
    def visit(hwnd, _):
        found.append(hwnd)
        return True

    if root:
        enum_children(root, visit, 0)
    else:
        enum_windows(visit, 0)
    return found


@dataclass(frozen=True)
class Target:
    root: int
    edit: int
    pid: int
    tid: int
    label: str


def target(root):
    if not visible(root) or not enabled(root) or minimized(root):
        return None
    pid, tid = owner(root)
    name = kind(root)
    if name == PAD.lower() and pid in _pads and _pads[pid].poll() is None:
        label = 'Freefall scratchpad'
    elif name == 'notepad' and notepad(pid):
        label = 'Notepad'
    else:
        return None
    edits = [h for h in handles(root) if kind(h) in ('edit', 'richeditd2dpt', 'richedit50w')
             and visible(h) and enabled(h) and owner(h)[0] == pid]
    if len(edits) != 1:
        return None
    edit = edits[0]
    flags = style(edit, -16)
    if not flags & 4 or flags & (0x20 | 0x800) or parent(edit, 2) != root:
        return None
    if message(edit, 0xD2):  # EM_GETPASSWORDCHAR
        return None
    return Target(root, edit, pid, tid, label)


def check(t):
    if target(t.root) != t:
        raise ModelError('This editor changed or is unavailable. Select a visible, writable note again.')


def list_windows():
    result = []
    for hwnd in handles():
        if kind(hwnd) not in (PAD.lower(), 'notepad'):
            continue
        try:
            item = target(hwnd)
            if item:
                result.append(item)
        except ModelError:
            continue
    return result


def read(t):
    check(t)
    n = message(t.edit, 0xE)  # WM_GETTEXTLENGTH reports UTF-16 code units.
    if n > LIMIT:
        raise ModelError('Choose a note under 15,000 characters.')
    data = c.create_unicode_buffer(LIMIT + 2)
    written = message(t.edit, 0xD, len(data), c.addressof(data))
    if written > LIMIT or (n and not written):
        raise ModelError('Could not read the full note. Choose a shorter note.')
    return data.value.replace('\r\n', '\n').replace('\r', '\n')


def rect(t):
    set_dpi(-4)
    G.GdiSetBatchLimit(1)
    box, pos = w.RECT(), w.RECT()
    if not client(t.edit, c.byref(box)) or not bounds(t.edit, c.byref(pos)):
        raise ModelError('Cannot measure the selected editor.')
    width, height = box.right, box.bottom
    if not (32 <= width <= 4096 and 32 <= height <= 4096 and width * height <= 9_000_000):
        raise ModelError('Resize the editor to between 32 and 4096 pixels, under 9 megapixels.')
    return width, height, pos.left, pos.top


def selection(t):
    start, end = DWORD(), DWORD()
    message(t.edit, 0xB0, c.addressof(start), c.addressof(end))
    return start.value, end.value


def encode(width, height, bgrx):
    def chunk(name, data):
        return struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name+data))

    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgrx[2::4], bgrx[1::4], bgrx[0::4]
    rows = b''.join(b'\0' + rgb[i:i+width*3] for i in range(0, len(rgb), width * 3))
    return (b'\x89PNG\r\n\x1a\n' +
            chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(rows, 2)) + chunk(b'IEND', b''))


get_dc = fn(U, 'GetDC', HW, HW)
release_dc = fn(U, 'ReleaseDC', c.c_int, HW, HW)
memory_dc = fn(G, 'CreateCompatibleDC', HW, HW)
bitmap = fn(G, 'CreateCompatibleBitmap', HW, HW, c.c_int,c.c_int)
get_bits = fn(G,'GetDIBits',c.c_int, HW,HW,UINT,UINT,P,P,UINT)
select = fn(G, 'SelectObject', HW, HW, HW)
free_bitmap = fn(G, 'DeleteObject', BOOL, HW)
free_dc = fn(G, 'DeleteDC', BOOL, HW)
flush = fn(G, 'GdiFlush', BOOL)


def capture(t, width, height, text):
    """Ask the editor to draw its own client pixels. Never copy desktop pixels."""
    check(t)
    screen_dc = get_dc(t.edit)
    if not screen_dc:
        raise ModelError('Cannot capture the selected editor.')
    mem = dib = old = None
    try:
        mem = memory_dc(screen_dc)
        info = struct.pack('<IiiHHIIiiII', 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = c.create_string_buffer(width * height * 4)
        dib = bitmap(screen_dc, width, height)
        if not mem or not dib:
            raise ModelError('Cannot allocate the note preview.')
        # Windows may return a successful, blank erase pass for an obscured
        # text control. Do not use a blank capture for nonempty text.
        until = time.monotonic() + 1.0
        previous = None
        for _ in range(96):
            if time.monotonic() > until:
                break
            check(t)
            old = select(mem, dib)
            if not old:
                raise ModelError('Cannot render the note preview.')
            if not fn(U,'PrintWindow',BOOL,HW,HW,UINT)(t.edit, mem, 3):
                raise ModelError('Cannot render the editor.')
            flush()
            select(mem,old)
            old = None
            if get_bits(mem,dib,0,height,bits,info,0) != height:
                raise ModelError('Cannot render the note preview.')
            pixels = bits.raw
            if not text.strip():
                return encode(width, height, pixels)
            if pixels.count(pixels[:4]) == width * height:
                continue
            # The first draw of a multiline edit can also be partial.
            if previous == pixels:
                return encode(width, height, pixels)
            previous = pixels
        raise ModelError('The preview is blank. Scroll to a visible line and refresh.')
    finally:
        if old:
            select(mem, old)
        if dib:
            free_bitmap(dib)
        if mem:
            free_dc(mem)
        release_dc(t.edit, screen_dc)


def units(text):
    return len(text.encode('utf-16-le')) // 2


def native_text(t, text):
    return text.replace('\n', '\r\n' if kind(t.edit) == 'edit' else '\r')


def perform(t, snapshot, proposal, boundary):
    """Constrain every message to the observed text control, even if another app activates."""
    action, before, after = proposal['action'], proposal['before'], proposal['after']
    width, height, *_ = snapshot['rect']
    active = foreground()

    def guard():
        boundary()
        if (not active or foreground() != active or rect(t) != snapshot['rect']
                or read(t) != before):
            raise ModelError('The window or note changed. Refresh before applying.')

    guard()
    if selection(t) != snapshot['selection']:
        raise ModelError('The selection changed. Refresh before applying.')
    if action == 'point':
        x, y = proposal['x'], proposal['y']
        if not (0 <= x < width and 0 <= y < height):
            raise ModelError('The point lies outside the selected note.')
        guard()
        coords = x | (y << 16)
        message(t.edit, 0x201, 1, coords)
        # Always release inside the same control, never globally.
        message(t.edit, 0x202, 0, coords)
        if read(t) != before:
            raise ModelError('The note changed during the click. Inspect the editor.')
        return ['Sent a click to the editor only.', 'Verified the editor text is unchanged.']
    if action == 'find':
        start, end = proposal['range']
    else:
        end = units(native_text(t, before))
        start = end if action == 'append' else 0
    guard()
    message(t.edit, 0xB1, start, end)
    if selection(t) != (start, end):
        raise ModelError('The editor did not select the expected range. No text was sent.')
    if action == 'find':
        message(t.edit, 0xB7)
        if read(t) != before or selection(t) != (start, end):
            raise ModelError('Could not verify the selected text.')
        what = 'the new text' if proposal.get('appended') else 'the first exact match'
        return [f'Selected {what}.', 'Verified its start and end in the editor.']
    if action not in ('replace', 'append', 'write'):
        raise ModelError('Unknown editor action.')
    insertion = after[len(before):] if action == 'append' else after
    value = c.create_unicode_buffer(native_text(t, insertion))
    guard()
    if selection(t) != (start, end):
        raise ModelError('Your selection moved. Please refresh.')
    message(t.edit, 0xC2, 1, c.addressof(value))  # EM_REPLACESEL, canUndo = TRUE
    if read(t) != after:
        raise ModelError('The resulting text did not match. Inspect your editor and use Undo if needed.')
    return ['Inserted the reviewed text as one undoable edit.', 'Verified the entire note against the preview.']


def state(t):
    return dict(text=read(t), rect=rect(t), selection=selection(t))


def observe(t):
    text = read(t)
    size = rect(t)
    sel = selection(t)
    image = capture(t, *size[:2], text)
    if read(t) != text or rect(t) != size or selection(t) != sel:
        raise ModelError('The note changed during capture. Refresh it.')
    return dict(text=text, image=image, rect=size, selection=sel)


def find_range(t, before, query):
    found = before.find(query)
    if found < 0:
        raise ModelError('No exact match. Check the spelling and capitalization.')
    return (units(native_text(t, before[:found])), units(native_text(t, before[:found+len(query)])))


def appended_range(t, before, after):
    start = len(before)
    if before and not before.endswith('\n'):
        start += 1
    return units(native_text(t, after[:start])), units(native_text(t, after))


_pads = {}


def scratch():
    # Start exactly this package's editor, never a model-supplied program or file.
    for pid, proc in list(_pads.items()):
        if proc.poll() is not None:
            _pads.pop(pid)
    if len(_pads) >= 4:
        raise ModelError('Close an old scratchpad before opening another.')
    # A Windows venv launcher starts a second process. Use its base runtime
    # directly so the PID we authorize is the one drawing this stdlib-only pad.
    runtime = getattr(sys, '_base_executable', None) or sys.executable
    proc = subprocess.Popen([runtime, '-m', 'freefall.pad'], shell=False,
                            # The stdio bridge can be started from an unrelated project.
                            cwd=Path(__file__).resolve().parents[1],
                            creationflags=subprocess.CREATE_NO_WINDOW,
                            env={k:v for k,v in os.environ.items()
                                 if k.upper() in ('SYSTEMROOT','PATH','TEMP','TMP','WINDIR')})
    _pads[proc.pid] = proc
    for _ in range(80):
        for root in handles():
            if kind(root) == PAD.lower() and owner(root)[0] == proc.pid:
                item = target(root)
                if item:
                    return item
        if proc.poll() is not None:
            break
        time.sleep(.05)
    raise ModelError('The scratchpad could not start. Select a visible Notepad window instead.')
