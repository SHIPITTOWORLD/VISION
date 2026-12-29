# Security and privacy

VISION is an early release for one user on a trusted computer. Run it as an ordinary user. Do not expose its port over a tunnel, shared proxy or public network.

## Credentials

- The server listens on `127.0.0.1`. The private launch link contains a random bearer token in its fragment. The app removes the fragment and retains the token in the tab's session storage. Anyone with the link can run tasks using your accounts. Keep terminal logs and screenshots private. Restart to invalidate the link.
- By default, VISION stores API keys in process memory. Opt-in storage uses the native Windows, macOS or Linux Secret Service backend. The application doesn't intentionally write provider keys to its database, browser storage or a plaintext config file. Other programs running under your account may have access to the keychain.
- **API keys → Forget all keys** removes the credentials from VISION and its accessible saved keychain record. Stop active tasks first. Revoke compromised keys directly with their providers.
- Account labels are user declarations. Mark every billed account as metered. Request counts do not limit token prices or guarantee a particular bill.

## What leaves your device

Any eligible provider can receive your prompt and task context, including previously approved input, page or window text, and screenshots of the NOCA desktop or a Windows app selected with **Screen**. Configure only providers you trust with that task. Each provider's terms and retention policies apply. When you enable **Hey Vision**, Vosk processes audio locally while VISION runs. After a wake phrase or reply, anyone within microphone range can issue commands for 45 seconds. With **Keep listening** enabled this continues until “Go to sleep” or microphone shutdown. The Audio panel shows the last recognized utterance in memory. Spoken tasks may enter history and go to your configured providers. Use the tray menu to turn off listening. Android hands-free uses the phone’s speech service, which may transmit audio. The Windows global voice shortcut uses the installed Windows speech engine for one utterance. Browser dictation can use a third-party speech service. Spoken replies may be audible to others.

Public browser tasks use a disposable Chromium profile. Multi-step tasks in a named Chrome profile and supported job applications can use your signed-in session. Text, control labels and actions from that page can reach your configured models. Loading a page runs its scripts and may contact third parties. URL checks and browser sandboxing do not isolate your network. Use only trusted public pages. Watch never sends model-selected inputs, but page loads themselves can have side effects.

Direct desktop commands can open your signed-in Chrome profile. VISION reads Chrome profile names from Local State. Windows accessibility can open and read unread Gmail conversations, read visible inbox previews and enter contact details in a matching Greenhouse, Lever or Ashby form. The assistant does not read stored passwords or extension data. Selected files and form values may reach the site before you submit. Use only trusted job links. These mail shortcuts keep message text in memory and out of model requests. Gmail may mark opened mail as read and load remote images. A separate Windows Pilot task can still expose text in an open window. Close private windows before using Pilot. Chrome history and the site’s own records are separate.

The Windows **Job application** dialog runs a fixed local workflow. It reads the foreground Chrome posting URL, asks you to check the profile and opens a new window. Contact details can be retained in process memory until exit if you opt in. The selected file can upload immediately. Review the destination and all answers before choosing **Submit once**. A site can return misleading confirmation text. Verify the receipt directly with the employer if in doubt. The separate model-assisted workflow in **Auto** has the provider exposure described above.

The desktop workspace defaults to **Approve task**. Starting a task allows the local policy to dispatch routine inputs without further interaction. Risk checks rely on control names and context, which can be misleading. Choose **Review each step** before giving a model control on an unfamiliar site. This option does not delay direct commands or explicitly selected attachments. Windows Pilot controls the real desktop. Foreground checks cannot eliminate races. Keep unrelated sensitive windows closed and leave the pointer and keyboard idle during input.

**NOCA VM** runs a disposable offline Linux guest under QEMU. Do not run untrusted code in the guest or treat the VM as safe for hostile content. It has no network device, shared disk or host folder. The controller runs under a regular guest account. The host receives screenshots over a serial connection and may send them to eligible models. Provider keys stay on the host. Single-task guests are discarded at task end. Starting a live desktop keeps the guest and its files in memory between tasks until you close it or quit VISION. The phone cannot control this session. The console holds up to four recent final images in memory until eviction, history clearing or process exit.

**External VM** uses NOCA Lite and should target a disposable machine without personal data. NOCA may keep screenshots and task records in the sandbox. Approved text can also appear in local CLI process arguments.

Treat all model output and target content as untrusted. Keep passwords, one-time codes, personal data and payment details out of model prompts. Review the target before approving anything. Stop prevents future steps. A request or input already dispatched may still complete.

## History

The default database is `~/.vision/tasks.sqlite3`. Set `VISION_HOME` to choose a private data directory. History contains prompts, target labels, results and event summaries in plaintext. Approval tickets and remote screenshot buffers stay in memory. A model response can quote sensitive information from the page. Use **Clear task history** in the sidebar to remove stored tasks. Backups and NOCA records have separate retention.

## Reporting

Use [private vulnerability reporting](https://github.com/SHIPITTOWORLD/VISION/security/advisories/new) if available, or contact the maintainer privately through the [project profile](https://github.com/SHIPITTOWORLD). Avoid posting sensitive reports, credentials, launch URLs or private desktop images in public issues.

## Phone access and custom services

Android stores new provider secrets using Android Keystore. If a write fails, the new value stays in memory. A previously saved value can still be present after restart. Uninstalling or clearing app storage does not revoke API keys. Android Pilot can inspect other apps through the Accessibility service and send observations to configured providers. Keep the screen in view and disable the service when finished.

The optional pairing feature launches a separate loopback listener through private Tailscale Serve. It uses a random pairing key and accepts requests from the paired app. Anyone on your tailnet with the code can submit work using routes marked unmetered. No desktop credential export, desktop history read or approval endpoint is attached to that listener. Pairing can transfer queued phone chat. Disconnect to stop access. Stop pending jobs separately. Never use Funnel or expose the dashboard itself.

A custom HTTPS endpoint can read the requests it receives, including screenshots when enabled by the task. Use a dedicated key, check the domain and omit credentials and query strings from the URL. A provider switch can disclose the same task to more than one service.
