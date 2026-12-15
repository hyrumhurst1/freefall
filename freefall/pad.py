"""Standalone unsaved Windows note. Stays open after the Freefall server stops."""
import ctypes as c
from ctypes import wintypes as w
from .win_editor import (U, K, G, PAD, BOOL, DWORD, UINT, HW, P, PROC, UP, LP,
                         fn, message, set_dpi, LIMIT)

class WindowClass(c.Structure):
    _fields_ = [('style', UINT), ('proc', PROC), ('extra', c.c_int), ('window', c.c_int),
                ('instance', HW), ('icon', HW), ('cursor', HW), ('brush', HW),
                ('menu', w.LPCWSTR), ('name', w.LPCWSTR)]


def main():
    set_dpi(-4)
    G.GdiSetBatchLimit(1)
    create = fn(U,'CreateWindowExW',HW,DWORD,w.LPCWSTR,w.LPCWSTR,DWORD,
                c.c_int,c.c_int,c.c_int,c.c_int,HW,HW,HW,P)
    move = fn(U,'MoveWindow',BOOL,HW,c.c_int,c.c_int,c.c_int,c.c_int,BOOL)
    default = fn(U,'DefWindowProcW',LP,HW,UINT,UP,LP)
    focus = fn(U,'SetFocus',HW,HW)
    instance = fn(K,'GetModuleHandleW',HW,w.LPCWSTR)(None)
    confirm = fn(U,'MessageBoxW',c.c_int,HW,w.LPCWSTR,w.LPCWSTR,UINT)
    color = fn(G,'SetTextColor',DWORD,HW,DWORD)
    background = fn(G,'SetBkColor',DWORD,HW,DWORD)
    brush = fn(G,'CreateSolidBrush',HW,DWORD)(0x191512)
    edit = None

    @PROC
    def dispatch(hwnd, msg, a, b):
        if msg == 0x133:  # WM_CTLCOLOREDIT
            color(a, 0xFBF7F2)
            background(a, 0x191512)
            return brush
        if msg == 5 and edit:
            move(edit,12,12,max(1,(b & 65535)-24),max(1,(b >> 16)-24),True)
            return 0
        if msg == 7 and edit:
            focus(edit)
            return 0
        if msg == 0x10 and edit and message(edit, 0xE):
            if confirm(hwnd,'This scratchpad is unsaved. Copy any text you need before closing. Close anyway?',
                       'Freefall',0x134) != 6:
                return 0
        if msg == 2:
            U.PostQuitMessage(0)
            return 0
        return default(hwnd, msg, a, b)

    cls = WindowClass(3,dispatch,0,0,instance,None,fn(U,'LoadCursorW',HW,HW,P)(None,32512),
                      brush,None,PAD)
    if not fn(U,'RegisterClassW',w.ATOM,c.POINTER(WindowClass))(c.byref(cls)):
        raise c.WinError(c.get_last_error())
    window = create(0,PAD,'Freefall  /  Scratchpad  ·  Unsaved',0x00CF0000,
                    85,95,760,510,None,None,instance,None)
    if not window:
        raise c.WinError(c.get_last_error())
    edit = create(0,'EDIT','',0x503010C4,12,12,720,430,window,1,instance,None)
    if not edit:
        raise c.WinError(c.get_last_error())
    font = fn(G,'CreateFontW',HW,c.c_int,c.c_int,c.c_int,c.c_int,c.c_int,
              DWORD,DWORD,DWORD,DWORD,DWORD,DWORD,DWORD,DWORD,w.LPCWSTR)(
              -22,0,0,0,400,0,0,0,1,0,0,5,0,'Segoe UI')
    message(edit,0x30,font,1)
    message(edit,0xC5,LIMIT)
    fn(U,'ShowWindow',BOOL,HW,c.c_int)(window,4)  # SW_SHOWNOACTIVATE
    event = w.MSG()
    pull = fn(U,'GetMessageW',BOOL,c.POINTER(w.MSG),HW,UINT,UINT)
    while pull(c.byref(event),None,0,0)>0:
        U.TranslateMessage(c.byref(event))
        U.DispatchMessageW(c.byref(event))


if __name__ == '__main__':
    main()
