# Freefall

Use a Windows scratchpad or a compatible Notepad window. Ask a question, review a rewrite, find a phrase or put exact text into the note. Freefall checks the result after you approve an edit.

## Paste this into Claude Code on Windows

> Set up https://github.com/hyrumhurst1/freefall on my Windows PC using its CLAUDE.md, check my hardware, start the app, verify it works and give me the local link.

Use an assistant with terminal access on that PC. [CLAUDE.md](CLAUDE.md) contains the setup instructions. Direct mode works offline with Python 3.11+, without extra packages, an API key or a GPU. AI replies require a separate model.

## Run it yourself

[Download the ZIP](https://github.com/hyrumhurst1/freefall/archive/refs/heads/main.zip), extract it and double-click **Start.cmd**. Or open PowerShell in the extracted folder and run one command.

```powershell
.\Setup.cmd
```

The launcher checks Python and available NVIDIA memory, verifies the local interface and opens [Freefall](http://127.0.0.1:8787/). Use the printed address if you chose another port. Keep the terminal open. Press Ctrl+C there to shut down the server.

1. Choose **New scratchpad**. Select **Direct** and **Append**. Enter a sentence, for example “Save the Friday edit for review.”
2. Choose **Preview**. Check the text, approve the edit and verify it appeared in the scratchpad. Try **Find** with “Friday”.
3. With a model configured, try **Ask** with “Which edit did I mention?” or **Rewrite** with “Turn the note into a checklist.” Review proposed text before applying it.

The scratchpad is temporary. Copy text you want to keep before closing it. **Choose window** lists supported visible Windows Notepad editors. Use a non-sensitive test note. Actions are scoped to that editor and require a fresh preview if the note changes. Freefall cannot take over arbitrary programs.

![Freefall Desktop interface](docs/desktop.png)

## Which setup fits my computer?

| Route | Runs on your PC | What can leave your PC |
| --- | --- | --- |
| Direct | Windows editor actions, no AI | Nothing |
| Local AI | A compatible local model server | Nothing via Freefall |
| Hybrid | Local vision plus an OpenRouter planner | Task instructions and, for Ask or Rewrite, the full note |
| Cloud | Freefall only, inference via OpenRouter | Instructions, note text for Ask or Rewrite, editor image for visual actions |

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
python guide/estimate.py --example --steps 10
```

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
```

Set `PW_BIN` to an installed Chromium-compatible executable. The test launches a separate headless browser and stubs all model requests and Explorer calls.

## License

Original code and documentation are [MIT licensed](LICENSE). The bundled [Geist Sans](https://github.com/vercel/geist-font) variable font from `geist@1.10.0` is © 2023 Vercel in collaboration with basement.studio and distributed under [SIL OFL 1.1](freefall/static/Geist-LICENSE.txt). Model weights and inference runtimes are separate downloads under their own terms.
