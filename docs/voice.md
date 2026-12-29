# Check hands-free voice on Windows

Start with a local command so you can test the microphone and speaker without an API account.

1. Turn on **Hey Vision** in the workspace and wait for **Listening for “Hey Vision”**.
2. Open **Audio**, select your microphone and choose **Test Hey Vision**. Say **“Hey Vision”** by itself. If needed, try **“Hello Vision”** or **“Okay Vision.”**
3. Wait for VISION to finish speaking, then say **“Open Calculator.”** A passing check means both turns were recognized. Confirm you heard the reply. During this check VISION does not launch apps or send voice commands to a model.
4. After the check, try **“Hey Vision, open Calculator”** to run a real local command. Ask **“What are you doing?”** while another task runs.

The check lasts up to 40 seconds. The result includes the sample rate, audio blocks received and overflows. Zero blocks means the listener received no audio. Repeated overflows mean the device dropped samples. Try another input or close applications competing for the microphone.

![Voice and audio panel showing a selected microphone, input meter and follow-up options](assets/audio.png)

## If VISION stays silent

| What you see | What to check |
| --- | --- |
| No movement on the meter | In **Audio**, choose the microphone you use. In Windows, open **Settings → Privacy & security → Microphone** and allow desktop apps to access it. Check hardware mute and the Windows input level. |
| “Microphone unavailable” | Close any app holding the device in exclusive mode. VISION retries after five seconds. Choose **Windows default** if a saved headset has been removed. If a newly connected device is missing, quit VISION from the tray and reopen it. |
| The meter moves, but **Last heard** shows other words | Try the wake phrase alone, then pause for the answer. Speak in English, check your input distance and use headphones if the speakers are feeding back into the microphone. |
| The strip shows **Speaking** with no sound | Click **Test speaker**. Check the output device and volume mixer, and make sure Windows has an installed speech voice. |
| **Listening** appears, then disappears | The normal follow-up window lasts 45 seconds. **Keep listening after “Hey Vision”** extends this until you end the conversation. |
| Calculator opens, but a question fails | Check your provider credentials, quota and task settings. For a local model, start Ollama and use the installed model name. Voice tasks have no paid request allowance by default. |

In a four-voice test using Flite speech, three voices triggered “Hey Vision” and all four triggered “Hello Vision.” Results vary with your voice, accent, microphone and room. Use **Ctrl + Alt + V** for Windows dictation, **Ctrl + Alt + Space** for typing or **Ctrl + Alt + J** to start a job application from Chrome.

## Privacy and stopping

The meter and most recent transcription are available to the authenticated local workspace while the microphone runs. Raw microphone input stays on the PC. A recognized command can go to an eligible model and appear in task history. Anyone within microphone range can give commands during a conversation.

- **Go to sleep** ends the conversation and returns to wake detection.
- **Stop listening** turns off the hands-free microphone. You can also untick **Listen for Hey Vision** in the tray.
- **Ctrl + Alt + X** stops running tasks and speech. An input that was already sent can still finish.

For the phone, see [Android hands-free setup](android.md#speak-hands-free).
