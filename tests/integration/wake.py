"""Exercise the bundled microphone decoder with real Windows-synthesized PCM."""

import subprocess
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import sounddevice
import vosk

from vision.listener import MODEL, Decoder


def test():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(sys.executable).resolve().parent.parent
    vosk.SetLogLevel(-1)
    print("PortAudio", sounddevice.get_portaudio_version())
    model = vosk.Model(str(path / MODEL))
    with TemporaryDirectory() as work:
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                """
        Add-Type -AssemblyName System.Speech
        $s=New-Object System.Speech.Synthesis.SpeechSynthesizer
        $i=0
        foreach($sentence in 'Hey Vision', 'Hey Vision open my email', 'open calculator', 'the weather is sunny', 'Hey Vision stop', 'Hey Vision read all my unread emails in August Chrome', 'Hey Vision apply to this job in August Chrome', 'Hello Vision') {
          $s.SetOutputToWaveFile((Join-Path $pwd "$i.wav"))
          $s.Speak($sentence)
          $s.SetOutputToNull()
          $i++
        }
        $s.Dispose()
        """,
            ],
            cwd=work,
            check=True,
        )
        results = []
        for i, mode in enumerate(
            ["ready", "ready", "active", "ready", "speaking", "ready", "ready", "ready"]
        ):
            with wave.open(str(Path(work) / f"{i}.wav")) as sound:
                rate = sound.getframerate()
                assert sound.getnchannels() == 1 and sound.getsampwidth() == 2
                audio = sound.readframes(sound.getnframes()) + bytes(rate * 4)
                decoder = Decoder(model, rate, ["August", "Home"])
                step = rate // 5
                for start in range(0, len(audio), step):
                    result = decoder.feed(audio[start : start + step], mode)
                    if result is not None:
                        break
                results.append(result)
        print("Offline fixture results", results, flush=True)
        assert results[0] == "" and results[3] is None
        assert results[1] and "open" in results[1]
        assert results[2] and "calculator" in results[2]
        assert results[4] == "stop"
        from vision.quick import plan

        result = plan(
            "auto",
            results[5] or "",
            selected="Default",
            known={"Default": "Home", "Profile 3": "August"},
        )
        assert result and result.kind == "unread" and result.profile == "Profile 3", results[5]
        assert results[6] == "apply to this job in august chrome", results[6]
        assert results[7] == "", results[7]


if __name__ == "__main__":
    test()
