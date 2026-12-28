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


def mail_grammar(names):
    phrases = [
        "[unk]",
        "hey vision",
        "read all my unread emails in",
        "read my unread emails",
        "read my unread mail",
        "read all of my unread messages",
        "read my gmail",
        "read my emails",
        "open my email",
        "in chrome",
        "chrome profile",
        "on my",
        "in",
        "from",
        "using",
    ]
    return phrases + [f"{name} chrome" for name in names] + [f"in {name} chrome" for name in names]


def clarify_mail(command, candidate, names):
    """Use local vocabulary only with independent evidence for both intent and profile."""
    if not command or not re.match(r"^read\b", command):
        return command
    if not re.search(r"\b(?:unread|red|read|mail|emails?|males?|meals?)\b", command[4:]):
        return command
    matched = re.fullmatch(
        r"(?:hey vision )?read (?:all (?:of )?)?my unread (?:emails?|mail|messages)(?: (?:in|from|using|on) (.+) chrome)?",
        candidate,
    )
    if not matched:
        return command
    profile = matched[1]
    if profile:
        # Never substitute a grammar guess for an unrecognized account name.
        if profile not in names or not re.search(r"\b" + re.escape(profile) + r"\b", command):
            return command
    elif not re.fullmatch(
        r"read (?:all (?:of )?)?(?:my )?(?:and |in )?(?:unread|read|red) (?:to )?(?:emails?|mail|males?|meals?|messages)",
        command,
    ):
        return command
    if re.search(
        r"\b(?:not|never|only|preview|previews|subjects|send|delete|forward|reply|outlook|except|don't)\b",
        command,
    ):
        return command
    return WAKE.sub("", candidate)


class Decoder:
    def __init__(self, model, rate, names=()):
        import vosk

        self.speech = vosk.KaldiRecognizer(model, rate)
        self.names = tuple(
            sorted(
                {
                    n.strip().lower()
                    for n in names
                    if re.fullmatch(r"[a-zA-Z ]{1,60}", n) and n.strip()
                }
            )
        )
        self.keyword = vosk.KaldiRecognizer(model, rate, json.dumps(mail_grammar(self.names)))
        self.mode = None

    def feed(self, data, mode):
        if mode != self.mode:
            self.speech.Reset()
            self.keyword.Reset()
            self.mode = mode
        if mode == "muted":
            return None
        if mode in ("active", "ready"):
            self.keyword.AcceptWaveform(data)
        if self.speech.AcceptWaveform(data):
            text = json.loads(self.speech.Result())["text"]
            if mode == "speaking":
                return command_for(text, mode)
            candidate = json.loads(self.keyword.FinalResult())["text"]
            command = command_for(text, mode, candidate.startswith("hey vision"))
            return clarify_mail(command, candidate, self.names)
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
        from .quick import profiles

        decoder = Decoder(model, rate, profiles().values())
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
