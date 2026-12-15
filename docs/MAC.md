# Freefall on macOS

**Beta, not yet verified on macOS.** Use disposable notes and a synthetic file for the smoke test. From a new folder run

```sh
git clone --branch beta/mac-desktop --single-branch https://github.com/hyrumhurst1/freefall.git freefall-mac
cd freefall-mac
```

Freefall runs its own editable AppKit scratchpads. Open another scratchpad for a source, or paste text from TextEdit. A press of **Watch** refreshes only the selected note. Freefall cannot inspect your other apps, capture the screen, move the system mouse or modify open TextEdit documents. Save your work by copying it into a document before closing the scratchpad.

## Setup

Use a local checkout, macOS with a graphical login and Python 3.11 or newer. Python 3.12 is a good starting point. The first command creates an isolated environment in this checkout and downloads binary wheels for the Cocoa bridge from PyPI. The check never opens your personal windows or calls an AI service.

```sh
bash Start-Mac.command --install --check
bash Start-Mac.command
```

For future starts, use only the second command. Keep Terminal open and use Ctrl+C to stop Freefall. If port 8787 is occupied, run `bash Start-Mac.command --port 0`. If the Cocoa wheel is unavailable, check that you have a supported macOS release and Python version. The optional [playground](http://127.0.0.1:8787/practice) and hardware check can run without Cocoa via `python3 -m freefall` and `python3 -m freefall.hardware`.

## Try two notes

1. Start a **New scratchpad**. This is the destination. Keep it open and switch back to the browser.
2. Choose **Bring in another note**, then **New source scratchpad**. Type or paste a short note there. Try “Maya owes me the budget by Friday. Sam will send the cut on Tuesday.”
3. In Freefall choose **Choose source note** and select the second window by its number. Start with **Direct** to copy the note without any AI service.
4. Preview and approve. Freefall checks both notes, appends once, reads the result back and selects the addition. Open a fresh destination for another test. Mac scratchpads stay open when you stop a session. Restarting the server disconnects existing pads, so copy any text you want to keep first.
5. With a compatible model server, choose **Local AI** and try “Make a checklist with owners and deadlines.” Review the result before approving. A changed note requires a fresh preview. **Place cursor** maps a point in the selected note to a text insertion position.

The [setup guide](../GUIDE.txt) covers loopback model IDs, Apple memory and provider settings. For Apple silicon use a compatible Metal build of llama.cpp. A running local model is optional. Cloud and Hybrid send the source text plus instruction to OpenRouter for a transfer only after separate consent. Provider charges may apply. Freefall never needs your provider key for Direct mode.

## Files and permissions

- Scratchpads require no Accessibility, screen recording, automation, microphone or Full Disk Access permission.
- Recordings scans Downloads or a chosen folder on your local home volume. macOS may ask for folder access. Decline if you do not want to allow it. Avoid synced, linked and private folders. Review the proposed date folder and filename before approving. **Show in Finder** reveals the moved file. Undo is limited to the most recent verified move during a session.
- Microphone dictation and optional MCP scratchpad drafts are Windows-only. Type Mac tasks directly. Float needs a browser with Document Picture-in-Picture.

## Optional manual smoke test

This creates and closes disposable app-owned windows, and uses a synthetic recording under the project's ignored artifacts directory. It does not access real documents or use paid APIs. Run with an active Mac desktop session.

```sh
FREEFALL_TEST_MAC=1 .venv/mac/bin/python -m unittest discover -s tests -p test_mac.py -v
```
