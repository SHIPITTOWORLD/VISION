# Check hands-free voice on Windows

Start with a local command so you can test the microphone and speaker without an API account.

1. Turn on **Hey Vision** in the workspace. Wait for **Listening for “Hey Vision”**.
2. Open **Audio** and say **“Hey Vision”**. Check that the level moves. VISION should answer **“I'm here. What can I do?”**
3. Wait until the answer ends and the status changes to **Listening**. Say **“Open Calculator.”** No second wake phrase is needed.
4. Try **“What are you doing?”** while a task runs. Say **“Hey Vision, pause”** during a spoken answer if you want to ask something else.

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

The built-in recognizer can miss a wake phrase or mishear a profile name. A synthetic speech test is useful for checking the application but cannot predict results for your voice, accent, microphone or room. In a separate smoke test, three of four Flite voices triggered the standalone wake phrase. The remaining voice was transcribed as “it addition”. In the workspace you can also use **Ctrl + Alt + V** for a single Windows dictation command, or **Ctrl + Alt + Space** for typed input.

## Privacy and stopping

The meter and most recent transcription are available to the authenticated local workspace while the microphone runs. Raw microphone input stays on the PC. A recognized command can go to an eligible model and appear in task history. Anyone within microphone range can give commands during a conversation.

- **Go to sleep** ends the conversation and returns to wake detection.
- **Stop listening** turns off the hands-free microphone. You can also untick **Listen for Hey Vision** in the tray.
- **Ctrl + Alt + X** stops running tasks and speech. An input that was already sent can still finish.

For the phone, see [Android hands-free setup](android.md#speak-hands-free).
