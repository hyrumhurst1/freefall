# Freefall | Mac beta

**Experimental branch.** The Mac driver has not yet been verified on physical Mac hardware or a macOS runner. Use disposable notes and copies of recordings. The [stable Windows version](https://github.com/hyrumhurst1/freefall/tree/main) stays separate.

## Mac quick start

```sh
git clone --branch beta/mac-desktop --single-branch https://github.com/hyrumhurst1/freefall.git freefall-mac
cd freefall-mac
bash Start-Mac.command --install --check
bash Start-Mac.command
```

The installer creates an isolated Python environment and downloads the Cocoa bridge. [Mac setup, permissions and smoke test](docs/MAC.md) explains how to use two AppKit notes. Paste text from TextEdit into a scratchpad yourself. This build has no control over other Mac apps or the desktop pointer.

Turn meeting notes into a checklist in a second window, watch a selected editor or organize a recording by date. This branch supports Windows and experimental Mac scratchpads. It previews changes, asks for approval and verifies the result.

## Paste this into Claude Code or Codex

> Set up the beta/mac-desktop branch of https://github.com/hyrumhurst1/freefall on this computer in a new checkout. Follow docs/MAC.md on Mac, check the current hardware and load, start the supported mode and give me the verified local link, asking before downloads, MCP registration or paid calls.

Use an assistant with terminal access on that computer. [Claude Code](CLAUDE.md) and [Codex](AGENTS.md) share the same setup steps. On Windows, Direct works offline with Python 3.11+, without extra packages, an API key or a GPU. AI replies require a separate model. On Linux, try the playground and local pointing benchmark.

Want to keep Freefall available as a tool? The [optional MCP bridge](docs/MCP.md) lets Claude Code or Codex check hardware and test local pointing. Setup alone leaves the bridge off.

### Basic laptop with OpenRouter

> Set up https://github.com/hyrumhurst1/freefall on my Windows laptop using CLAUDE.md. Check Direct locally. Skip model downloads. Show me how to launch Cloud with the private PowerShell prompt in README. Never ask me to paste a key into chat. Leave the first paid preview to me.

To start Cloud yourself, close any earlier Freefall server and open a **new private PowerShell** in the project folder. Paste this block, then type your key into the masked prompt. The key is passed to the app through its environment. Close this PowerShell after stopping Freefall.

```powershell
$secret = Read-Host 'OpenRouter key' -AsSecureString
try {
    $env:OPENROUTER_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
    $env:FREEFALL_PLANNER_MODEL = 'google/gemini-3.5-flash-lite'
    $env:FREEFALL_CLOUD_MODEL = 'google/gemini-3.8-flash'
    .\Setup.cmd
} finally {
    $env:OPENROUTER_API_KEY = $null
    $secret.Dispose()
}
```

Choose **Cloud** for a remote preview. [Flash Lite](https://openrouter.ai/google/gemini-3.5-flash-lite) is a suggested text planner. [Flash](https://openrouter.ai/google/gemini-3.8-flash) is a suggested vision model for Cloud clicks. These are starting points and have not been live-tested or benchmarked in Freefall. Check provider rates first. Each remote preview requires approval and may cost money. For text alone, omit the vision model. Hybrid uses the remote planner with local vision.

## Run it yourself on Windows

[Download the ZIP](https://github.com/hyrumhurst1/freefall/archive/refs/heads/main.zip), extract it and double-click **Start.cmd**. Or open PowerShell in the extracted folder and run one command.

```powershell
.\Setup.cmd
```

The launcher checks Python, memory, disk space and current load, verifies the local interface and opens [Freefall](http://127.0.0.1:8787/). Use the printed address if you chose another port. Keep the terminal open. Press Ctrl+C there to shut down the server.

1. Choose **New scratchpad**. Select **Direct** and **Append**. Enter a sentence, for example “Save the Friday edit for review.”
2. Choose **Preview**. Check the text, approve the edit and verify it appeared in the scratchpad. Try **Find** with “Friday”.
3. With a model configured, try **Ask** with “Which edit did I mention?” or **Rewrite** with “Turn the note into a checklist.” Review proposed text before applying it.

The scratchpad is temporary. Copy text you want to keep before closing it. **Choose window** lists supported visible Windows Notepad editors. Use a non-sensitive test note. Actions are scoped to the selected editor and require a fresh preview if the note changes. Freefall cannot take over arbitrary programs.

## Try a complete Windows task

Open a separate Notepad window with a few meeting notes. In Freefall, choose a scratchpad as the destination and select **Bring in another note**. Choose the Notepad window as the source. In Direct mode you can copy its contents. With a model, try “Extract a checklist. Include who owns each task and when it's due.”

Review the proposed addition and approve it. Freefall rechecks both notes, appends once, verifies the result and selects the new text. The source stays untouched. If a document changes, inspect it and preview again. A remote transfer shares the source and task with OpenRouter after your confirmation. The destination stays local.

- **Watch** refreshes the selected editor locally about every 1.5 seconds for up to 20 minutes. Stop it with the same control. It never records the rest of your desktop.
- **Float** keeps the controls on top in supported desktop browsers. **Listen** uses Windows speech recognition for up to 45 seconds. You still approve changes and remote requests yourself.
- **Recordings** searches one folder on your PC by media type and date. Review one move into a dated folder, then check the result or undo the latest move in the same session. No model or media upload is required.

![Freefall Desktop interface](docs/desktop.png)

## Which setup fits my computer?

Run `python -m freefall.hardware` in the project folder while your usual apps are open. Use `python3` on Mac or Linux. Add `--json` for a structured report. The [hardware check](freefall/hardware.py) reads aggregate system counters locally without starting a server, installing anything or contacting a model.

Freefall checks the available memory on one NVIDIA GPU or estimates the headroom in Apple silicon's shared pool. The [hardware guide](GUIDE.txt) explains when to try NorthCUA Nano 9B and how to compare it against a larger mixture-of-experts model. The recommendation is a starting point. Measure pointing accuracy and latency on your own computer.

| Route | Runs on your PC | What can leave your PC |
| --- | --- | --- |
| Direct | Windows editor actions, no AI | Nothing |
| Local AI | A compatible local model server | Nothing via Freefall |
| Hybrid | Local vision plus an OpenRouter planner | Instructions plus the full note for Ask or Rewrite, or the source note for Transfer |
| Cloud | Freefall only, inference via OpenRouter | Same text as Hybrid, or instructions and the editor image for a visual click |

**No dedicated GPU?** Start with Direct for literal edits and Find. For AI without local model weights, use Cloud. Ask and Rewrite need only an OpenRouter key and planner model ID. Cloud Click also needs a vision model ID. Every remote preview requests approval and may cost money even if you discard the result. A Claude Code subscription does not provide an OpenRouter key.

[Setup guide](GUIDE.txt) covers model files, server launch, OpenRouter variables, memory and cost estimates. [Start-Model.ps1](Start-Model.ps1) starts an existing llama.cpp installation with NorthCUA Nano and its matching projector. Use a separate local text model for prose if available.

## Practice and file selection

The [playground](http://127.0.0.1:8787/practice) has a scripted demo and a model-powered pointing test. Load a local PNG there to preview a target with local vision. For manual planning with a separate chat, use [this task-only example](examples/planner.txt) with non-sensitive inputs.

**Start-Folder.cmd** opens a folder picker and lets you preview a file selection with local vision. Confirm to highlight the file in Explorer. Freefall leaves the file closed. See the guide for limits.


## Measure your setup

On one RTX 5070 Ti, NorthCUA Nano 9B Q6_K hit all nine targets on the same synthetic file browser image in two runs. The first prediction took 736 ms after server startup, with a median of 448 ms for the next eight calls. These results only measure this one scene. A new screen can take longer.

Run the [nine-target benchmark](benchmark/README.md) on your own machine or inspect [the raw results](benchmark/rtx-5070-ti.json). See [GUIDE.txt](GUIDE.txt) for the timing and cost calculator, its assumptions and hardware guidance.

```powershell
python -m benchmark
python -m freefall.hardware --compare benchmark/rtx-5070-ti.json
python guide/estimate.py --example --steps 10
```

The benchmark needs a running local vision server. The comparison command reads saved results offline. Replace the example path with two or more JSON files from your own runs to compare candidates.

## Development

Run the offline application tests from the project root.

```powershell
python -m unittest discover -s tests
python -m unittest discover -s guide
```

For an optional browser test, start the app with Setup.cmd. In a second console with Node.js installed, run

```powershell
npm install --prefix artifacts --no-audit --no-fund playwright-core@1.61.1
$env:NODE_PATH = "$PWD\artifacts\node_modules"
$env:PW_BIN = "C:\Program Files\Google\Chrome\Application\chrome.exe"
node tests/ui.cjs
node tests/ui-native.cjs
node tests/ui-companion.cjs
```

Set `PW_BIN` to an installed Chromium-compatible executable. Each suite launches a separate headless browser. The suites stub editor actions, dictation, model requests and Explorer calls. For optional protocol checks, see the [MCP tests](docs/MCP.md#verify-or-disconnect).

## License

Original code and documentation are [MIT licensed](LICENSE). The bundled [Geist Sans](https://github.com/vercel/geist-font) variable font from `geist@1.10.0` is © 2023 Vercel in collaboration with basement.studio and distributed under [SIL OFL 1.1](freefall/static/Geist-LICENSE.txt). Model weights and inference runtimes are separate downloads under their own terms.
