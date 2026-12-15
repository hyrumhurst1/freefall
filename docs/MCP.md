# Use Freefall from Claude Code or Codex

Ask your agent to check the computer first. Hardware advice works without a model, a GPU, an API key or the Freefall app running.

> Connect this checkout to my current coding assistant using docs/MCP.md. Use the default read-only tools. Run freefall_hardware and tell me what fits right now. Ask before downloading weights, starting models or enabling drafts.

The optional bridge runs over standard input and output. Your client launches a private process. The bridge opens no listening port. Windows and macOS can run the hardware and local pointing tools. Only Windows supports reviewed scratchpads. The main app works without the MCP package.

## Install

Start in the root of a trusted Freefall checkout. Use Python 3.11 or later and a fresh environment. The examples assume you have the CLI for your chosen assistant. Run **one** of the two registration lines. Claude Code's local scope applies in the current project. To use another project, set the absolute paths below first, then change into that project before the Claude command. Codex registers the server in your user configuration.

### Windows PowerShell

```powershell
python -m venv .venv/mcp
$python = (Resolve-Path .venv/mcp/Scripts/python.exe).Path
$bridge = (Resolve-Path freefall/mcp.py).Path
& $python -m pip install "mcp==1.30.0"

# Claude Code
claude mcp add --scope local --transport stdio freefall -- "$python" -I "$bridge"

# Or Codex
codex mcp add freefall -- "$python" -I "$bridge"
```

### macOS terminal

```sh
python3 -m venv .venv/mcp
python="$PWD/.venv/mcp/bin/python"
bridge="$PWD/freefall/mcp.py"
"$python" -m pip install "mcp==1.30.0"

# Claude Code
claude mcp add --scope local --transport stdio freefall -- "$python" -I "$bridge"

# Or Codex
codex mcp add freefall -- "$python" -I "$bridge"
```

Start a new assistant session. Ask it to call `freefall_hardware` and summarize the recommendation. If detection fails, run the [hardware check](../README.md) directly. If the checkout moves, register the new paths.

## What the agent can do

| Tool | Input | Result |
| --- | --- | --- |
| `freefall_hardware` | None | Memory, GPU where available, load, disk headroom and setup advice. |
| `freefall_test_point` | None | A single [synthetic benchmark](../benchmark/README.md) prediction with hit or miss and elapsed milliseconds. |
| `freefall_point` | `task` and `png_base64` | Predicted x and y in pixels from the image's top left, dimensions and elapsed time. No click. |
| `freefall_draft` | `text` | Optional on Windows. A person must approve the displayed text before it goes into a fresh unsaved Freefall scratchpad. Returns status only. |

### Test a model

Start your own trusted local vision server first. The [setup guide](../GUIDE.txt) covers NorthCUA. The default is `http://127.0.0.1:8080/v1` with alias `northcua-nano`. If your server uses a different port or alias, pass `FREEFALL_LOCAL_URL` and `FREEFALL_LOCAL_MODEL` through your MCP client's server environment. The bridge accepts literal loopback HTTP endpoints only. Avoid local proxies that forward requests elsewhere.

> Run freefall_test_point once. Report the target, hit or miss, and latency. Do not move the mouse.

For a custom image, the caller supplies raw base64 PNG data with no prefix, URL or path. Use a small crop to fit client message limits. Freefall accepts up to 8 MB, 4096 pixels per side and 9 megapixels. Only share images you intend the assistant to see. The MCP client or its provider may process inputs and outputs even when Freefall's model runs locally.

### Enable reviewed drafts on Windows

Append `--allow-drafts` after `"$bridge"` on your chosen registration line. Remove any existing registration first. The dialog defaults to No. Never approve it through another automation. Drafts support up to 500 UTF-16 code units and 11 lines of plain text. Close the pad when finished. If a request times out, inspect any open dialog or note before trying again.

> Propose a new Freefall scratchpad containing “Review local memory before choosing a model.” Wait for me to approve the Windows prompt.

The bridge has no tools for reading personal windows, opening user paths, operating the mouse, starting a microphone, submitting commands, approving a prompt or contacting OpenRouter. The host assistant's other tools have their own permissions.

## Verify or disconnect

Use the environment above to run the protocol tests. They exercise the official SDK client over stdio and a loopback model double. They use no paid services and open no windows.

```powershell
& $python -m unittest discover -s tests -p test_mcp.py -v
```

On macOS use `"$python" -m unittest discover -s tests -p test_mcp.py -v`. The Windows registration syntax was checked against both CLIs. The macOS commands have not been run on a Mac.

Remove just the registration for your chosen client with `claude mcp remove --scope local freefall` in the registered project or `codex mcp remove freefall`. Restart the assistant session.
