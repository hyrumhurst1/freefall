"""Windows-only, opt-in reveal. No global pointer events and no file execution."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import secrets
import subprocess
import time

from .model import ModelError

# Limited to ordinary personal media and documents. No file content is read.
TYPES = {'.pdf':2, '.png':3, '.jpg':3, '.jpeg':3, '.webp':3, '.bmp':3,
         '.wav':1, '.mp3':1, '.mp4':1, '.mov':1, '.md':0, '.txt':0}
PRIVATE = re.compile(r'password|token|credential|secret|private|bank|wallet|passport|'
                     r'financ|medical|patient|health|account|login|(?:^|\W)tax|keychain|identity|'
                     r'\.ssh|onedrive|appdata|program files|windows|system32|recovery', re.I)


@dataclass(frozen=True)
class File:
    name: str
    size: int
    mtime: int
    inode: int


def scan(folder):
    if PRIVATE.search(str(folder)):
        raise ModelError('Choose a dedicated local practice folder with non-sensitive files.')
    # Restrict reparse points, including Windows shortcuts and cloud placeholders.
    for parent in (folder, *folder.parents):
        if getattr(parent.lstat(), 'st_file_attributes', 0) & 0x400 or parent.is_symlink():
            raise ModelError('Linked folders are unavailable.')
    results=[]
    with os.scandir(folder) as entries:
        for i,entry in enumerate(entries):
            if i >= 500:
                raise ModelError('Choose a smaller folder with fewer than 500 entries.')
            name = entry.name
            if (Path(name).suffix.lower() not in TYPES or PRIVATE.search(name)
                    or not re.fullmatch(r'[\w][\w ().-]{0,36}', name)
                    or not entry.is_file(follow_symlinks=False)):
                continue
            stat = entry.stat(follow_symlinks=False)
            if getattr(stat,'st_file_attributes',0) & (0x400 | 0x2 | 0x4):
                continue
            results.append(File(name, stat.st_size, stat.st_mtime_ns, stat.st_ino))
    return tuple(sorted(results, key=lambda f:f.name.casefold())[:5])


class Folder:
    def __init__(self, directory):
        self.directory = Path(directory).absolute()
        self.files = scan(self.directory)
        if not self.files:
            raise ModelError('No supported files. Choose a folder containing simple media or documents.')
        self.pending = None

    def public(self):
        return [{'name':f.name, 'icon':TYPES[Path(f.name).suffix.lower()],
                 'size':f'{f.size/1024:,.0f} KB'} for f in self.files]

    def check(self):
        if scan(self.directory) != self.files:
            raise ModelError('The folder changed. Restart with a fresh selection.')

    def propose(self, result):
        self.pending = None
        self.check()
        x,y = result['x'], result['y']
        row = (y-210)//65
        if not (369 <= x < 1089 and 0 <= row < len(self.files) and (y-210)%65 < 63):
            raise ModelError('The model missed the file list. No action was taken.')
        token = secrets.token_urlsafe(24)
        self.pending = (token, self.files[row], time.monotonic()+60)
        return dict(result, token=token, name=self.files[row].name)

    def reveal(self, token, name):
        pending, self.pending = self.pending, None
        if (not pending or token != pending[0] or name != pending[1].name
                or time.monotonic() >= pending[2]):
            raise ModelError('Expired or changed selection. Preview again.')
        self.check()
        path = self.directory / pending[1].name
        # Fixed program, native selection flag, no shell, no user command line.
        subprocess.Popen([str(Path(os.environ['SystemRoot'])/'explorer.exe'), '/select,', str(path)],
                         shell=False)
        return {'name':name}


def choose():
    if os.name != 'nt':
        raise ModelError('Folder selection requires Windows.')
    import ctypes
    from tkinter import Tk, filedialog
    root = Tk()
    root.withdraw()
    try:
        name = filedialog.askdirectory(title='Pick a local folder with non-sensitive files',mustexist=True)
    finally:
        root.destroy()
    if not name:
        raise SystemExit('Folder selection canceled.')
    directory = Path(name).absolute()
    if directory.drive.startswith('\\') or ctypes.windll.kernel32.GetDriveTypeW(directory.anchor) != 3:
        raise ModelError('Select a folder on a fixed local disk.')
    return Folder(directory)
