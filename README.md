<p align="center">
  <img src="docs/assets/vision.png" width="100%" alt="VISION">
</p>

# VISION

**Give VISION a task. Choose your PC or a fresh virtual desktop. Approve each click.**

[**Download for Windows x64**](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.3.0/VISION-Setup-x64.exe) &nbsp; · &nbsp; [**Download for Android**](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.3.0/VISION-0.3.0-x64-arm64.apk) &nbsp; · &nbsp; [Release notes and checksums](https://github.com/SHIPITTOWORLD/VISION/releases/tag/v0.3.0)

VISION is an open-source assistant for Windows, Android and isolated Linux desktops. Bring one API key to start. Add a backup and VISION can switch providers in the middle of a task. If Gemini hits a rate limit while reading a release page, NVIDIA can finish the search with the work so far.

[Install](#get-started) · [Connect providers](#choose-providers) · [Pair a phone](docs/android.md) · [Try the virtual desktop](docs/virtual-desktop.md) · [Contribute](CONTRIBUTING.md)

![VISION workspace with Ask, Browser, Windows, NOCA VM, External VM and Watch modes](docs/assets/workspace.png)

## Get started

### Windows

1. Run [VISION-Setup-x64.exe](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.3.0/VISION-Setup-x64.exe). It installs for your Windows user, adds Start menu and desktop shortcuts, and opens the local workspace. Python is included. This release is unsigned on Windows, so SmartScreen may warn you. [Verify the SHA-256 checksum](docs/builds.md#verify-a-download) first.
2. Paste one key. Choose an image-capable model for virtual desktop tasks. Add backups now or later under **API keys**. Mark any billed Gemini or NVIDIA account **Metered**. DeepSeek, Grok and OpenAI always require a paid request allowance.
3. Select **Save providers**. If you only connected metered providers, choose a request limit for this task.
4. Choose **NOCA VM**, type “In the open editor, write a three-item packing list,” and click **Run task**. The installer includes the whole virtual desktop. Allow a few minutes for startup, then review each proposed input and choose **Approve once**.

To work on your own PC, choose **Windows**. Enter a window title to limit access, or select **Desktop** to switch apps. Try “Open Calculator and enter 9 + 7.”

Open the tray menu to return to the workspace or quit. Browser tasks can use Microsoft Edge. Ollama, phone pairing and external sandboxes are optional.

### Android

Install the [signed APK](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.3.0/VISION-0.3.0-x64-arm64.apk) on an ARM64 or x86-64 device with Android 7 or newer. Choose **AI key** during setup. Try voice chat, teach a routine, or enable Accessibility for phone control with Pilot. Your phone can also send work to your PC over a private Tailscale connection. [Android setup and permissions →](docs/android.md)

### Virtual desktop

The Windows installer includes a Linux desktop with a text editor, calculator and file manager. Each NOCA VM task starts with a clean slate. The guest runs offline with 2 GB of RAM. VISION sends screenshots to your eligible models from the PC. When a task ends, the desktop and its files disappear. You can review the final screenshot in the console.

![Text entered in Mousepad by NOCA after two approvals](docs/assets/guest.png)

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
| [Ollama](https://ollama.com/) | Enter the name of an installed model under **Local fallback**. | Optional after setup. Inference uses your hardware. |

On desktop, use the sliders beside a key to change the model ID. Choose an image-capable model for NOCA VM or External VM. VISION checks credentials on first use. Signing in to Google alone cannot grant VISION an API key.

## What happens at a rate limit

A provider switch retries the **model request**. VISION keeps a record of actions already taken and asks for a fresh decision after each one.

1. Desktop tries unmetered accounts in setup order, including a custom endpoint if you marked it unmetered.
2. A rate limit or temporary outage puts that provider on cooldown. VISION respects the provider's retry time and checks the next eligible account.
3. An optional local Ollama model gets a turn before any metered account.
4. A paid request requires a limit for that task. Failed attempts count toward the limit. Set spending limits with your provider as well.
5. If every eligible provider is cooling down, the task waits. If all keys are rejected or the paid allowance is exhausted with no alternatives, the task stops and explains why.

![Approval screen showing Gemini on cooldown, NVIDIA answering, and a proposed click awaiting review](docs/assets/approval.png)

*From the automated browser test. Simulated API replies trigger a Gemini rate limit and an NVIDIA handoff. The click waits for approval.*

**Unmetered only** uses your account labels. VISION cannot see your billing plan or guarantee unlimited free tokens. Check your provider dashboard before leaving a task running.

## Six ways to work

| Mode | Example | Access |
| --- | --- | --- |
| Ask | “Turn these notes into a launch checklist.” | Your prompt |
| Browser | “Find the installation instructions on this page.” | A disposable Chromium session on a public HTTPS site |
| Windows | “Read the result in Calculator.” | Select one open window by title or use Desktop to switch windows and launch common apps |
| NOCA VM | “Write a short packing list in the editor.” | A fresh offline desktop with approved inputs |
| External VM | “Check which settings panel is open on the test machine.” | Screenshots and approved inputs on a [linked sandbox](docs/virtual-desktop.md) |
| Watch | “Check the downloads page hourly and flag a version change.” | Repeated page reads every 15 minutes, hour or day, with the latest report in task history |

Keep the process running and the computer awake for queued work and watches. Reopen the workspace from the Windows tray or your terminal launch link. Restarting VISION stops unfinished work for review. Each interactive task allows up to 12 actions. Each approval expires after five minutes.

## Before you give it control

- Start with a public page or a disposable desktop. Read the proposed action before you choose **Approve once**. A page can contain misleading instructions.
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
