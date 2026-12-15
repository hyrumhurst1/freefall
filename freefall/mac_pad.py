"""Private child process. One native plain-text editor, controlled only via stdin."""
import base64
import json
import sys
import threading
import time

import AppKit as A
from Foundation import NSObject, NSMakeRect, NSMakeSize
from PyObjCTools import AppHelper


def units(text):
    return len(text.encode('utf-16-le')) // 2


class Refuse(Exception):
    pass


class Delegate(NSObject):
    def windowShouldClose_(self, sender):
        return can_close()

    def windowWillClose_(self, notification):
        app.stop_(None)

    def applicationShouldTerminate_(self, sender):
        return A.NSTerminateNow if can_close() else A.NSTerminateCancel


def can_close():
    if not str(view.string()):
        return True
    prompt = A.NSAlert.alloc().init()
    prompt.setMessageText_('Close this unsaved scratchpad?')
    prompt.setInformativeText_('Copy any text you want to keep before closing.')
    prompt.addButtonWithTitle_('Keep open')
    prompt.addButtonWithTitle_('Close without saving')
    return prompt.runModal() == A.NSAlertSecondButtonReturn


def state():
    if not window.isVisible() or window.isMiniaturized() or app.isHidden() or app.modalWindow():
        raise Refuse('Restore the scratchpad and close any open dialog first.')
    if view.hasMarkedText():
        raise Refuse('Finish composing your text before continuing.')
    value = str(view.string())
    if units(value) > 15000 or '\r' in value:
        raise Refuse('Use a plain-text note under 15,000 UTF-16 units with standard Mac line breaks.')
    selected = view.selectedRange()
    frame = window.frame()
    bounds = view.visibleRect()
    scale = window.backingScaleFactor()
    w,h = round(bounds.size.width*scale), round(bounds.size.height*scale)
    if not (32 <= w <= 4096 and 32 <= h <= 4096 and w*h <= 9_000_000):
        raise Refuse('Resize the scratchpad below 4096 pixels per side and 9 megapixels.')
    return dict(text=value, selection=[selected.location, selected.location+selected.length],
                rect=[w,h,frame.origin.x,frame.origin.y,bounds.origin.x,bounds.origin.y,scale])


def capture():
    # Ask our text view to draw only its visible content, even when covered.
    bounds = view.visibleRect()
    bitmap = view.bitmapImageRepForCachingDisplayInRect_(bounds)
    if bitmap is None:
        raise Refuse('Cannot draw this note. Restore its window and retry.')
    view.cacheDisplayInRect_toBitmapImageRep_(bounds,bitmap)
    png = bitmap.representationUsingType_properties_(A.NSBitmapImageFileTypePNG,{})
    return base64.b64encode(bytes(png)).decode('ascii')


def perform(request, current):
    if request['before'] != current:
        raise Refuse('The note changed. Refresh it and preview again.')
    action = request['action']
    before = current['text']
    if action == 'find':
        start,end = request['selection']
        if not (0 <= start < end <= units(before)):
            raise Refuse('Invalid selection.')
        view.setSelectedRange_((start,end-start))
        view.scrollRangeToVisible_((start,end-start))
    elif action == 'point':
        x,y = request['x'],request['y']
        w,h,_,_,left,top,scale = current['rect']
        if not (0 <= x < w and 0 <= y < h):
            raise Refuse('Choose a point inside the note.')
        # NSTextView is flipped. Coordinates are relative to visible top left.
        index = view.characterIndexForInsertionAtPoint_((left+x/scale,top+y/scale))
        if index > units(before):
            raise Refuse('The point did not map to an insertion position.')
        view.setSelectedRange_((index,0))
    elif action in ('append','write','replace'):
        text = request['after']
        if units(text) > 15000 or not text.strip():
            raise Refuse('Check the size and contents of the proposed note.')
        if action == 'append' and not text.startswith(before):
            raise Refuse('Unexpected append. Refresh your preview.')
        start = units(before) if action=='append' else 0
        value = text[len(before):] if action=='append' else text
        view.insertText_replacementRange_(value,(start,units(before)-start))
    else:
        raise Refuse('Unsupported editor action.')
    actual = state()
    if action == 'point' and actual['selection'] != [index,index]:
        raise Refuse('Could not verify the insertion point.')
    return actual


