"""Local microphone worker. Audio never goes to the queue or network."""

import json
import re
import sys
import threading
import time
from pathlib import Path

MODEL = "vosk-model-small-en-us-0.15"
WAKE = re.compile(r"^hey[ ,]+vision\b[ ,.!?]*", re.I)
INTERRUPTS = {
    "stop",
    "stop reading",
    "stop listening",
    "go to sleep",
    "pause",
    "resume",
    "next email",
}
FOLLOWUP = 45


def command_for(text, state, detected=False):
    """Blank wakes the session, None stays silent. Reject echoed speech during playback."""
    text = text.lower().strip(" .!?")
    if not text or state == "muted":
        return None
    matched = WAKE.match(text)
    if matched:
        text = text[matched.end() :]
    if state == "speaking":
        return text if matched and text in INTERRUPTS else None
    if state == "ready" and not matched:
        # A grammar hit with uncertain dictation may wake, never dispatch the tail.
        if detected and re.match(r"^(?:a|hey|hay|he|hi) (?:revision|vision|visions)\b", text):
            return ""
        return None
    return text


class Decoder:
    def __init__(self, model, rate):
        import vosk

        self.speech = vosk.KaldiRecognizer(model, rate)
        self.keyword = vosk.KaldiRecognizer(model, rate, json.dumps(["hey vision", "[unk]"]))
        self.mode = None

    def feed(self, data, mode):
        if mode != self.mode:
            self.speech.Reset()
            self.keyword.Reset()
            self.detected = False
            self.mode = mode
        if mode == "muted":
            return None
        if mode == "ready":
            if self.keyword.AcceptWaveform(data):
                self.detected |= json.loads(self.keyword.Result())["text"].startswith("hey vision")
            elif not self.detected:
                self.detected = json.loads(self.keyword.PartialResult())["partial"].startswith(
                    "hey vision"
                )
        if self.speech.AcceptWaveform(data):
            text = json.loads(self.speech.Result())["text"]
            detected, self.detected = self.detected, False
            return command_for(text, mode, detected)
        return None


class Microphone:
    """A single long-lived worker owns the PortAudio device and decoder."""

    def __init__(self):
        self.mode = "ready"
        self.stopped = threading.Event()

    def run(self, notify):
        import sounddevice as sd
        import vosk

        path = Path(sys.executable).resolve().parent.parent / MODEL
        if not (path / "am/final.mdl").is_file():
            raise FileNotFoundError("Install the Windows release with offline speech.")
        vosk.SetLogLevel(-1)
        model = vosk.Model(str(path))
        rate = int(sd.query_devices(kind="input")["default_samplerate"])
        decoder = Decoder(model, rate)
        if self.stopped.is_set():
            return
        with sd.RawInputStream(samplerate=rate, channels=1, dtype="int16", latency="high") as mic:
            notify("ready", None)
            previous = self.mode
            changed = time.monotonic()
            while not self.stopped.is_set():
                data, overflow = mic.read(rate // 10)
                mode = self.mode
                if mode != previous or overflow:
                    changed = time.monotonic()
                    previous = mode
                # Discard buffered audio across mic handoffs and at the end of playback.
                if time.monotonic() - changed < 0.25:
                    mode = "muted"
                result = decoder.feed(bytes(data), mode)
                if result is not None:
                    notify(mode, result)
