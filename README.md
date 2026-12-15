# Freefall

**Can a local model find the right file from the pixels on a screen?** Type a task, watch the cursor move, and inspect the proposed target. Start with the practice desktop, try a PNG, or ask Windows Explorer to reveal a file after you approve it.

Freefall is an independent, single-step experiment. It does not control other apps, move your actual pointer, or run a desktop automation loop.

![Freefall showing NorthCUA Nano pointing at Flight plan.pdf in the practice desktop](docs/preview.png)

## First run

Install Python 3.11 or newer. No Python packages, accounts or model downloads are needed for Demo. Download and extract this project, then double-click **Start.cmd** on Windows. Alternatively, from the project folder run

```powershell
python -m freefall
```

The app opens [127.0.0.1:8787](http://127.0.0.1:8787/). Leave the console open. To use a different port or open the browser manually, use `python -m freefall --port 8788 --no-browser`. Press Ctrl+C in the console to stop.

1. Leave **Demo** selected. Click **Preview click** for “Select Flight plan.pdf”.
2. Review the marked point. Press **Apply in demo** to select the row or **Discard preview** to try again. Demo matches names with rules and makes no inference requests.
3. Start the model server using [the setup guide](GUIDE.txt). Switch to **Local** and try “Find the image of the mountains”. The vision model sees the flattened image and a text instruction. It receives no element coordinates.

## Try your own screen

**Open screenshot** takes a PNG up to 8 MB, 4096 pixels per dimension and nine megapixels. It forces Local mode. Ask for a visible control and inspect the marker. This mode only points at the uploaded image.

**Start-Folder.cmd** or `python -m freefall --folder` opens a Windows folder picker. Choose a small, non-sensitive folder on a fixed local drive. A fresh folder with copies of a few sample documents or media files works best. The app displays up to five supported files alphabetically in its own view. It sends an image of the names, sizes and types to the local model. It does not read file contents.

Preview a target. Check the filename before choosing **Reveal in Explorer** and confirming **Reveal file**. The app rechecks the displayed list and rejects changed or expired selections. It asks Explorer to select the file and leaves the file closed. Restart to choose another folder. This mode requires the standard Windows Python installation with Tk support. Close the first server or select a different port before switching launchers.

## Model routes

| Route | Planner | Vision model | OpenRouter receives |
| --- | --- | --- | --- |
| Demo | None | Name matching | Nothing |
| Local | Optional local model | NorthCUA Nano or compatible | Nothing |
| Hybrid | OpenRouter | Local | Task text |
| Cloud | OpenRouter | OpenRouter | Task text and practice image |

By default, Local expects an image-capable Chat Completions server at `http://127.0.0.1:8080/v1`, serving `northcua-nano`. The expected output is a single point with each axis normalized from 0 to 1000. The [model launcher](Start-Model.ps1) uses preinstalled llama.cpp, NorthCUA Nano Q6_K and its matching F16 projector. Files and detailed environment settings are in [GUIDE.txt](GUIDE.txt).

For remote modes, set `OPENROUTER_API_KEY` and `FREEFALL_PLANNER_MODEL` in your shell before starting Freefall. Cloud also requires `FREEFALL_CLOUD_MODEL`. Each preview requests approval before sending data. Both remote routes are restricted to the practice desktop. Charges and provider retention policies may apply. Keep personal data out of prompts and use a trusted local inference server. The browser stores the current run list in memory. Freefall writes no screenshots or request logs to disk. Provider, browser and model-server behavior is separate.

### Use your existing Codex or Claude chat as a planner

1. Copy the [task-only prompt](examples/planner.txt) into your chat. Try the included sample first. To change it, replace the goal and choices with non-sensitive text you are comfortable sharing.
2. Expect one target, such as `Select Recording.wav`. If the response is `NONE`, clarify your choices. Check the label yourself.
3. Paste only the instruction into **Local** mode. Leave the optional local planner unset. Choose **Preview click** to see where the vision model points.

This manual path requires no account connection in Freefall. The text you paste into your chat goes to that service. The screenshot stays local.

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

For an optional browser test, start the app in Demo mode. In a second console with Node.js installed, run

```powershell
npm install --prefix artifacts --no-audit --no-fund playwright-core@1.61.1
$env:NODE_PATH = "$PWD\artifacts\node_modules"
$env:PW_BIN = "C:\Program Files\Google\Chrome\Application\chrome.exe"
node tests/ui.cjs
```

Set `PW_BIN` to an installed Chromium-compatible executable. The test launches a separate headless browser and stubs all model requests and Explorer calls.

## License

Original code and documentation are [MIT licensed](LICENSE). The bundled [Geist Sans](https://github.com/vercel/geist-font) variable font from `geist@1.10.0` is © 2023 Vercel in collaboration with basement.studio and distributed under [SIL OFL 1.1](freefall/static/Geist-LICENSE.txt). Model weights and inference runtimes are separate downloads under their own terms.
