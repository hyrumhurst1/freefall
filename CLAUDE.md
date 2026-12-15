# Set up Freefall

These steps apply when the user requests setup. Use a local terminal on the computer that will run Freefall. A chat without terminal access can point Windows users to Start.cmd.

1. Work in the user's chosen folder. If there is no checkout yet, run `git clone --branch beta/mac-desktop --single-branch https://github.com/hyrumhurst1/freefall.git` into a new directory and enter it. For an existing copy, confirm the origin and inspect local changes first. Never overwrite a user's work. If Git is missing, the official main ZIP linked from README works too.
2. Read README.md and inspect Setup.cmd, setup_freefall.py and [freefall/hardware.py](freefall/hardware.py). Check Python 3.11+ using the system interpreter. On macOS or Linux, follow the platform instructions below instead of the Windows steps. On Windows, run `.\Setup.cmd --check` from the root. This checks Python 3.11+, reports available memory and current load and starts then closes a temporary local server. It never captures a window, downloads a model or calls a paid service.
3. If Python is missing, ask before installing it. Prefer an official user-scoped Python 3.11+ distribution from https://www.python.org/downloads/windows/. Reopen the shell after installation and rerun the check. No pip or administrator rights are required. Report any other failed check and investigate it before continuing.
4. Start Direct immediately unless the user requested a specific model. Run `.\Setup.cmd --no-browser` as a long-running background task on the same PC. Keep that task alive. If the port belongs to a different service, retry with `--port 0`. Reuse a healthy existing Freefall session. Restart only with consent if its settings need to change.
5. Check the printed loopback URL with one local GET. Expect HTTP 200 and the Freefall Desktop HTML. The launcher already checks the configuration and assets. Never print the configuration response, which contains a session token. Give the user the exact URL, the verified mode, how to stop the server and a first task from README. Let the user choose an editor, approve each action and save their own work.

## macOS beta

Read [docs/MAC.md](docs/MAC.md). Confirm that the user wants the isolated PyObjC install before running `bash Start-Mac.command --install --check`. For an existing Mac installation, skip `--install`. Launch `bash Start-Mac.command --no-browser`, verify the printed loopback URL with a GET and leave any note creation to the user. Explain that the AppKit beta is unverified on macOS. Only Freefall's own scratchpads are supported. The optional disposable native tests need a graphical login and user consent. Never request global Accessibility or screen recording permissions.

## Linux playground

Use Python 3.11+ and run `python3 setup_freefall.py --check`. Then start `python3 setup_freefall.py --no-browser` and verify the printed address plus `/practice` with a local GET. Give that playground URL to the user. The scripted demo needs no model. Pointing requires a working local vision server. Linux has no native desktop control.

## Match hardware to the task

Use the launcher report or `python -m freefall.hardware --json` (python3 on macOS and Linux). Report current available memory and load, disk headroom and one recommended next step. Check the actual weights drive before a download. Repeat under representative load. A missing reading is unknown. Use GUIDE.txt for thresholds and commands.

- Apple silicon has a single shared pool. Treat free plus inactive pages as an estimate, respect memory pressure and leave room for the OS. Test a compatible Metal runtime.
- On Windows or Linux, use the available VRAM of a single GPU. Never add up cards or count host RAM as VRAM. Test a compatible CUDA runtime on NVIDIA.
- Start with Nano 9B and its matching F16 projector if they fit. Mini 35B activates about 3B parameters per token but needs room for the full model. Verify runtime support and compare measurements. Never promise a speedup.
- With user-approved local servers, run `python -m benchmark` for each candidate and save separate JSON reports in fresh files. Run `python -m freefall.hardware --compare a.json b.json`. Explain hits, first request, warm median, sample count and the narrow synthetic scope. Distinguish bundled examples from new measurements.

## Optional MCP

Only if requested, follow [docs/MCP.md](docs/MCP.md) for the specific client. Explain registration scope and dependency installation. Keep the default read-only tools unless the user explicitly asks for reviewed scratchpad drafts. A regular setup needs neither MCP nor a change to the assistant's configuration.

## Optional AI

Direct uses platform editor controls without a model. Tell the user what is ready and what still needs setup. Do not present Direct as AI. If they want AI, offer the best route from GUIDE.txt based on available hardware.

- **Local AI**. Reuse a user-approved loopback server or start their existing llama.cpp with the model and projector using Start-Model.ps1. Ask before downloading runtimes or large weights. State the source, disk footprint and memory needs first. After permission, check the model ID and run `python -m benchmark` with the bundled synthetic image to test local pointing.
- **Cloud**. A basic laptop can use OpenRouter. Get permission before enabling paid services. Ask the user to set their key privately in the app's environment. Never request a key in chat, read it out, save it to a file or commit it. Choose model IDs with the user. Ask and Rewrite require only a planner and key. Cloud Click needs image support and a single normalized target as described in GUIDE.txt. Never send a test prompt, editor text or screenshot to an outside provider without consent.
- **Hybrid**. The planner runs through OpenRouter and visual pointing still needs the local server. Explain that Ask and Rewrite share full note text. Keep paid checks separate from the offline startup check.

For a basic laptop, point the user to the masked PowerShell example in README. Let them run it in their own terminal. Transfer shares only the chosen source text and task with the remote model. Local observation, dictation and file organization are optional. Leave them off during setup. Do not start a microphone, watch a window or scan recordings as a startup test.

Do not change security settings, add startup jobs, expose the app to the network or operate personal windows as part of setup.
