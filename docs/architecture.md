# How VISION runs a task

The local Python process owns the keys, queue and target adapters. The console is a set of static files served on the same loopback port. There is no hosted VISION backend.

## Source components

| Source at import | Included here | Integration |
| --- | --- | --- |
| [OpenUltron at f412cac](https://github.com/SHIPITTOWORLD/OpenUltron/tree/f412cac82da8606dc847585bc82100722e0edec4/src/ultron/server) | [Pilot, desktop, browser and local model helpers](../vision/engines/openultron/) | Extracted the command parser from `pilot_mode.py`, Windows observation, focus checks and input functions from `desktop_control.py`, browser discovery from `browser_control.py` and the Ollama request format from `ultron_brain.py`. VISION limits the command set and asks for approval on each input. |
| [NOCA at 0807956](https://github.com/SHIPITTOWORLD/NOCA/tree/0807956d52a0da2664259973ceb5d1e9122dd00f/agent/src/noca_agent) | [Interaction models and audit helpers](../vision/engines/noca/) | Uses the original Computer Interaction v1 Pydantic models. Extracted retry statuses and redaction from `audit.py`. [The transport](../vision/remote.py) invokes the separately installed NOCA CLI. |

The source tree includes [OpenUltron](../platforms/openultron/) and [NOCA](../platforms/noca/), with upstream licenses and notices. The imported snapshots exclude the prebuilt macOS Ollama executable. The release integrates the following runtime paths.

- A [small Rust launcher](../installer/windows/launcher.rs) runs one desktop session per Windows user session. The packaged runtime serves the loopback console and its tray menu. Windows Pilot uses UI Automation. Desktop mode can open Calculator, Notepad, Paint and File Explorer when installed, switch to visible app windows and use a limited set of editing shortcuts.
- The Android build uses [OpenUltron's Rust/Tauri shell and Kotlin services](../platforms/openultron/android/) with the [phone interface](../platforms/openultron/frontend/). It has a standalone provider router, Android Keystore, voice, lessons and accessibility controls. [Phone pairing](../vision/phone.py) uses a separate temporary Tailscale Serve listener with a scoped key. It never exposes the desktop console or its approval API.
- The [bundled VM manager](../vision/vm.py) starts one QEMU process per disposable task or live session. Live controls serialize manual and agent input. A stale session or frame cannot authorize the next input. Phone submissions cannot attach to that session. The [Debian image](../installer/vm/) contains the [NOCA computer controller](../platforms/noca/controllers/computer_controller/). An unprivileged guest process invokes the controller in-process with a short-lived service credential. Its serial interface accepts only screenshots and single, state-bound clicks, key presses or text entries. The host holds model credentials and handles inference.
- On Windows, QEMU connects its serial device to a single ephemeral loopback listener. The listener closes after accepting the connection. The host checks a fresh launch nonce in the boot response before issuing commands. Linux source builds use subprocess pipes.
- The optional [NOCA wizard](../vision/setup-noca.sh) selects a compatible upstream Go CLI, checks its release archive and runs NOCA's own credential, VM, gateway and sandbox commands. The desktop task adapter drives NOCA Lite over JSON. Heavy images are downloaded on demand.

The broader OpenUltron Python backend, NOCA research agents, evaluation harnesses and other development tools remain available in source. The Windows installer runs VISION's queue. It does not automatically install or run every upstream service. Build scripts and runtime dependencies are listed in [builds](builds.md) and [pyproject.toml](../pyproject.toml).

## Voice and mail

[The Windows worker](../vision/listener.py) feeds microphone audio to a local English Vosk decoder. It ignores non-wake commands outside a conversation. The latest local transcription is available to the Audio panel while the microphone runs. The worker retries a failed microphone after five seconds. The optional Windows status strip receives only fixed state labels and counts. During playback it recognizes only a small set of wake-prefixed interruption commands. The voice session holds up to ten spoken Ask exchanges, separate from the local history database. New voice questions can run while other providers respond. The router reserves the paid request count before network I/O.

[The Gmail reader](../vision/mail.py) checks the new Chrome window, foreground focus, executable and Gmail unread-search route before interacting. It opens a result, reads accessible conversation text, uses Back and follows Older across pages. A change of focus stops the scan. Message text is served in memory through the authenticated local task endpoint. Only progress counts and status go into the task record. Gmail can mark conversations read and hide or clip text.

The Windows microphone check routes two utterances to a private queue. The recognizer must hear a wake phrase, finish the spoken prompt and recognize the follow-up. The check ends after 40 seconds or when the microphone is stopped. No application command is dispatched during this check.

## Local job applications

[The native application flow](../vision/applications.py) starts from a spoken command, a global shortcut, the workspace button or the tray. VISION reads the foreground Chrome URL and asks the user to choose the profile, posting, contact fields and optional attachment. The application request stays on the desktop. The phone API cannot start this flow. The Windows dialog passes data through standard input.

The queue serializes Chrome actions with other desktop inputs. The workflow recognizes a limited set of controls on the selected posting, pauses for unresolved fields and offers one final review. The voice command “Continue” resumes a handoff only. After the user selects **Submit once**, VISION attempts one click and checks for new confirmation text on the site. A timeout or missing confirmation leaves the outcome unverified. This path makes no model requests.

## Execution loop

1. [The server](../vision/server.py) accepts a local authenticated task. [The queue](../vision/tasks.py) keeps up to 12 active tasks, uses four general slots plus two for spoken questions and serializes Windows input. [Desktop shortcuts](../vision/quick.py) run recognized commands locally. [The Windows assistant](../vision/assistant.py) handles global shortcuts, speech and the native review window. [Chrome integration](../vision/chrome.py) uses Windows accessibility in a newly opened window. Phone tasks cannot invoke these shortcuts.
2. Ask needs only the user's prompt. Browser and Windows read text and numbered controls. The optional Screen target captures one window. [Chrome tasks](../vision/chrome_task.py) verify the executable, new window and document origin and can pause for a user to complete a field. The user can then resume the same task. A NOCA observation includes a screenshot and the controller's state ID. A watch reopens its page for each read.
3. [The router](../vision/providers.py) sends one complete inference request at a time. It handles provider cooldowns and checks the task's paid allowance on every attempt. No tool runs inside the retry loop.
4. [The action adapter](../vision/actions.py) parses a single Pilot command. It translates approved command types to NOCA click, key press, shortcut or text input objects. The model cannot name a shell command, pick the target, or mint an approval.
5. [Task approval](../vision/approval.py) checks the target, action and control. Under task approval, routine actions proceed within a 72-action limit. Other actions require a one-use ticket. The built-in offline VM permits task approval for the whole run. External VM actions always require review. Browser controls are checked before dispatch. A stale or obstructed control can trigger a fresh observation before any click. An ambiguous result after dispatch stops the run to avoid repeating an action.
6. The next model receives an updated observation and the completed actions. The console shows the final model report and event history. Verify consequential results yourself.

Watch runs a separate read-only loop with the previous report as context. It excludes metered providers and never dispatches an action. Check intervals begin after the preceding report. A page load failure ends that watch.

## Connect an external NOCA desktop

Follow the [VM and sandbox setup guide](virtual-desktop.md). If you have an existing registered VM and working gateway, you can also create a sandbox from the operator shell.

```sh
noca sandbox create --lite --name vision-lab --base-tag v0.0.1
noca sandbox link vision-lab my-registered-target
noca sandbox tools vision-lab
```

Choose **External VM** and enter `vision-lab`. Leave the Lite session idle. VISION starts its own session, uses `noca task view` and sends one approved action to the computer service at `/actions`. It requests session termination during cleanup and never forces an existing session closed. If the process exits unexpectedly, inspect the session before manually terminating it.

```sh
noca task session status vision-lab
noca task session terminate vision-lab --status interrupted
```

## Local model fallback

Install [Ollama](https://ollama.com/), pull a model that fits the machine and check its exact name with `ollama list`. Enter that name under **API keys → Use an installed Ollama model**. The local adapter uses the native chat endpoint on `127.0.0.1:11434`. Check the model's capabilities before using it with screenshots. Select locally installed weights and keep the Ollama daemon under your control. You can configure Ollama alone. On Windows, **Local only** limits inference to Ollama and blocks website, mail and external VM tasks. With this option off, configured cloud providers can receive task context.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Only metered providers are connected | Choose a paid request allowance in the composer. It resets on the next task. |
| Key rejected | Check project access, credits, selected model ID and key activation. Reopen provider settings and save to retry. |
| Chromium won't start | Run `uv run --locked --no-dev playwright install chromium`. On Linux check Chromium runtime dependencies and sandbox support. |
| A page fails to load | Use the final public HTTPS URL. Login pages, popups, cross-site navigation and some complex apps are unsupported. |
| Windows cannot find the app | Open it first and supply a unique part of the title shown in the window. Avoid elevated windows. |
| No unlocked keychain | Use session storage, or unlock Windows Credential Manager, macOS Keychain or Linux Secret Service before launching. |
| Lost the browser tab | Use the tray menu or the private link in the current VISION terminal. A new launch creates a different link. |
