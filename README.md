<p align="center">
  <img src="docs/assets/vision.png" width="100%" alt="VISION">
</p>

# VISION

**A computer assistant that can switch AI providers in the middle of a task.**

Ask VISION to find a release note, check a page every hour, or work in a window you choose. If Gemini reaches its rate limit halfway through, NVIDIA can pick up the next request. You keep the same task, its history, and the final say over every click.

[Get started](#get-started) · [Choose providers](#choose-providers) · [See a handoff](#what-happens-at-a-rate-limit) · [Architecture](docs/architecture.md) · [Contribute](CONTRIBUTING.md)

![VISION workspace with Ask, Browser, Windows, NOCA Lite and Watch modes](docs/assets/workspace.png)

## Get started

With [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Git](https://git-scm.com/downloads) installed, launch directly from GitHub.

```sh
uvx --from git+https://github.com/SHIPITTOWORLD/VISION.git vision
```

For a local checkout with locked dependencies, use these commands instead.

```sh
git clone https://github.com/SHIPITTOWORLD/VISION.git
cd VISION
uv run --locked --no-dev vision
```

On Windows, you can also double-click **Start Vision.cmd** in the project folder. The first launch installs the Python dependencies and opens the console on your computer.

1. Paste **one API key** into the setup window. Add any backups at the same time.
2. Mark any billed Gemini or NVIDIA account **Metered**. VISION treats Grok and OpenAI as metered automatically.
3. Select **Save providers**. Try **Ask** with a short prompt to check your first provider.

For **Browser** and **Watch**, use a compatible Chromium browser or install the Playwright build from the repository directory.

```sh
uv run --locked --no-dev playwright install chromium
```

Try **Explore a page** to read a public site in a fresh browser. You can also dictate a task in browsers that support speech recognition.

<details>
<summary>See the first-run window</summary>

![One setup window for four API keys, a local model and system keychain storage](docs/assets/setup.png)

</details>

## Choose providers

VISION is free, open-source software. There is no VISION subscription. Each provider sets its own prices, quotas, eligible regions and model access.

| Provider | How to connect | What to check |
| --- | --- | --- |
| [Google Gemini](https://aistudio.google.com/apikey) | Sign in to Google AI Studio and copy a Gemini API key. | Eligible new accounts may receive a default key after accepting Google's terms. Existing users may need to select a project. [Free tier and pricing](https://ai.google.dev/gemini-api/docs/pricing) |
| [NVIDIA](https://build.nvidia.com/) | Choose a hosted model and get an API key. | Check your account's credits, limits and model terms. |
| [Grok by xAI](https://console.x.ai/) | Create an API key in the console. | [API credits](https://docs.x.ai/docs/tutorial) are required for standard accounts. |
| [OpenAI](https://platform.openai.com/api-keys) | Create a project key with API access. | API billing is separate from a ChatGPT subscription. |
| [Ollama](https://ollama.com/) | Enter the name of an installed model under **Local fallback**. | Optional after setup. Inference uses your hardware. |

Use the sliders beside a key to change the model ID. Choose an image-capable model for NOCA Lite. VISION checks credentials on first use. Signing in to Google alone cannot grant VISION an API key.

## What happens at a rate limit

A provider switch retries the **model request**. VISION keeps a record of actions already taken and asks for a fresh decision after each one.

1. VISION tries the configured unmetered accounts in order, Gemini then NVIDIA.
2. A rate limit or temporary outage puts that provider on cooldown. VISION respects the provider's retry time and checks the next eligible account.
3. An optional local Ollama model gets a turn before any metered account.
4. A paid request requires a limit for that task. Failed attempts count toward the limit. Set spending limits with your provider as well.
5. If every eligible provider is cooling down, the task waits. If all keys are rejected or the paid allowance is exhausted with no alternatives, the task stops and explains why.

![Approval screen showing Gemini on cooldown, NVIDIA answering, and a proposed click awaiting review](docs/assets/approval.png)

*From the automated browser test. Simulated API replies trigger a Gemini rate limit and an NVIDIA handoff. The click waits for approval.*

**Unmetered only** uses your account labels. VISION cannot see your billing plan or guarantee unlimited free tokens. Check your provider dashboard before leaving a task running.

## Five ways to work

| Mode | Example | Access |
| --- | --- | --- |
| Ask | “Turn these notes into a launch checklist.” | Your prompt |
| Browser | “Find the installation instructions on this page.” | A disposable Chromium session on a public HTTPS site |
| Windows | “Read the result in Calculator.” | One open window identified by title, using Windows UI Automation |
| NOCA Lite | “Check which settings panel is open on the test machine.” | Screenshots and approved inputs on a [linked sandbox](docs/architecture.md#connect-a-noca-desktop) |
| Watch | “Check the downloads page hourly and flag a version change.” | Repeated page reads every 15 minutes, hour or day, with the latest report in task history |

Keep the process running and the computer awake for queued work and watches. You can close the tab and reopen the private link printed in your terminal. Restarting VISION stops unfinished work for review. Each interactive task allows up to 12 actions. Each approval expires after five minutes.

## Before you give it control

- Start with a public page or a disposable desktop. Read the proposed action before you choose **Approve once**. A page can contain misleading instructions.
- Keep passwords, payment information and other secrets out of tasks. Eligible models may receive prompts, page text, window text or remote screenshots during fallback.
- Keys stay in memory by default. You can opt into the system keychain. Task history is stored locally in SQLite. See [privacy and security](SECURITY.md) for storage paths and cleanup.

## Built together

VISION brings [OpenUltron](https://github.com/SHIPITTOWORLD/OpenUltron)'s Pilot commands and Windows controls together with [NOCA](https://github.com/SHIPITTOWORLD/NOCA)'s action schemas and Lite desktop interface. The shared queue, provider routing, watches and approval console are developed here. [See which components are included](docs/architecture.md).

The code is available under [Apache 2.0](LICENSE). See [NOTICE](NOTICE) for credits and upstream licenses.

![Unofficial illustration of Marvel’s Vision](docs/assets/vision-tribute.svg)

> I made VISION for people who have a computer, an idea, and a limited budget. If it helps you build something, share what you learn with the next person.
>
> — SHIPITTOWORLD

<sub>Independent project. The illustration is unofficial fan art of Marvel’s Vision. Character rights belong to their respective owners and are outside the code license. No Marvel affiliation or endorsement.</sub>
