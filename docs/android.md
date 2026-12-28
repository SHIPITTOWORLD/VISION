# VISION for Android

[Download the signed ARM64 APK](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.2.0/VISION-0.2.0-arm64.apk) on a 64-bit ARM phone running Android 7.0 or newer. Check the [release checksums](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.2.0/SHA256SUMS.txt) before opening it. Android may require permission for your browser or file manager to install an APK. You can revoke that permission after installation. Use an up-to-date Android System WebView.

## Use the phone on its own

Open **AI and keys**, choose a provider and paste your own API key. Enable a paid service only if you accept its charges. Android uses the selected paid service first, then available backup providers. Desktop paid request limits apply only on desktop. Check provider billing and quota directly with the provider.

Choose **Settings → AI and keys → Another AI** to configure a manual service. Enter its HTTPS base URL, dedicated API key and model name. Save, then enable that provider in **AI and keys**. The endpoint must support streaming OpenAI-compatible Chat Completions. Changing the base URL clears the field for the previous key.

Try text chat first. Allow microphone access for speech, camera access for QR scanning or vision, and notification access only for features you use. The optional local Gemma download requires extra storage and a compatible device.

## Use Pilot

Pilot uses Android Accessibility to inspect visible controls and perform taps, scrolling and typing. Enable it from the app's setup screen and Android Accessibility settings. On managed or sideloaded devices Android may restrict this permission. Respect your device policy. Chat works without Pilot.

Start with a low-risk task like opening Settings. Keep the device in sight. Android Pilot has its own safeguards and can perform several steps between confirmations. Stop it before handling passwords, personal messages, payments or security settings. Disable the service in Accessibility settings when you no longer need it.

## Send work to the PC

Both devices need [Tailscale](https://tailscale.com/download) on the same private network, with MagicDNS, HTTPS and Serve available. Pairing is optional. VISION leaves existing Serve and Funnel configurations alone.

1. Start the desktop app and connect an unmetered route. On the PC, click **Android → Start pairing**.
2. On Android, open **Settings → Your PC** and scan the private code. Alternatively, enter the displayed HTTPS address and pairing key. Only pair a trusted device.
3. Send a text question, or type one of these commands.

| Message | What the PC does |
| --- | --- |
| `/windows Open Calculator and enter 9 + 7` | Starts a supervised desktop task |
| `/browser https://example.com/ What is this page for?` | Opens a fresh browser session |
| `/noca vision-lite Read the active window title` | Uses the named NOCA Lite sandbox |

Review tasks marked with the phone icon on the PC. Only the desktop console can approve a proposed input. The bridge accepts text and uses routes marked unmetered. It has no API for exporting desktop credentials. The phone may sync queued chat to the PC. The bridge keeps the latest 100 synced entries in memory during pairing. Desktop tasks also appear in the PC's local history.

Click **Android → Disconnect** to revoke the code, or quit VISION on the PC. Existing jobs stay in the desktop queue until finished or stopped. A new session needs a new pairing code. Standalone mode uses the phone's own keys.