def handle(request):
    op = request['op']
    if op == 'ready':
        return dict(ready=True)
    current = state()
    if op == 'observe':
        current['image'] = capture()
    elif op == 'perform':
        if time.monotonic() >= request['deadline']:
            raise Refuse('Action expired. Check the note before continuing.')
        return perform(request,current)
    elif op != 'state':
        raise Refuse('Unknown request.')
    return current


def reply(request):
    try:
        result = handle(request)
    except Refuse as exc:
        result = dict(error=str(exc))
    except Exception:
        result = dict(error='macOS could not verify the note. Inspect it and refresh.')
    try:
        print(json.dumps(result),flush=True)
    except BrokenPipeError:
        pass


def receive():
    # EOF detaches Freefall. Keep the note available to its owner.
    for line in sys.stdin.buffer:
        AppHelper.callAfter(reply,json.loads(line))


def menu():
    bar = A.NSMenu.alloc().initWithTitle_('Freefall')
    for label, commands in [('Freefall',[('Close scratchpad','performClose:', 'w'),
                                           ('Quit','terminate:','q')]),
                             ('Edit',[('Undo','undo:','z'), ('Redo','redo:','Z'),
                                      ('Cut','cut:','x'), ('Copy','copy:','c'),
                                      ('Paste','paste:','v'), ('Select all','selectAll:','a')])]:
        item = A.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(label,None,'')
        sub = A.NSMenu.alloc().initWithTitle_(label)
        for title,selector,key in commands:
            sub.addItemWithTitle_action_keyEquivalent_(title,selector,key)
        item.setSubmenu_(sub)
        bar.addItem_(item)
    app.setMainMenu_(bar)


if __name__=='__main__':
    number = int(sys.argv[1])
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
    delegate = Delegate.alloc().init()
    app.setDelegate_(delegate)
    menu()
    style = (A.NSWindowStyleMaskTitled | A.NSWindowStyleMaskClosable |
             A.NSWindowStyleMaskResizable | A.NSWindowStyleMaskMiniaturizable)
    delta = 28 * ((number-1) % 4)
    rect = NSMakeRect(100+delta,200-delta,600,360)
    window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        rect,style,A.NSBackingStoreBuffered,False)
    window.setReleasedWhenClosed_(False)
    window.setDelegate_(delegate)
    window.setTitle_(f'Mac scratchpad · {number}')
    window.setAppearance_(A.NSAppearance.appearanceNamed_(A.NSAppearanceNameDarkAqua))
    scroll = A.NSScrollView.alloc().initWithFrame_(window.contentView().bounds())
    scroll.setHasVerticalScroller_(True)
    scroll.setAutohidesScrollers_(True)
    scroll.setAutoresizingMask_(A.NSViewWidthSizable | A.NSViewHeightSizable)
    size = scroll.contentSize()
    view = A.NSTextView.alloc().initWithFrame_(NSMakeRect(0,0,size.width,size.height))
    view.setRichText_(False)
    view.setAllowsUndo_(True)
    view.setUsesFontPanel_(False)
    view.setAutomaticQuoteSubstitutionEnabled_(False)
    view.setAutomaticDashSubstitutionEnabled_(False)
    view.setAutomaticSpellingCorrectionEnabled_(False)
    view.setFont_(A.NSFont.systemFontOfSize_(17))
    view.setTextContainerInset_(NSMakeSize(16,16))
    view.setMinSize_(NSMakeSize(0,size.height))
    view.setMaxSize_(NSMakeSize(1e6,1e6))
    view.setVerticallyResizable_(True)
    view.setHorizontallyResizable_(False)
    view.setAutoresizingMask_(A.NSViewWidthSizable)
    view.textContainer().setContainerSize_(NSMakeSize(size.width,1e6))
    view.textContainer().setWidthTracksTextView_(True)
    scroll.setDocumentView_(view)
    window.setContentView_(scroll)
    window.makeKeyAndOrderFront_(None)
    window.makeFirstResponder_(view)
    app.activateIgnoringOtherApps_(True)
    threading.Thread(target=receive,daemon=True).start()
    app.run()
