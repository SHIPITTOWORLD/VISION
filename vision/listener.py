"""Local microphone worker. Audio never goes to the queue or network."""

import json
import re
import sys
import threading
import time
from array import array
from pathlib import Path

MODEL = "vosk-model-small-en-us-0.15"
WAKE = re.compile(r"^(?:hey|hello|ok(?:ay)?)[ ,]+vision\b[ ,.!?]*", re.I)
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
        if detected and (
            re.fullmatch(
                r"(?:hey|hay|a|he) (?:division|version|vishnu|visions?|revision|russian|mission)",
                text,
            )
            or re.match(r"^(?:a|hey|hay|he|hi) (?:revision|vision|visions)\b", text)
        ):
            return ""
        return None
    return text


def mail_grammar(names):
    phrases = [
        "[unk]",
        "hey vision",
        "hello vision",
        "okay vision",
        "apply to this job",
        "apply for this job",
        "start job application",
        "open calculator",
        "test complete",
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


def job_command(text, candidate, names, mode):
    """Require matching evidence before opening a local, editable application dialog."""
    if mode == "ready" and not (
        WAKE.match(candidate) and re.match(r"^(?:hey|he|a|hello|ok(?:ay)?) vision\b", text)
    ):
        return None
    if re.search(r"\b(?:not|never|don't|cancel|stop|except)\b", text):
        return None
    phrase = WAKE.sub("", candidate)
    if phrase == "start job application" and "application" in text:
        return phrase
    match = re.fullmatch(r"apply (?:to|for) this job(?: in (.+) chrome)?", phrase)
    if not match or not re.search(
        r"\bthis (?:job|jump|role|position)\b|\bapply (?:do|for|to) this\b", text
    ):
        return None
    name = match[1]
    if name:
        if name not in names or not re.search(r"\b" + re.escape(name) + r"\b", text):
            return None
    elif not re.search(r"\b(?:job|jump)\s*$", text):
        return None
    return phrase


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
        self.last = ""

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
            self.last = text[:100]
            if mode == "speaking":
                return command_for(text, mode)
            candidate = json.loads(self.keyword.FinalResult())["text"]
            command = command_for(text, mode, bool(WAKE.match(candidate)))
            phrase = WAKE.sub("", candidate)
            if command in ("the open calculator", "open calculate") and phrase == "open calculator":
                return "open calculator"
            application = job_command(text, candidate, self.names, mode)
            if application:
                return application
            if (
                mode == "ready"
                and not command
                and text in {"hello", "okay", "ok"}
                and candidate in {"hello vision", "okay vision"}
            ):
                return ""
            return clarify_mail(command, candidate, self.names)
        return None


def inputs():
    import sounddevice as sd

    return {
        f"{sd.query_hostapis(d['hostapi'])['name']} · {d['name']}": i
        for i, d in enumerate(sd.query_devices())
        if d["max_input_channels"]
    }


def devices():
    try:
        return list(inputs())
    except Exception:
        return []


class Microphone:
    """A single long-lived worker owns the PortAudio device and decoder."""

    def __init__(self):
        self.mode = "ready"
        self.device = ""
        self.level = 0
        self.blocks = self.overflows = 0
        self.rate = 0
        self.heard = ""
        self.stopped = threading.Event()

    def run(self, notify):
        import sounddevice as sd
        import vosk

        path = Path(sys.executable).resolve().parent.parent / MODEL
        if not (path / "am/final.mdl").is_file():
            raise FileNotFoundError("Install the Windows release with offline speech.")
        vosk.SetLogLevel(-1)
        model = vosk.Model(str(path))
        device = inputs()[self.device] if self.device else None
        rate = 16000
        try:
            sd.check_input_settings(device=device, samplerate=rate, channels=1, dtype="int16")
        except sd.PortAudioError:
            rate = int(sd.query_devices(device, "input")["default_samplerate"])
        from .quick import profiles

        decoder = Decoder(model, rate, profiles().values())
        if self.stopped.is_set():
            return
        with sd.RawInputStream(
            device=device, samplerate=rate, channels=1, dtype="int16", latency="high"
        ) as mic:
            self.rate = rate
            notify("ready", None)
            previous = self.mode
            changed = time.monotonic()
            while not self.stopped.is_set():
                data, overflow = mic.read(rate // 10)
                mode = self.mode
                self.blocks += 1
                self.overflows += int(overflow)
                if mode != previous:
                    changed = time.monotonic()
                    previous = mode
                # Discard buffered audio across mic handoffs and at the end of playback.
                if time.monotonic() - changed < 0.25:
                    mode = "muted"
                samples = array("h", bytes(data))
                peak = max(abs(min(samples)), abs(max(samples)))
                self.level = min(
                    100, max(int(self.level * 0.75), round(100 * (peak / 32768) ** 0.5))
                )
                result = decoder.feed(bytes(data), mode)
                self.heard = decoder.last
                if result is not None:
                    notify(mode, result)
