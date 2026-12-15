# Set up Freefall on this Windows PC

These steps apply when the user requests setup. Use a local terminal on the Windows PC that will run Freefall. A chat without terminal access can point the user to Start.cmd.

1. Work in the user's chosen folder. If there is no checkout yet, run `git clone https://github.com/hyrumhurst1/freefall.git` into a new directory and enter it. For an existing copy, confirm the origin and inspect local changes first. Never overwrite a user's work. If Git is missing, the official main ZIP linked from README works too.
2. Read README.md and inspect Setup.cmd and setup_freefall.py. Run `.\Setup.cmd --check` from the root. This checks Python 3.11+, reports free NVIDIA memory if available and starts then closes a temporary local server. It never captures a window, downloads a model or calls a paid service.
3. If Python is missing, ask before installing it. Prefer an official user-scoped Python 3.11+ distribution from https://www.python.org/downloads/windows/. Reopen the shell after installation and rerun the check. No pip or administrator rights are required. Report any other failed check and investigate it before continuing.
4. Start Direct immediately unless the user requested a specific model. Run `.\Setup.cmd --no-browser` as a long-running background task on the same PC. Keep that task alive. If the port belongs to a different service, retry with `--port 0`. Reuse a healthy existing Freefall session. Restart only with consent if its settings need to change.
5. Check the printed loopback URL with one local GET. Expect HTTP 200 and the Freefall Desktop HTML. The launcher already checks the configuration and assets. Never print the configuration response, which contains a session token. Give the user the exact URL, the verified mode, how to stop the server and a first task from README. Let the user choose an editor, approve each action and save their own work.

## Optional AI

Direct uses real Windows controls without a model. Tell the user what is ready and what still needs setup. Do not present Direct as AI. If they want AI, offer the best route from GUIDE.txt based on available hardware.

- **Local AI**. Reuse a user-approved loopback server or start their existing llama.cpp with the model and projector using Start-Model.ps1. Ask before downloading runtimes or large weights. State the source, disk footprint and memory needs first. After permission, check the model ID and run `python -m benchmark` with the bundled synthetic image to test local pointing.
- **Cloud**. A basic laptop can use OpenRouter. Get permission before enabling paid services. Ask the user to set their key privately in the app's environment. Never request a key in chat, read it out, save it to a file or commit it. Choose model IDs with the user. Ask and Rewrite require only a planner and key. Cloud Click needs image support and a single normalized target as described in GUIDE.txt. Never send a test prompt, editor text or screenshot to an outside provider without consent.
- **Hybrid**. The planner runs through OpenRouter and visual pointing still needs the local server. Explain that Ask and Rewrite share full note text. Keep paid checks separate from the offline startup check.

For a basic laptop, point the user to the masked PowerShell example in README. Let them run it in their own terminal. Transfer shares only the chosen source text and task with the remote model. Local observation, dictation and file organization are optional. Leave them off during setup. Do not start a microphone, watch a window or scan recordings as a startup test.

Do not change security settings, add startup jobs, expose the app to the network or operate personal windows as part of setup.
