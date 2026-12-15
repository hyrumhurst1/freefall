"""Local recording organizer. The browser gets opaque IDs, never path authority."""
from contextlib import ExitStack, contextmanager
import ctypes as ct
from ctypes import wintypes as wt
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import threading
import time
from uuid import UUID

from .folder import PRIVATE
from . import mac_files
from .model import ModelError


VIDEO = {'.mp4', '.mov', '.avi', '.mkv', '.webm', '.m4v', '.mts', '.m2ts'}
AUDIO = {'.wav', '.m4a', '.ogg', '.opus', '.flac', '.mp3', '.aac', '.wma'}
SYNC = re.compile(r'dropbox|google ?drive|icloud|box sync|syncthing|(?:^|[\\/])box(?:[\\/]|$)', re.I)
# Hidden, system, reparse, offline and recall-on-access attributes.
BLOCK = 0x2 | 0x4 | 0x400 | 0x1000 | 0x40000 | 0x400000
FIELDS = {'scan': {'source', 'task'}, 'plan': {'id'}, 'apply': {'token', 'confirm'},
          'undo': {'undo', 'confirm'}, 'show': {'undo', 'confirm'}, 'cancel': set()}


def _pick(source):
    if sys.platform == 'darwin':
        return mac_files.pick(source)
    if source == 'downloads':
        # FOLDERID_Downloads. Do not verify remote redirections in the shell.
        guid = UUID('374de290-123f-4565-9164-39c4925e467b')
        path = wt.LPWSTR()
        if ct.windll.shell32.SHGetKnownFolderPath(guid.bytes_le, 0x4000, None, ct.byref(path)):
            raise ModelError('Downloads is unavailable. Choose a local folder.')
        try:
            return Path(path.value)
        finally:
            ct.windll.ole32.CoTaskMemFree(path)
    try:
        from tkinter import Tk, filedialog
        window = Tk()
        window.withdraw()
        try:
            window.attributes('-topmost', True)
            name = filedialog.askdirectory(parent=window, mustexist=True,
                                           title='Choose a local folder of recordings')
        finally:
            window.destroy()
    except Exception as exc:
        raise ModelError('The Windows folder picker is unavailable. Try Downloads.') from exc
    if not name:
        raise ModelError('Folder selection canceled.')
    return Path(name)


def _validate_root(root):
    if sys.platform == 'darwin':
        if PRIVATE.search(str(root)) or SYNC.search(str(root)):
            raise ModelError('Choose a local non-sensitive folder.')
        return mac_files.validate(root)
    if (not root.is_absolute() or not re.fullmatch('[A-Za-z]:', root.drive)
            or not root.name or PRIVATE.search(str(root)) or SYNC.search(str(root))
            or any(p.startswith('.') or p.endswith((' ', '.')) or ':' in p
                   for p in root.parts[1:])
            or ct.windll.kernel32.GetDriveTypeW(root.anchor) != 3):
        raise ModelError('Choose a non-sensitive folder on a fixed local drive.')


@contextmanager
def _handle(path, *, media=False):
    """Pin each ancestor against renaming. Claim the source exclusively for writes."""
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD,
                       wt.DWORD, wt.HANDLE]
    create.restype = wt.HANDLE
    # READ_ATTRIBUTES, DELETE for rename only, OPEN_EXISTING, OPEN_REPARSE_POINT
    # and BACKUP_SEMANTICS. Sharing excludes delete for all pinned handles.
    handle = create(str(path), 0x80 | (0x10000 if media else 0), 1 if media else 3,
                    None, 3, 0x02200000, None)
    if handle == wt.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        yield handle
    finally:
        kernel.CloseHandle(wt.HANDLE(handle))


