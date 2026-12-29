"""Inject synthesized PCM at the microphone boundary and capture speech in memory."""

import asyncio
import queue as sync
import subprocess
import sys
import time
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import sounddevice

from vision import assistant, tasks
from vision.assistant import Assistant
from vision.providers import Router


class Stream:
    def __init__(self):
        self.frames = sync.Queue()
        self.buffer = b""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, count):
        time.sleep(0.05)
        if not self.buffer:
            try:
                self.buffer = self.frames.get_nowait()
            except sync.Empty:
                pass
        chunk, self.buffer = self.buffer[: count * 2], self.buffer[count * 2 :]
        return chunk.ljust(count * 2, b"\0"), False


async def run(folder):
    await asyncio.to_thread(
        subprocess.run,
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            r"""
        $ErrorActionPreference="Stop"
        Add-Type -AssemblyName System.Speech
        $s=New-Object System.Speech.Synthesis.SpeechSynthesizer
        $fmt=[System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
        foreach($word in 'Hey Vision','open calculator'){
            $s.SetOutputToWaveFile((Join-Path $pwd "$word.wav"),$fmt)
            $s.Speak($word)
            $s.SetOutputToNull()
        }
        $s.Dispose()
    """,
        ],
        cwd=folder,
        check=True,
    )

    def audio(word):
        with wave.open(str(folder / (word + ".wav"))) as inp:
            assert inp.getframerate() == 16000 and inp.getsampwidth() == 2
            return inp.readframes(inp.getnframes())

    app = tasks.Queue(Router(None), folder / "queue.sqlite")
    voice = app.assistant = Assistant(app)
    stream = Stream()
    rendered = []
    native = assistant.native

    async def speaker(op, text):
        assert op == "say"
        assert int(await native("test", text)) > 1000
        rendered.append(text)

    async def until(check):
        for _ in range(200):
            if check():
                return
            await asyncio.sleep(0.1)
        raise AssertionError(
            (voice.status, voice.error, voice.mic.heard if voice.mic else None, rendered)
        )

    with (
        patch.object(sounddevice, "check_input_settings"),
        patch.object(sounddevice, "RawInputStream", return_value=stream),
        patch.object(assistant, "native", speaker),
        patch.object(tasks, "launch", return_value="Opened calculator.") as launch,
    ):
        try:
            voice.configure(True)
            await until(lambda: voice.ready)
            await asyncio.sleep(0.7)
            stream.frames.put(audio("Hey Vision"))
            await until(lambda: rendered and voice.status == "active")
            assert rendered[0].startswith("I'm here")
            print(
                "Standalone wake produced a synthesized answer and re-armed the listener.",
                flush=True,
            )
            await asyncio.sleep(0.7)
            stream.frames.put(audio("open calculator"))
            await until(lambda: len(rendered) > 1)
            assert launch.call_count == 1 and launch.call_args.args[0].name == "Calculator"
            assert rendered[-1] == "Opened calculator."
            print(
                "Confirmed a separate follow-up command, one local dispatch and second spoken response.",
                flush=True,
            )
            await until(lambda: not voice.speech and not app.active)
            voice.microphone_test()
            await asyncio.sleep(0.8)
            stream.frames.put(audio("Hey Vision"))
            await until(lambda: voice.check_state["phase"] == "follow")
            await asyncio.sleep(0.8)
            stream.frames.put(audio("open calculator"))
            await until(lambda: voice.check_state["phase"] == "passed")
            assert voice.check_state["blocks"] > 0 and launch.call_count == 1
            print("Microphone check recognized both phrases without dispatch.", flush=True)
        finally:
            await voice.close()
            await app.shutdown()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.executable = str(Path(sys.argv[1]).resolve() / "runtime/python.exe")
    with TemporaryDirectory() as tmp:
        asyncio.run(run(Path(tmp)))
