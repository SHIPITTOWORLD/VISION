<p align="center">
  <img src="docs/assets/vision.png" width="100%" alt="VISION">
</p>

# VISION

**“Hey Vision, apply to this job in August Chrome.”**

[**Download for Windows x64**](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.6.1/VISION-Setup-x64.exe) &nbsp; · &nbsp; [**Download for Android**](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.6.0/VISION-0.6.0-x64-arm64.apk) &nbsp; · &nbsp; [Windows release notes and checksum](https://github.com/SHIPITTOWORLD/VISION/releases/tag/v0.6.1)

VISION is an open-source assistant for Windows with an Android companion. Ask it to read your Gmail, work through an application in a Chrome profile or finish a note inside a Linux desktop. Say “Hey Vision, what are you doing?” to check progress without switching windows.

[Install](#get-started) · [Connect providers](#choose-providers) · [Pair a phone](docs/android.md) · [Try the virtual desktop](docs/virtual-desktop.md) · [Contribute](CONTRIBUTING.md)

![Windows workspace with Hey Vision listening, Chrome profile August selected and Local only available](docs/assets/workspace.png)

## Get started

### Windows

1. Run [VISION-Setup-x64.exe](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.6.1/VISION-Setup-x64.exe). It installs for your Windows user, adds Start menu and desktop shortcuts, and opens the local workspace. Python is included. This release is unsigned on Windows, so SmartScreen may warn you. [Verify the SHA-256 checksum](docs/builds.md#verify-a-download) first.
2. Choose **Use local commands** to try speech, launch apps and open your mail. For conversations and model-driven tasks, add a provider key or the name of an installed Ollama model. Add backups under **API keys**. Mark billed accounts **Metered**.
3. Turn on **Hey Vision** once. Allow desktop microphone access in Windows. Wait for **Listening for “Hey Vision”**, then say “Hey Vision, open Calculator.” Leave VISION running in the tray.
4. In **Auto**, choose a default Chrome profile and mail service. For Gmail, sign in to the intended account in that profile. If you use several Google accounts, the reader opens the first one in that profile.

To upgrade from 0.6.0, quit VISION from the system tray and run the new installer in the same location.

### Talk while VISION works

Say **“Hey Vision”** on its own. VISION answers “I'm here. What can I do?” You can also say the wake phrase and command together. A small status strip shows when it’s listening, speaking, working or waiting for you. It leaves your current app in focus.

By default you have 45 seconds to follow up. Turn on **Audio → Keep listening after “Hey Vision”** for a longer conversation. Anyone nearby can give commands until you say **“Go to sleep.”** During speech, say **“Hey Vision, pause”** before asking a new question.

To check your microphone, choose **Audio → Test Hey Vision**. Say **“Hey Vision”**, wait for the reply, then say **“Open Calculator.”** The check recognizes both turns without launching an app. Try **“Hello Vision”** or **“Okay Vision”** if your microphone misses the first phrase. [Troubleshoot voice recognition](docs/voice.md)

English wake detection and transcription run locally. VISION keeps the last ten spoken question-and-answer pairs for context. Your configured models may receive spoken commands.

| Say | What happens |
| --- | --- |
| “Hey Vision, what are you doing?” | Hear the status of active tasks. |
| “Hey Vision, read all my unread emails in August Chrome.” | Open the unread search and read Gmail conversations across result pages. |
| “Hey Vision, start the virtual desktop.” | Start an offline NOCA session. Follow up with “In the virtual desktop, type a shopping list in the editor.” |
| “Hey Vision, pause.” | Pause playback. Ask a question, then say “Resume.” |
| “Hey Vision, next email.” | Skip the rest of the current message during playback. |
| “Hey Vision, stop reading.” | Stop the Gmail reader and speech. |
| “Hey Vision, stop.” | Stop active tasks and speech. An input already sent may finish. |
| “Hey Vision, go to sleep.” | End the conversation. The microphone still listens for the wake phrase. |
| “Hey Vision, stop listening.” | Turn off hands-free listening. Turn it back on from the workspace or tray. |

**Reading Gmail.** Say the profile’s display name to override your default for one request. Keep the new Chrome window in front while VISION opens threads. Gmail may mark messages as read. The reader uses Windows accessibility and reads the text Gmail exposes. It can miss collapsed replies, clipped content and unsupported layouts. It does not open attachments or links. Use “Read my email previews” for visible rows only. Outlook supports previews. The latest Gmail reading stays in memory, outside model requests and saved history.

**Working offline.** App and folder shortcuts, media controls, the clock and wake recognition work without an internet connection. To talk to a model offline, install [Ollama](https://ollama.com/), download a model in advance and enter its exact name under **API keys → Use an installed Ollama model**. Turn on **Local only**. VISION blocks cloud inference, web tasks, online mail and external VMs in that mode. It does not change network access for other Windows apps.

### Control your PC

| Shortcut | What happens |
| --- | --- |
| **Ctrl + Alt + Space** | Open the command box over the current app. Try “Open Downloads” or “Open Calculator.” |
| **Ctrl + Alt + V** | Listen for one command using Windows speech recognition. This needs a microphone and an installed speech language. |
| **Ctrl + Alt + J** | Start a job application from the posting in the foreground Chrome tab. |
| **Ctrl + Alt + X** | Stop active tasks and speech. An input already sent may finish. |

Choose **Windows** and leave the target set to **Desktop** to work across open apps. For one app, enter a unique part of its title. To let an image model see and click inside a specific window, use a target such as `Screen: Calculator`. Review each visual click. Keep private information out of the selected window.

### Apply for a job in Chrome

Open a Greenhouse, Lever or Ashby posting in Chrome. Say **“Hey Vision, apply to this job in August Chrome”** or press **Ctrl + Alt + J**. Replace August with your profile’s name.

1. **Check the posting and profile.** If VISION cannot see the URL, paste the full link into the Windows dialog. A Greenhouse embed needs both the company (`for`) and job ID (`token`).
2. **Choose what to share.** Enter your details and optionally select a PDF or DOCX from Downloads with “resume”, “résumé” or “CV” in its name. The site can receive data as soon as VISION fills a field or chooses a file. You can keep contact details in memory until you quit VISION.
3. **Start application** opens a new window in that profile. VISION fills recognized empty fields and advances through supported steps. Answer any remaining questions in Chrome, then say **“Hey Vision, continue.”** Routine steps run together without switching back to the workspace.
4. **Check the answers and résumé in Chrome.** Choose **Submit once** in the Windows review or **Leave open** to finish yourself. VISION looks for a new confirmation on the site. If it cannot confirm submission, check the page and your email before retrying.

This Windows workflow runs without a model key. It needs internet access and a signed-in profile if the site requires one. VISION leaves sign-in, CAPTCHAs, unusual controls and personal judgments to you. For a model-assisted workflow, paste the link in **Auto** and expand **Prepare a job application**. That workflow can share page content with your configured model.

<details>
<summary>See the application, handoff and review windows</summary>

The Windows test used a sample profile, a local form and fictional contact details.

![Choose the Chrome profile, résumé and contact details](docs/assets/application.png)

![Complete missing information together in Chrome and resume by voice](docs/assets/handoff.png)

![Review the destination and completed fields before the single submission](docs/assets/final-review.png)

</details>

### Choose when VISION asks

| Setting | Behavior |
| --- | --- |
| **Approve task** | Routine navigation and supported text entry run together. VISION pauses for sensitive or unclear steps. |
| **No prompts · stop at review** | Routine actions run without prompts. If an action needs review, VISION stops and leaves the signed-in Chrome window open. You can also say “without asking” in a command. |
| **Review each step** | Review each proposed model input. Direct commands and explicitly selected contact details and attachments still run when requested. |

### Android

Install the [signed APK](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.6.0/VISION-0.6.0-x64-arm64.apk) on an ARM64 or x86-64 device with Android 7 or newer. Choose **AI key** during setup or set up an on-device model. Enable **Settings → Voice and language → Hands-free**, return to the main screen and say “Hey Vision.” Try voice chat, teach a routine, or enable Accessibility for phone control with Pilot. Your phone can also send work to your PC over a private Tailscale connection. [Android setup and permissions →](docs/android.md)

### Virtual desktop

Choose **NOCA VM → Start live desktop**. Click inside the guest and use **Type** or **Press** to work without a provider key. Give VISION a task with an image-capable model, then choose **Live VM** to return to the same desktop and continue. To get a fresh guest that closes when the task ends, run a VM task without starting a live session.

The Windows installer includes QEMU, Linux, a text editor, a calculator, a file manager and a terminal. The guest runs offline with 2 GB of RAM. The PC sends screenshots to eligible models during AI tasks. Closing the live desktop or quitting VISION discards guest files.

![Manual input and a scripted task sharing the same live editor inside NOCA](docs/assets/guest.png)

[Watch the 20-second walkthrough](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.6.0/VISION-live-VM.mp4) · Real VM, scripted model replies, startup wait removed.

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
| Browser | “Find the installation instructions on this page.” | A disposable Chromium session for public sites. A named profile lets VISION work in a signed-in Chrome window |
| Windows | “Read the result in Calculator.” | Select one open window by title or use Desktop to switch windows and launch common apps |
| NOCA VM | “Write a short packing list in the editor.” | A live session or a fresh offline desktop |
| External VM | “Check which settings panel is open on the test machine.” | Screenshots and approved inputs on a [linked sandbox](docs/virtual-desktop.md) |
| Watch | “Check the downloads page hourly and flag a version change.” | Repeated page reads every 15 minutes, hour or day, with the latest report in task history |

Keep the process running and the computer awake for queued work and watches. Reopen the workspace from the Windows tray or your terminal launch link. Restarting VISION stops unfinished work for review. Each interactive task allows up to 72 actions. Approval requests expire after five minutes. A Chrome handoff allows up to 15 minutes in the workspace.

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
