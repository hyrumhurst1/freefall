"""macOS recording picker and no-overwrite local rename helpers."""
import ctypes
import os
from pathlib import Path
import stat
import subprocess

from .model import ModelError


def pick(source):
    if source == 'downloads':
        return Path.home()/'Downloads'
    # The script is fixed. The caller cannot supply a path or an Apple event.
    picker = 'POSIX path of (choose folder with prompt "Choose a local recording folder")'
    result = subprocess.run(['/usr/bin/osascript','-e',picker], stdin=subprocess.DEVNULL,
                            capture_output=True, text=True)
    if result.returncode or not result.stdout.strip():
        raise ModelError('Folder selection canceled or unavailable.')
    return Path(result.stdout.removesuffix('\n'))


def validate(path):
    home = Path.home()
    if (not path.is_relative_to(home) or path == home or 'Library' in path.parts or
            any(part.startswith('.') for part in path.parts) or
            path.lstat().st_dev != home.stat().st_dev):
        raise ModelError('Choose a local non-sensitive folder inside your home directory.')


def hidden(info):
    return bool(getattr(info,'st_flags',0) & (stat.UF_HIDDEN | getattr(stat,'SF_DATALESS',0x40000000)))


def folder(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or hidden(info):
        raise ModelError('Linked, hidden and cloud folders are unavailable.')
    return info.st_dev, info.st_ino


def open_dir(stack, path):
    # Resolve every component from an already open directory, refusing symlinks.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open('/',flags)
    stack.callback(os.close,fd)
    for part in path.parts[1:]:
        fd = os.open(part, flags, dir_fd=fd)
        stack.callback(os.close,fd)
    return fd


def move(stack, item, reverse):
    source, output = item.source, item.destination
    base = open_dir(stack,source.parent)
    root = os.fstat(base)
    if (root.st_dev,root.st_ino) != item.root_id:
        raise ModelError('The selected directory changed. Please scan again.')
    target = base
    for part in ('Recordings', item.modified.date().isoformat()):
        if not reverse:
            try:
                os.mkdir(part,mode=0o700,dir_fd=target)
            except FileExistsError:
                pass
        target = os.open(part,os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,dir_fd=target)
        stack.callback(os.close,target)
        info = os.fstat(target)
        if hidden(info) or info.st_dev != root.st_dev:
            raise ModelError('The output folder is unavailable.')
    left,right = (target,base) if reverse else (base,target)
    name = os.fsencode(source.name)
    ino = os.stat(name,dir_fd=left,follow_symlinks=False)
    if (not stat.S_ISREG(ino.st_mode) or ino.st_nlink != 1 or hidden(ino) or
            (ino.st_dev,ino.st_ino,ino.st_size,ino.st_mtime_ns) != item.stamp):
        raise ModelError('The selected recording changed.')
    # Darwin RENAME_EXCL forbids replacing an existing destination atomically.
    rename = ctypes.CDLL('/usr/lib/libSystem.B.dylib',use_errno=True).renameatx_np
    rename.argtypes = [ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(left,name,right,name,4) != 0:
        raise ModelError('Unable to move the recording. Check for a collision or missing permission.')
