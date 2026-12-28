# Security and privacy

VISION is an early release for one user on a trusted computer. Run it as an ordinary user. Do not expose its port over a tunnel, shared proxy or public network.

## Credentials

- The server listens on `127.0.0.1`. The private launch link contains a random bearer token in its fragment. The app removes the fragment and retains the token in the tab's session storage. Anyone with the link can run tasks using your accounts. Keep terminal logs and screenshots private. Restart to invalidate the link.
- By default, VISION stores API keys in process memory. Opt-in storage uses the native Windows, macOS or Linux Secret Service backend. The application doesn't intentionally write provider keys to its database, browser storage or a plaintext config file. Other programs running under your account may have access to the keychain.
- **API keys → Forget all keys** removes the credentials from VISION and its accessible saved keychain record. Stop active tasks first. Revoke compromised keys directly with their providers.
- Account labels are user declarations. Mark every billed account as metered. Request counts do not limit token prices or guarantee a particular bill.

## What leaves your device

Any eligible provider can receive your prompt and task context, including previously approved input, page or window text, and NOCA desktop screenshots. Configure only providers you trust with that task. Each provider's terms and retention policies apply. Optional dictation uses your browser's speech service, which may send audio to a third party.

The browser uses a disposable Chromium profile. Loading a page runs its scripts and may contact third parties. URL checks and browser sandboxing do not isolate your network. Use only trusted public pages. Watch never sends model-selected inputs, but page loads themselves can have side effects.

Windows Pilot controls the real desktop. Foreground checks cannot eliminate races. Keep unrelated sensitive windows closed and leave the pointer and keyboard idle during input. NOCA Lite should target a disposable machine without personal data. NOCA may keep screenshots and task records in the sandbox. Approved text can also appear in local CLI process arguments.

Treat all model output and target content as untrusted. Never enter passwords, one-time codes, personal data or payment details into a task. Review the target before approving anything. Stop prevents future steps. A request or input already dispatched may still complete.

## History

The default database is `~/.vision/tasks.sqlite3`. Set `VISION_HOME` to choose a private data directory. History contains prompts, target labels, results and event summaries in plaintext. Approval tickets and remote screenshot buffers stay in memory. A model response can quote sensitive information from the page. Use **Clear task history** in the sidebar to remove stored tasks. Backups and NOCA records have separate retention.

## Reporting

Use [private vulnerability reporting](https://github.com/SHIPITTOWORLD/VISION/security/advisories/new) if available, or contact the maintainer privately through the [project profile](https://github.com/SHIPITTOWORLD). Avoid posting sensitive reports, credentials, launch URLs or private desktop images in public issues.
