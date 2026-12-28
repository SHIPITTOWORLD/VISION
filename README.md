<p align="center">
  <img src="docs/assets/vision.png" width="100%" alt="VISION">
</p>

# VISION

**“Hey Vision, read all my unread emails in August Chrome.”**

[**Download for Windows x64**](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.5.0/VISION-Setup-x64.exe) &nbsp; · &nbsp; [**Download for Android**](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.5.0/VISION-0.5.0-x64-arm64.apk) &nbsp; · &nbsp; [Release notes and checksums](https://github.com/SHIPITTOWORLD/VISION/releases/tag/v0.5.0)

VISION is an open-source Windows assistant with an Android companion and a disposable Linux desktop. Speak from the app you’re using. Ask a follow-up while a task runs. Open your inbox in a named Chrome profile, check a download or send work to a clean virtual desktop.

[Install](#get-started) · [Connect providers](#choose-providers) · [Pair a phone](docs/android.md) · [Try the virtual desktop](docs/virtual-desktop.md) · [Contribute](CONTRIBUTING.md)

![Windows workspace with Hey Vision listening, Chrome profile August selected and Local only available](docs/assets/workspace.png)

## Get started

### Windows

1. Run [VISION-Setup-x64.exe](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.5.0/VISION-Setup-x64.exe). It installs for your Windows user, adds Start menu and desktop shortcuts, and opens the local workspace. Python is included. This release is unsigned on Windows, so SmartScreen may warn you. [Verify the SHA-256 checksum](docs/builds.md#verify-a-download) first.
2. Choose **Use local commands** to try speech, launch apps and open your mail. For conversations and model-driven tasks, add a provider key or the name of an installed Ollama model. Add backups under **API keys**. Mark billed accounts **Metered**.
3. Turn on **Hey Vision** once. Allow desktop microphone access in Windows. Wait for **Listening for “Hey Vision”**, then say “Hey Vision, open Calculator.” Leave VISION running in the tray.
4. In **Auto**, choose a default Chrome profile and mail service. For Gmail, sign in to the intended account in that profile. If you use several Google accounts, the reader opens the first one in that profile.

To upgrade from 0.4.0, quit VISION from the system tray and run the new installer in the same location.

### Talk while VISION works

The English wake phrase and speech recognition run locally on Windows. Say “Hey Vision” with a command, or wait for the chime and speak. Follow up within 45 seconds of a reply. VISION can answer questions while other tasks wait for a model. It uses the last ten spoken question-and-answer pairs for context. Spoken tasks can reach the models you configure.

| Say | What happens |
| --- | --- |
| “Hey Vision, what are you doing?” | Hear the status of active tasks. |
| “Hey Vision, read all my unread emails in August Chrome.” | Open the unread search and read Gmail conversations across result pages. |
| “Hey Vision, pause.” | Pause playback. Ask a question, then say “Resume.” |
| “Hey Vision, next email.” | Skip the rest of the current message during playback. |
| “Hey Vision, stop reading.” | Stop the Gmail reader and speech. |
| “Hey Vision, stop.” | Stop active tasks and speech. An input already sent may finish. |
| “Hey Vision, go to sleep.” | End the conversation. The microphone still listens for the wake phrase. |
| “Hey Vision, stop listening.” | Turn off hands-free listening. Turn it back on from the workspace or tray. |

**Reading Gmail.** Say the profile’s display name to override your default for one request. Keep the new Chrome window in front while VISION opens threads. Gmail may mark messages as read. The reader uses Windows accessibility and reads the text Gmail exposes. It can miss collapsed replies, clipped content and unsupported layouts. It does not open attachments or links. Use “Read my email previews” for visible rows only. Outlook supports previews. The latest Gmail reading stays in memory, outside model requests and saved history.

**Working offline.** App and folder shortcuts, media controls, the clock and wake recognition work without an internet connection. To talk to a model offline, install [Ollama](https://ollama.com/), download a model in advance and enter its exact name under **API keys → Use an installed Ollama model**. Turn on **Local only**. VISION blocks cloud inference, web tasks, online mail and external VMs in that mode. It does not change network access for other Windows apps.

### Control your PC### Control your PC

| Shortcut | What happens |
| --- | --- |
| **Ctrl + Alt + Space** | Open the command box over the current app. Try “Open Downloads” or “Open Calculator.” |
| **Ctrl + Alt + V** | Listen for one command using Windows speech recognition. This needs a microphone and an installed speech language. |
| **Ctrl + Alt + X** | Stop active tasks and speech. An input already sent may finish. |

**Job applications.** In **Auto**, type “Help me apply” and paste the full Greenhouse job link. For an embedded form, keep both `for` and `token` in the URL. Expand **Prepare a Greenhouse application**, fill in the contact details you want to share and optionally choose a PDF or DOCX named with “resume”, “résumé” or “CV” in Downloads. Run the task. VISION opens Chrome, fills recognized empty fields and tries to attach the selected file. The site may receive it immediately. If the upload control is unclear, VISION highlights the file for drag and drop. Check the answers, complete any custom questions and submit the application yourself.

**Task approval.** With **Approve task**, starting a task authorizes routine navigation, supported text entry and inputs inside the bundled offline VM. A sensitive or unclear action can still pause the task. Windows can show a review dialog over your current app. Screenshot reviews stay in the workspace. **Review each step** asks before each model-driven input. Direct commands such as opening Gmail run when you issue them.

### Android

Install the [signed APK](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.5.0/VISION-0.5.0-x64-arm64.apk) on an ARM64 or x86-64 device with Android 7 or newer. Choose **AI key** during setup or set up an on-device model. Enable **Settings → Voice and language → Hands-free**, return to the main screen and say “Hey Vision.” Try voice chat, teach a routine, or enable Accessibility for phone control with Pilot. Your phone can also send work to your PC over a private Tailscale connection. [Android setup and permissions →](docs/android.md)

### Virtual desktop

Choose **NOCA VM** and enter “In the open editor, write a three-item packing list.” Select **Run task**. Allow a few minutes for the desktop to start. With **Approve task**, VISION can click the editor and type the list without pausing between inputs.

The Windows installer includes a Linux desktop with a text editor, calculator and file manager. Each NOCA VM task starts with a clean slate. The guest runs offline with 2 GB of RAM. VISION sends screenshots to your eligible models from the PC. When a task ends, the desktop and its files disappear. You can review the final screenshot in the console.

![Text entered in Mousepad by NOCA after a click and text entry](docs/assets/guest.png)

*From the automated VM test. A scripted model requested a click and text entry. The screenshot came from the running desktop.*

For a persistent desktop, choose **External VM** and [link a NOCA Lite sandbox](docs/virtual-desktop.md).

<details>
<summary>Run the desktop console from source on Linux, macOS or Windows</summary>

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Git](https://git-scm.com/downloads), then run the following commands.

```sh
git clone https://github.com/SHIPITTOWORLD/VISION.git
cd VISION
uv run --locked --no-dev vision
```

For Browser and Watch, install Chromium if your system has no supported browser.

```sh
uv run --locked --no-dev playwright install chromium
```

</details>

<details>
<summary>See the first-run window</summary>

![One setup window for six provider entries, a local model and system keychain storage](docs/assets/setup.png)

</details>

## Choose providers

VISION is free, open-source software. There is no VISION subscription. Each provider sets its own prices, quotas, eligible regions and model access.

| Provider | How to connect | What to check |
| --- | --- | --- |
| [Google Gemini](https://aistudio.google.com/apikey) | Sign in to Google AI Studio and copy a Gemini API key. | Eligible new accounts may receive a default key after accepting Google's terms. Existing users may need to select a project. [Free tier and pricing](https://ai.google.dev/gemini-api/docs/pricing) |
| [NVIDIA](https://build.nvidia.com/) | Choose a hosted model and get an API key. | Check your account's credits, limits and model terms. |
| [Grok by xAI](https://console.x.ai/) | Create an API key in the console. | [API credits](https://docs.x.ai/docs/tutorial) are required for standard accounts. |
| [OpenAI](https://platform.openai.com/api-keys) | Create a project key with API access. | API billing is separate from a ChatGPT subscription. |
| [DeepSeek](https://platform.deepseek.com/api_keys) | Create a key and choose the model in provider settings. | Metered. The default model handles text and numbered controls. |
| Custom API | Enter your HTTPS base URL, model ID and a dedicated key. | Requires OpenAI-compatible Chat Completions. Defaults to metered. |
| [Ollama](https://ollama.com/) | Enter an installed model under **Use an installed Ollama model**. | Works on its own or as a backup. Inference uses your hardware. |

On desktop, use the sliders beside a key to change the model ID. Choose an image-capable model for NOCA VM or External VM. VISION checks credentials on first use. Signing in to Google alone cannot grant VISION an API key.

## What happens at a rate limit

A provider switch retries the **model request**. VISION keeps a record of actions already taken and asks for a fresh decision after each one.

1. Desktop tries unmetered accounts in setup order, including a custom endpoint if you marked it unmetered.
2. A rate limit or temporary outage puts that provider on cooldown. VISION respects the provider's retry time and checks the next eligible account.
3. An optional local Ollama model gets a turn before any metered account.
4. A paid request requires a limit for that task. Failed attempts count toward the limit. Set spending limits with your provider as well.
5. If every eligible provider is cooling down, the task waits. If all keys are rejected or the paid allowance is exhausted with no alternatives, the task stops and explains why.

![Approval screen showing Gemini on cooldown, NVIDIA answering, and a proposed click awaiting review](docs/assets/approval.png)

*From the automated browser test. Simulated API replies trigger a Gemini rate limit and an NVIDIA handoff. This example uses **Review each step**.*

**Unmetered only** uses your account labels. VISION cannot see your billing plan or guarantee unlimited free tokens. Check your provider dashboard before leaving a task running.

## Choose a mode

| Mode | Example | Access |
| --- | --- | --- |
| Auto | “Open my emails.” | Local shortcuts, then task routing for other requests |
| Ask | “Turn these notes into a launch checklist.” | Your prompt |
| Browser | “Find the installation instructions on this page.” | A disposable Chromium session for public sites. Choose a Chrome profile to open links directly in that profile |
| Windows | “Read the result in Calculator.” | Select one open window by title or use Desktop to switch windows and launch common apps |
| NOCA VM | “Write a short packing list in the editor.” | A fresh offline desktop included in the installer |
| External VM | “Check which settings panel is open on the test machine.” | Screenshots and approved inputs on a [linked sandbox](docs/virtual-desktop.md) |
| Watch | “Check the downloads page hourly and flag a version change.” | Repeated page reads every 15 minutes, hour or day, with the latest report in task history |

Keep the process running and the computer awake for queued work and watches. Reopen the workspace from the Windows tray or your terminal launch link. Restarting VISION stops unfinished work for review. Each interactive task allows up to 24 actions. Each approval expires after five minutes.

## Before you give it control

- Start with a public page or a disposable desktop. Use **Review each step** on unfamiliar sites. A page can contain misleading instructions and control labels.
- Keep passwords, payment information and other secrets out of tasks. Eligible models may receive prompts, page text, window text or remote screenshots during fallback.
- Desktop keys stay in memory by default. You can opt into the system keychain. Task history is stored locally in SQLite. See [privacy and security](SECURITY.md) for storage paths and cleanup.

## Built together

VISION combines [OpenUltron](https://github.com/SHIPITTOWORLD/OpenUltron)'s Android app, Pilot commands and Windows controls with [NOCA](https://github.com/SHIPITTOWORLD/NOCA)'s computer controller, action schemas and Lite desktop interface. The shared queue, provider routing, watches and approval console are developed here. [Architecture](docs/architecture.md) · [Build and verify](docs/builds.md)

VISION code is available under [Apache 2.0](LICENSE). Bundled third-party software retains its own licenses. See [NOTICE](NOTICE) and the [build guide](docs/builds.md).

![Unofficial illustration of Marvel’s Vision](docs/assets/vision-tribute.svg)

> I made VISION for people who have a computer, an idea, and a limited budget. If it helps you build something, share what you learn with the next person.
>
> — SHIPITTOWORLD

<sub>Independent project. The illustration is unofficial fan art of Marvel’s Vision. Character rights belong to their respective owners and are outside the code license. No Marvel affiliation or endorsement.</sub>
