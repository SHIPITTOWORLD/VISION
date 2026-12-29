# VISION for Android

[Download the signed APK](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.6.0/VISION-0.6.0-x64-arm64.apk) on an ARM64 or x86-64 device running Android 7.0 or newer. Check the [release checksums](https://github.com/SHIPITTOWORLD/VISION/releases/download/v0.6.0/SHA256SUMS.txt) before opening it. Android may require permission for your browser or file manager to install an APK. You can revoke that permission after installation. Use an up-to-date Android System WebView.

<p align="center">
  <img src="assets/android-setup.png" alt="VISION setup with PC, API key and on-device options" width="31%">
  &nbsp;&nbsp;&nbsp;
  <img src="assets/android-hands-free.png" alt="Hands-free controls under Voice and language" width="31%">
  &nbsp;&nbsp;&nbsp;
  <img src="assets/android-battery.png" alt="VISION answering a battery question on Android" width="31%">
</p>

## Use the phone on its own

Open **AI key** during setup, choose a provider and paste your own API key. Enable a paid service only if you accept its charges. Android uses the selected paid service first, then available backup providers. Desktop paid request limits apply only on desktop. Check provider billing and quota directly with the provider.

Choose **Settings → AI and keys → Another AI** to configure a manual service. Enter its HTTPS base URL, dedicated API key and model name. Save, then enable that provider in **AI and keys**. The endpoint must support streaming OpenAI-compatible Chat Completions. Changing the base URL clears the field for the previous key.

Try text chat first. Allow microphone access for speech, camera access for QR scanning or vision, and notification access only for features you use. The optional local Gemma download requires extra storage and a compatible device.

## Speak hands-free

Open **Settings → Voice and language**. Turn on **Hands-free**, return to the main screen and grant microphone access. This also enables **Say “Hey Vision” to start**. Say “Hey Vision” on its own and wait for the spoken answer, or say “Hey Vision, what is my battery level?” Ask a follow-up within 30 seconds of a reply. “Go to sleep” ends the follow-up period. Tap the orb while listening to mute, or switch off **Hands-free** to prevent listening on the next launch.

Keep VISION in the foreground. Recognition depends on your Android speech service and installed language packs. The service may send audio online. Enabling an on-device chat model does not change your speech service. The Windows Gmail reader runs on the PC and uses its Chrome profiles.

## Use Pilot

Pilot uses Android Accessibility to inspect visible controls and perform taps, scrolling and typing. Enable it from the app's setup screen and Android Accessibility settings. On managed or sideloaded devices Android may restrict this permission. Respect your device policy. Chat works without Pilot.

Start with a low-risk task like opening Settings. Keep the device in sight. Android Pilot has its own safeguards and can perform several steps between confirmations. Stop it before handling passwords, personal messages, payments or security settings. Disable the service in Accessibility settings when you no longer need it.

## Send work to the PC

Both devices need [Tailscale](https://tailscale.com/download) on the same private network, with MagicDNS, HTTPS and Serve available. Pairing is optional. VISION leaves existing Serve and Funnel configurations alone.

1. Start the desktop app and connect an unmetered route. On the PC, click **Android → Start pairing**.
2. On Android, open **Settings → Your PC** and scan the private code. Alternatively, enter the displayed HTTPS address and pairing key. Only pair a trusted device.
3. Under **Your PC → Virtual desktop**, enter a task and choose **Send to virtual desktop**. The PC needs the full Windows installation and an unmetered image-capable route. Review the first input on your PC and choose **Approve task** for the remaining guest actions. Check the result on the PC. The temporary desktop runs on the computer and is discarded after the task.

You can also send a text question or type a command in chat.

| Message | What the PC does |
| --- | --- |
| `/windows Open Calculator and enter 9 + 7` | Starts a supervised desktop task |
| `/browser https://example.com/ What is this page for?` | Opens a fresh browser session |
| `/vm Write a packing list in the editor` | Starts a fresh offline desktop on the PC |
| `/noca vision-lite Read the active window title` | Uses the named NOCA Lite sandbox |

Review tasks marked with the phone icon on the PC. Only the PC can approve a proposed input. Phone tasks start in step review and cannot call the signed-in Chrome shortcuts. The bridge accepts text and uses routes marked unmetered. It has no API for exporting desktop credentials. The phone may sync queued chat to the PC. The bridge keeps the latest 100 synced entries in memory during pairing. Desktop tasks also appear in the PC's local history.

Click **Android → Disconnect** to revoke the code, or quit VISION on the PC. Existing jobs stay in the desktop queue until finished or stopped. A new session needs a new pairing code. Standalone mode uses the phone's own keys.