def _rename(handle, destination):
    """Atomic rename by handle, fail on collision. Never fall back to copy/delete."""
    class RenameInfo(ct.Structure):
        _fields_ = [('replace', wt.DWORD), ('root', wt.HANDLE), ('length', wt.DWORD),
                    ('name', wt.WCHAR * (len(str(destination).encode('utf-16-le')) // 2 + 1))]

    info = RenameInfo()
    info.name = str(destination)
    info.length = len(info.name.encode('utf-16-le'))
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    if not kernel.SetFileInformationByHandle(wt.HANDLE(handle), 3, ct.byref(info), ct.sizeof(info)):
        raise ct.WinError(ct.get_last_error())


def _folder(stack, path):
    if sys.platform == 'darwin':
        return mac_files.folder(path)
    stack.enter_context(_handle(path))
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or not info.st_ino
            or info.st_file_attributes & BLOCK):
        raise ModelError('Linked, hidden and cloud folders are unavailable.')
    return (info.st_dev, info.st_ino)


def _root(stack, root):
    _validate_root(root)
    for parent in reversed(root.parents):
        if parent.name:
            _folder(stack, parent)
    return _folder(stack, root)


def _media(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_ino
            or not info.st_size or (mac_files.hidden(info) if sys.platform == 'darwin'
                                     else info.st_file_attributes & BLOCK)):
        raise ModelError('The recording is unavailable. Search again.')
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def _vacant(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return
    raise ModelError('A file already exists at the destination. Nothing was overwritten.')


@dataclass(frozen=True)
class Recording:
    source: Path
    root_id: tuple
    stamp: tuple
    modified: datetime

    @property
    def destination(self):
        return self.source.parent / 'Recordings' / self.modified.date().isoformat() / self.source.name

    def paths(self, reverse=False):
        start = self.source.parent.parent
        origin = self.source.relative_to(start).as_posix()
        target = self.destination.relative_to(start).as_posix()
        if reverse:
            origin, target = target, origin
        return {'from': origin, 'to': target, 'name': self.source.name}

    def checked(self, stack, *, reverse=False, create=False):
        root = self.source.parent
        if _root(stack, root) != self.root_id:
            raise ModelError('The selected folder changed. Search again.')
        if not reverse and _media(self.source) != self.stamp:
            raise ModelError('The recording changed. Search again.')
        for directory in (self.destination.parent.parent, self.destination.parent):
            if create:
                try:
                    directory.mkdir()
                except FileExistsError:
                    pass  # Check without following an existing junction.
            try:
                _folder(stack, directory)
            except FileNotFoundError:
                if not create and not reverse:
                    return  # Preview does not write to disk.
                raise
        if reverse and _media(self.destination) != self.stamp:
            raise ModelError('The organized file changed. Undo stopped.')

    def move(self, reverse):
        src, dst = self.source, self.destination
        if reverse:
            src, dst = dst, src
        with ExitStack() as stack:
            self.checked(stack, reverse=reverse, create=not reverse and sys.platform!='darwin')
            _vacant(dst)
            if sys.platform == 'darwin':
                mac_files.move(stack, self, reverse)
            else:
                with _handle(src, media=True) as handle:
                    if _media(src) != self.stamp:
                        raise ModelError('The recording changed. Search again.')
                    _rename(handle, dst)
            try:
                _vacant(src)
                if _media(dst) != self.stamp:
                    raise ModelError('Verification failed.')
            except (OSError, ModelError) as exc:
                raise ModelError('The rename completed but could not be verified. '
                                 'Check both locations before retrying.') from exc
        return dict(self.paths(reverse), verified=True, events=[
            'Checked the recording and destination.', 'Restored the recording.' if reverse
            else 'Moved the recording.', 'Verified file identity, size and modification time.'])


def _find(root, task):
    yesterday = re.search(r'\byesterday\b', task, re.I)
    today = re.search(r'\btoday\b', task, re.I)
    latest = re.search(r'\b(latest|newest|most recent|last)\b', task, re.I)
    if yesterday and today:
        raise ModelError('Search one day at a time.')
    day = date.today() - timedelta(days=bool(yesterday)) if yesterday or today else None
    label = 'Yesterday' if yesterday else 'Today' if today else 'All dates'
    audio = re.search(r'\b(audio|voice|sound|music)\b', task, re.I)
    video = re.search(r'\b(video|videos|screen|movie|movies)\b', task, re.I)
    formats = AUDIO if audio and not video else VIDEO if video and not audio else AUDIO | VIDEO
    found = []
    with ExitStack() as stack:
        identity = _root(stack, root)
        with os.scandir(root) as entries:
            for index, entry in enumerate(entries):
                if index >= 10000:
                    raise ModelError('Choose a folder with at most 10,000 entries.')
                name = entry.name
                path = root / name
                if (path.suffix.lower() not in formats or PRIVATE.search(name)
                        or not re.fullmatch(r'[\w][\w ()+,.\[\]&-]{0,180}', name)
                        or (os.path.isreserved(name) if hasattr(os.path, 'isreserved')
                            else path.is_reserved()) or len(str(path)) > 230):
                    continue
                try:
                    stamp = _media(path)
                    modified = datetime.fromtimestamp(stamp[3] // 1_000_000_000)
                except (OSError, ModelError, OverflowError, ValueError):
                    continue
                if not day or day == modified.date():
                    found.append(Recording(path, identity, stamp, modified))
    found.sort(key=lambda item: item.stamp[3], reverse=True)
    if latest and found:
        label = 'Latest' + (' / ' + label if day else '')
        found = [item for item in found if item.stamp[3] == found[0].stamp[3]]
    choices = {secrets.token_urlsafe(18): item for item in found[:50]}
    return choices, dict(folder=root.name, filter=label, total=len(found), files=[
        dict(id=key, name=item.source.name, size=f'{item.stamp[2] / 1_000_000:,.2f} MB',
             date=item.modified.date().isoformat(), time=item.modified.strftime('%H:%M'))
        for key, item in choices.items()])


class Organizer:
    """One pending preview, one undo receipt. The HTTP layer serializes requests."""

    def __init__(self):
        self.lock = threading.RLock()
        self.choices = {}
        self.pending = self.receipt = None
        self.epoch = 0
        self.paused = False

    def interrupt(self, command):
        with self.lock:
            self.epoch += 1
            self.choices.clear()
            self.pending = None
            if command != 'cancel':
                self.paused = command == 'pause'

    def run(self, command, msg):
        if command not in FIELDS or not isinstance(msg, dict) or set(msg) != FIELDS[command]:
            raise ModelError('Invalid recording request.')
        if command == 'cancel':
            self.interrupt('cancel')
            return {'cancelled': True}
        if os.name != 'nt' and sys.platform != 'darwin':
            raise ModelError('Organizing recordings requires Windows or macOS.')
        with self.lock:
            if self.paused:
                raise ModelError('Resume Freefall first.')
            if command != 'scan':
                try:
                    return self._action(command, msg)
                except OSError as exc:
                    raise ModelError('Check file availability and folder permissions, then retry.') from exc
            self.interrupt('cancel')
            epoch = self.epoch
        if (msg['source'] not in ('choose', 'downloads') or not isinstance(msg['task'], str)
                or len(msg['task']) > 2000):
            raise ModelError('Use Downloads or choose a local folder.')
        try:
            root = _pick(msg['source'])
            with self.lock:
                if epoch != self.epoch:
                    raise ModelError('Search canceled.')
            choices, result = _find(root, msg['task'])
        except OSError as exc:
            raise ModelError('The folder is unavailable. Choose a local folder.') from exc
        with self.lock:
            if epoch != self.epoch:
                raise ModelError('Search canceled.')
            self.choices = choices
            return result

    def _action(self, command, msg):
        if command == 'plan':
            self.pending = None
            item = self.choices.get(msg['id']) if isinstance(msg['id'], str) else None
            if not item:
                raise ModelError('Choose a recording from the current search.')
            with ExitStack() as stack:
                item.checked(stack)
                _vacant(item.destination)
            token = secrets.token_urlsafe(24)
            self.pending = (token, item, time.monotonic() + 120)
            return dict(item.paths(), token=token, steps=[
                'Check that the recording is unchanged.',
                'Move it into a folder dated by local modification time.',
                'Verify the move and offer Undo.'])
        if msg['confirm'] is not True:
            raise ModelError('Confirm this action first.')
        if command == 'apply':
            plan, self.pending = self.pending, None
            if not plan or msg['token'] != plan[0] or time.monotonic() >= plan[2]:
                raise ModelError('Expired or changed preview. Preview again.')
            item = plan[1]
            result = item.move(False)
            self.receipt = (secrets.token_urlsafe(24), item)
            self.choices.clear()
            return dict(result, undo=self.receipt[0])
        if not self.receipt or self.receipt[0] != msg['undo']:
            raise ModelError('This move is no longer available.')
        item = self.receipt[1]
        if command == 'show':
            with ExitStack() as stack:
                item.checked(stack, reverse=True)
                if sys.platform == 'darwin':
                    subprocess.Popen(['/usr/bin/open','-R',str(item.destination)],shell=False)
                else:
                    subprocess.Popen([str(Path(os.environ['SystemRoot']) / 'explorer.exe'),
                                      '/select,', str(item.destination)], shell=False)
            return dict(shown=True, name=item.source.name)
        result = item.move(True)
        self.receipt = self.pending = None
        self.choices.clear()
        return result
