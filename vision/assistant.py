"""Windows shell commands and local speech. No microphone capture until invoked."""

import asyncio
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from collections import deque
from ctypes import wintypes
from pathlib import Path

from .applications import JOB_FORM, foreground_job, posting
from .chrome import resumes
from .listener import FOLLOWUP, Microphone
from .providers import Problem
from .quick import URL, profiles, resolve_profile
from .tasks import Request

# Constant program. All task text travels as JSON through stdin, never as shell text.
PROGRAM = (
    r"""
$ErrorActionPreference='Stop'
[Console]::InputEncoding=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$job=([Console]::In.ReadToEnd() | ConvertFrom-Json)
if($job.op -in @('listen','say','test')){
  Add-Type -AssemblyName System.Speech
  if($job.op -eq 'listen'){
    $r=New-Object System.Speech.Recognition.SpeechRecognitionEngine
    try {
      $r.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
      $r.SetInputToDefaultAudioDevice()
      [System.Media.SystemSounds]::Asterisk.Play()
      $heard=$r.Recognize([TimeSpan]::FromSeconds(9))
      if($heard -and $heard.Confidence -ge 0.55){[Console]::Write($heard.Text)}
    } finally {$r.Dispose()}
  } else {
    $s=New-Object System.Speech.Synthesis.SpeechSynthesizer
    try {
      if($job.op -eq 'test'){
        $audio=New-Object IO.MemoryStream
        $s.SetOutputToWaveStream($audio)
      }
      $s.Rate=1
      $s.Speak([string]$job.text)
      if($job.op -eq 'test'){[Console]::Write([string]$audio.Length)}
    } finally {$s.Dispose()}
  }
  exit 0
}
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$form=New-Object Windows.Forms.Form
$form.Text='VISION'
$form.TopMost=$true
$form.StartPosition='CenterScreen'
$form.ClientSize=[Drawing.Size]::new(560,192)
$form.FormBorderStyle='FixedDialog'
$form.MaximizeBox=$false
$form.MinimizeBox=$false
$form.BackColor=[Drawing.ColorTranslator]::FromHtml('#0b1b26')
$form.ForeColor=[Drawing.Color]::White
$form.Font=[Drawing.Font]::new('Segoe UI',11)
$head=New-Object Windows.Forms.Label
$head.SetBounds(22,16,516,26)
$head.ForeColor=[Drawing.ColorTranslator]::FromHtml('#76e2d6')
$head.Text='VISION    /    QUICK COMMAND'
$form.Controls.Add($head)
$inputBox=New-Object Windows.Forms.TextBox
$inputBox.SetBounds(22,54,516,40)
$inputBox.MaxLength=1600
$inputBox.Font=[Drawing.Font]::new('Segoe UI',14)
$form.Controls.Add($inputBox)
$note=New-Object Windows.Forms.Label
$note.SetBounds(22,94,516,30)
$note.Text='Open my email   ·   Open Downloads   ·   Ask a question'
$form.Controls.Add($note)
$ok=New-Object Windows.Forms.Button
$ok.SetBounds(398,132,140,40)
$ok.Text='Run'
$ok.FlatStyle='Flat'
$ok.BackColor=$head.ForeColor
$ok.ForeColor=$form.BackColor
$ok.DialogResult='OK'
$form.Controls.Add($ok)
$form.AcceptButton=$ok
$alt=New-Object Windows.Forms.Button
$alt.SetBounds(244,132,140,40)
$alt.FlatStyle='Flat'
$alt.Text='Use voice'
$alt.DialogResult='Retry'
$form.Controls.Add($alt)
$form.KeyPreview=$true
$form.Add_KeyDown({if($_.KeyCode -eq 'Escape'){$form.Close()}})
"""
    + JOB_FORM
    + r"""
if($job.op -in @('review','handoff','submit')){
  $form.ClientSize=[Drawing.Size]::new(560,350)
  $head.Text='VISION    /    REVIEW ACTION'
  $inputBox.Multiline=$true
  $inputBox.ReadOnly=$true
  $inputBox.ScrollBars='Vertical'
  $inputBox.Font=$form.Font
  $inputBox.Height=190
  $inputBox.Text=([string]$job.text -replace '\r?\n', [Environment]::NewLine)
  $inputBox.BackColor=[Drawing.ColorTranslator]::FromHtml('#132c3b')
  $inputBox.ForeColor=[Drawing.Color]::White
  $inputBox.BorderStyle='None'
  $inputBox.HideSelection=$true
  $note.Top=254
  $note.Text='Only this action will be approved.'
  $ok.Top=294
  $ok.Text='Approve'
  $alt.Top=294
  $alt.Text='Stop task'
  if($job.op -eq 'submit'){
    $form.Text='VISION - Review application'
    $head.Text='VISION    /    FINAL REVIEW'
    $ok.Text='Submit once'
    $alt.Text='Leave open'
    $note.Text='Check the answers and attachment in Chrome first.'
  }
  if($job.op -eq 'handoff'){
    $form.Text='VISION - Your turn'
    $form.TopMost=$false
    $head.Text="VISION    /    YOUR TURN"
    $note.Text="Return when you're ready to resume this task."
    $ok.Text="Continue"
  }
  if($job.op -in @('handoff','submit')){
    $form.StartPosition='Manual'
    $screen=[Windows.Forms.Screen]::PrimaryScreen.WorkingArea
    $form.Location=[Drawing.Point]::new(($screen.Right-$form.Width-12),($screen.Bottom-$form.Height-12))
  }
  $form.AcceptButton=$null
  $form.CancelButton=$alt
}
$form.Add_Shown({
  $form.Activate()
  $inputBox.Focus() | Out-Null
  if($inputBox.ReadOnly){$inputBox.Select(0,0); $inputBox.ScrollToCaret()}
})
$reply=$form.ShowDialog()
if($job.op -in @('review','handoff','submit')){
  if($reply -eq 'OK'){ [Console]::Write('yes') } else { [Console]::Write('no') }
}elseif($reply -eq 'Retry'){ [Console]::Write('::listen') }
elseif($reply -eq 'OK'){ [Console]::Write($inputBox.Text) }
$form.Dispose()
"""
)


async def native(op, text=""):
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    proc = await asyncio.create_subprocess_exec(
        str(exe),
        "-NoProfile",
        "-NonInteractive",
        "-STA",
        "-Command",
        PROGRAM,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        async with asyncio.timeout(
            900
            if op in {"application", "handoff"}
            else 300
            if op in {"palette", "review", "submit", "say"}
            else 45
        ):
            out, err = await proc.communicate(json.dumps(dict(op=op, text=text)).encode())
        if proc.returncode:
            if op in {"application", "submit", "handoff", "review"}:
                raise Problem(
                    "I couldn't open the Windows dialog. Check that PowerShell and Windows Forms are available."
                )
            if op == "test":
                raise RuntimeError(err.decode(errors="replace")[:400])
            raise Problem(
                "Windows speech is unavailable. Check microphone permission, the speech language and installed voice."
            )
        return out.decode("utf-8-sig").strip()
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()


class Assistant:
    def __init__(self, queue):
        self.queue = queue
        self.loop = None
        self.tasks = set()
        self.pump = None
        self.listening = False
        self.profile = ""
        self.speak = True
        self.mailbox = "gmail"
        self.keys = []
        self.error = ""
        self.speech = None
        self.interactive = None
        self.application_panel = None
        self.applicant = {}
        self.modal = asyncio.Lock()
        self.enabled = False
        self.ready = False
        self.device = ""
        self.check = None
        self.check_state = {"phase": "idle", "message": ""}
        self.check_signal = None
        self.continuous = False
        self.show_status = True
        self.retry = asyncio.Event()
        self.mic = None
        self.worker = None
        self.deadline = 0
        self.dialogue = deque(maxlen=10)
        self.questions = {}
        self.playlist = deque()
        self.paused = False
        self.current = None
        self.held = deque()
        self.save_voice = lambda enabled: None
        self.status_changed = lambda status: None
        self.generation = 0

    def schedule(self, mode):
        if self.loop and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.trigger, mode)

    def spawn(self, work):
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    def trigger(self, mode):
        if mode == "application":
            self.open_application()
            return
        if mode == "toggle":
            try:
                self.configure(not self.enabled)
            except Problem as exc:
                self.error = str(exc)
            return
        if mode == "stop":
            self.cancel_test()
            for uid in list(self.queue.active):
                self.queue.stop(uid)
            self.silence()
            self.sleep()
            if self.application_panel:
                self.application_panel.cancel()
            if self.interactive:
                self.interactive.cancel()
            return
        if not self.interactive or self.interactive.done():
            self.interactive = self.spawn(self.command(mode))

    @property
    def status(self):
        if not self.enabled:
            return "off"
        if not self.ready:
            return "starting"
        if self.listening:
            return "muted"
        if self.speech and not self.speech.done():
            return "speaking"
        return "active" if self.deadline > time.monotonic() else "ready"

    def sync(self):
        if self.mic:
            status = self.status
            self.mic.mode = status if status not in ("off", "starting") else "muted"
        self.status_changed(self.status)

    def sleep(self):
        self.deadline = 0
        self.dialogue.clear()
        self.questions.clear()
        self.generation += 1
        self.sync()

    def configure(self, enabled, save=True):
        if save:
            self.save_voice(enabled)
        self.enabled = enabled
        self.retry.set()
        self.error = ""
        if not enabled:
            self.cancel_test()
            if self.mic:
                self.mic.stopped.set()
            self.ready = False
            self.sleep()
        elif not self.worker or self.worker.done():
            self.worker = self.spawn(self._listen_loop())
        self.sync()

    async def _listen_loop(self):
        loop = asyncio.get_running_loop()
        while self.enabled:
            self.retry.clear()
            mic = self.mic = Microphone()
            mic.device = self.device
            self.sync()

            def received(mode, text, owner=mic):
                if not owner.stopped.is_set():
                    loop.call_soon_threadsafe(self.receive, owner, mode, text)

            try:
                await asyncio.to_thread(mic.run, received)
            except Exception:
                if not mic.stopped.is_set():
                    self.error = "Microphone unavailable. Check Windows microphone access or select another input. Retrying in 5 seconds."
            finally:
                self.cancel_test()
                mic.stopped.set()
                self.ready = False
                self.mic = None
                self.sync()
            if self.enabled:
                try:
                    await asyncio.wait_for(self.retry.wait(), 5)
                except TimeoutError:
                    pass

    def audio_settings(self, device, continuous):
        self.continuous = continuous
        if self.deadline:
            self.extend()
        if device != self.device:
            self.device = device
            self.sleep()
            if self.mic:
                self.mic.stopped.set()
            self.retry.set()

    def extend(self):
        self.deadline = float("inf") if self.continuous else time.monotonic() + FOLLOWUP

    def microphone_test(self):
        if not self.enabled or not self.ready or not self.mic:
            raise Problem("Turn on Hey Vision and wait for the microphone to be ready.")
        if (
            self.check
            or self.listening
            or self.speech
            or self.queue.active
            or (self.application_panel and not self.application_panel.done())
        ):
            raise Problem("Wait until VISION is idle to run the microphone test.")
        self.sleep()
        self.check_state = {"phase": "wake", "message": "Say “Hey Vision” on its own, then pause."}
        self.check_signal = asyncio.Queue()
        self.error = ""
        self.check = self.spawn(self._test_microphone(self.mic))
        self.check.add_done_callback(self._check_finished)

    def _check_finished(self, task):
        # Cancellation can happen before the coroutine gets a first turn.
        if self.check is task:
            self.check_signal = self.check = None
            self.check_state = {"phase": "idle", "message": "Microphone test stopped."}

    def cancel_test(self):
        if self.check and not self.check.done():
            self.check.cancel()

    async def _test_microphone(self, mic):
        start = mic.blocks
        overflow = mic.overflows
        wake = False
        try:
            async with asyncio.timeout(40):
                while True:
                    mode, text = await self.check_signal.get()
                    if not wake and mode == "ready" and text == "":
                        wake = True
                        self.extend()
                        self.check_state = {
                            "phase": "reply",
                            "message": "Wake phrase detected. Listen for my reply.",
                        }
                        self.say("I'm here. Say open calculator to finish the sound check.")
                        await self.speech
                        if self.error:
                            raise Problem(
                                "Wake phrase detected. Check your speaker and installed voice."
                            )
                        self.check_state = {
                            "phase": "follow",
                            "message": "Now say “Open Calculator”. This test won't launch it.",
                        }
                    elif wake and mode == "active" and text == "open calculator":
                        self.check_state = {
                            "phase": "passed",
                            "message": "Wake and follow-up recognized. If you heard my reply, your speaker works too.",
                        }
                        return
        except TimeoutError:
            if mic.blocks == start:
                issue = "No audio arrived. Choose a working microphone and check Windows privacy settings."
            elif wake:
                issue = "Wake detected, but I missed the follow-up. Wait for my reply to finish before speaking."
            else:
                issue = "I missed the wake phrase. Check the meter and try “Hello Vision” or “Okay Vision”."
            self.check_state = {"phase": "failed", "message": issue}
        except Problem as exc:
            self.check_state = {"phase": "failed", "message": str(exc)}
        except asyncio.CancelledError:
            self.check_state = {"phase": "idle", "message": "Microphone test stopped."}
        finally:
            self.check_state.update(
                rate=mic.rate, blocks=mic.blocks - start, overflows=mic.overflows - overflow
            )
            self.check_signal = self.check = None
            self.sleep()

    def receive(self, mic, mode, text):
        if self.mic is not mic or not self.enabled or mic.stopped.is_set():
            return
        if text is None:
            self.ready = True
            self.error = ""
            self.sync()
            return
        if self.status != mode:
            return
        if self.check_signal is not None:
            self.check_signal.put_nowait((mode, text))
            return
        if mode == "ready":
            self.sleep()
        self.extend()
        self.sync()
        if not text:
            self.say("I'm here. What can I do?")
            return
        try:
            self.dispatch(text, True)
        except (OSError, Problem, ValueError) as exc:
            self.report(exc)

    def silence(self):
        self.playlist.clear()
        self.held.clear()
        self.paused = False
        self.current = None
        if self.speech:
            self.speech.cancel()
        self.speech = None
        self.sync()

    def playback(self, command):
        if command == "resume":
            if self.paused:
                self.playlist.extend(self.held)
                self.held.clear()
                self.paused = False
                self.play()
            return
        if command == "pause":
            if self.paused or not (self.current or self.playlist):
                return
            if self.current:
                self.held.append(self.current)
            self.held.extend(self.playlist)
            self.playlist.clear()
            self.paused = True
        elif command == "next email":
            upcoming = self.held if self.paused else self.playlist
            item = self.current or (upcoming[0] if upcoming else None)
            if not item or item[1] is None:
                return
            while upcoming and upcoming[0][1] == item[1]:
                upcoming.popleft()
            if self.paused:
                self.playback("resume")
                return
        if self.speech:
            self.speech.cancel()
        self.speech = self.current = None
        self.play()

    def say(self, text, mail=None):
        # Preserve all characters. Bound the duration of a single interruptible utterance.
        text = text.strip()
        while text:
            at = len(text)
            if at > 1150:
                at = max(text.rfind(". ", 0, 1150), text.rfind("\n", 0, 1150)) + 1
                if at < 350:
                    at = text.rfind(" ", 0, 1150)
                if at <= 0:
                    at = 1150
            output = self.held if self.paused and mail is not None else self.playlist
            output.append((text[:at], mail))
            text = text[at:].lstrip()
        self.play()

    def play(self):
        if self.playlist and (not self.speech or self.speech.done()):
            self.speech = self.spawn(self._speak())
        self.sync()

    async def _speak(self):
        try:
            while self.playlist:
                self.current = self.playlist.popleft()
                await native("say", self.current[0])
        except (Problem, OSError):
            self.playlist.clear()
            self.error = "Windows couldn't play speech. Check the installed voice and audio output."
        finally:
            if self.speech is asyncio.current_task():
                self.speech = self.current = None
                if self.deadline:
                    self.extend()
                self.sync()

    async def hear(self):
        if self.listening:
            raise Problem("Already listening.")
        self.silence()
        self.listening = True
        self.sync()
        try:
            text = await native("listen")
            if not text:
                raise Problem("I didn't catch that. Try again or type your command.")
            return text
        finally:
            self.listening = False
            self.sync()

    def dispatch(self, prompt, voice):
        words = prompt.lower().strip(" .!?")
        if words in ("continue", "continue task", "resume task", "i'm done", "i am done"):
            pending = [
                (uid, ticket)
                for uid, (ticket, _, info) in self.queue.pending.items()
                if info.get("handoff")
            ]
            if len(pending) == 1:
                self.queue.approve(*pending[0])
                self.say("Continuing.")
                return
            if self.queue.pending:
                self.say("Use the review window to choose the action.")
                return
        if words in (
            "start virtual desktop",
            "start the virtual desktop",
            "open virtual desktop",
            "start the virtual machine",
            "start noca",
        ):
            self.queue.live.launch()
            self.say("Starting the offline desktop. I'll let you know when it's ready.")
            self.spawn(self.announce_guest(self.queue.live.boot))
            return
        if words == "stop reading":
            for uid in list(self.queue.mail):
                self.queue.stop(uid)
            self.silence()
            return
        if words in ("stop", "stop task", "stop all tasks", "vision stop"):
            self.trigger("stop")
            return
        if words in ("pause", "resume", "next email"):
            self.playback(words)
            return
        if words in ("stop listening", "turn off hands free"):
            self.configure(False)
            self.queue.quiet.update(self.queue.active)
            self.silence()
            return
        if words in ("go to sleep", "end conversation", "forget our conversation"):
            self.queue.quiet.update(self.queue.active)
            self.sleep()
            self.silence()
            return
        if words in ("what are you doing", "what's running", "task status", "status"):
            running = [job for job in self.queue.history() if job["id"] in self.queue.active]
            self.say(
                " ".join(
                    f"{job['mode']} task, {job['state']}, {job['steps']} steps." for job in running
                )
                or "No tasks are running."
            )
            return
        if re.match(
            r"^(?:(?:please|can you|could you) )?(?:apply (?:to|for) (?:this|the) (?:job|role|position)|(?:start|open|begin) (?:a |the )?job application)\b",
            words,
        ):
            self.open_application(prompt, voice)
            return
        kind = "auto"
        if re.match(r"^(?:in (?:the )?(?:virtual desktop|virtual machine)|in noca)\b", words):
            kind = "vm"
        elif words.startswith(("on my computer ", "on my pc ", "on my desktop ")):
            kind = "windows"
        req = Request(
            mode=kind,
            session=self.queue.live.session if kind == "vm" else "",
            prompt=prompt,
            target="Desktop" if kind == "windows" else "",
            profile=self.profile,
            mailbox=self.mailbox,
            approval="task",
            speak=self.speak or voice,
        )
        if voice and self.deadline <= time.monotonic():
            self.sleep()
        if voice:
            self.extend()
        uid = self.queue.submit(req, dialogue=list(self.dialogue) if voice else None)
        if voice:
            self.questions[uid] = self.generation
        self.sync()

    def open_application(self, prompt="", voice=False):
        if not self.application_panel or self.application_panel.done():
            self.application_panel = self.spawn(self.application(prompt, voice))

    async def application(self, prompt, voice):
        self.error = ""
        try:
            if self.queue.router.offline:
                raise Problem("Turn off Local only to open an online job posting.")
            known = profiles()
            if not known:
                raise Problem("Open a Chrome profile on this PC first.")
            try:
                selected = resolve_profile(prompt, self.profile, known)
            except Problem:
                selected = ""
            link = URL.search(prompt)
            url = link.group().rstrip(".,;)") if link else await asyncio.to_thread(foreground_job)
            if voice:
                self.say(
                    "Review the Chrome profile and application details."
                    if url
                    else "Paste the complete posting link in the application window."
                )
            data = dict(
                url=url,
                profiles=known,
                selected=selected,
                resumes=resumes(),
                contact=self.applicant,
                remember=bool(self.applicant),
            )
            while True:
                reply = await native("application", data)
                if not reply:
                    return
                values = json.loads(reply)
                req = Request(
                    mode="browser",
                    prompt="Apply to this job",
                    target=values["target"],
                    contact=values["contact"],
                    profile=values["profile"],
                    resume=values["resume"],
                    approval="task",
                    speak=self.speak or voice,
                )
                if req.profile not in known:
                    raise Problem("Select an available Chrome profile.")
                if posting(req.target):
                    break
                data.update(
                    url=req.target,
                    selected=req.profile,
                    contact=values["contact"],
                    remember=values["remember"],
                    invalid=True,
                )
            self.queue.submit(req, guided=True)
            self.applicant = req.contact.model_dump() if values["remember"] else {}
        except (OSError, ValueError, Problem, KeyError, TimeoutError) as exc:
            self.report(exc)

    async def announce_guest(self, boot):
        await asyncio.shield(boot)
        if self.enabled and self.deadline:
            self.say(self.queue.live.issue or "Your virtual desktop is ready.")

    def complete(self, job):
        if self.questions.pop(job["id"], None) != self.generation:
            return
        if job["mode"] == "ask" and job["state"] == "done":
            self.dialogue.append((job["prompt"][:1600], job["result"][:3000]))
        if self.deadline:
            self.extend()
        self.sync()

    def report(self, exc):
        self.error = (
            str(exc)
            if isinstance(exc, Problem)
            else "I couldn't start the command. Check your Windows settings."
        )
        self.say(self.error)

    async def command(self, mode):
        self.error = ""
        try:
            prompt = "::listen" if mode == "listen" else await native("palette")
            voice = prompt == "::listen"
            if voice:
                prompt = await self.hear()
            if prompt:
                self.dispatch(prompt, voice)
        except (OSError, Problem, ValueError) as exc:
            self.report(exc)

    def review(self, job, ticket, label, decision):
        info = job["approval"]
        op = "handoff" if info.get("handoff") else "submit" if info.get("submit") else "review"
        if op == "handoff" and self.enabled:
            self.say("Check the form in Chrome. Say Hey Vision, continue when ready.")
        if op == "submit" and self.enabled:
            self.say(
                "Please review the application in Chrome. Choose Submit once when you're ready."
            )

        details = (
            f"{job['target']}\n\n{label}"
            if op == "submit"
            else f"{job['target']}\n{job['prompt'][:300]}\n\n{label}"
        )

        async def run():
            async with self.modal:
                if decision.done():
                    return
                try:
                    reply = await native(op, details)
                    if decision.done():
                        return
                    if reply == "yes":
                        self.queue.approve(job["id"], ticket)
                    elif reply == "no":
                        self.queue.stop(job["id"])
                except (Problem, OSError, TimeoutError):
                    self.error = "Review the requested action in the VISION workspace."

        task = self.spawn(run())
        decision.add_done_callback(lambda _: task.cancel())

    async def hotkeys(self):
        user = ctypes.WinDLL("user32", use_last_error=True)
        modes = {
            1: ("palette", 0x20),
            2: ("listen", ord("V")),
            3: ("stop", ord("X")),
            4: ("application", ord("J")),
        }
        bound = []
        try:
            for i, (name, vk) in modes.items():
                if user.RegisterHotKey(None, i, 0x4003, vk):  # Ctrl + Alt, no repeat
                    bound.append(i)
                    self.keys.append(name)
            msg = wintypes.MSG()
            while True:
                while user.PeekMessageW(ctypes.byref(msg), None, 0x0312, 0x0312, 1):
                    if msg.wParam in bound:
                        self.trigger(modes[msg.wParam][0])
                if self.mic and self.mic.mode != self.status:
                    self.sync()
                await asyncio.sleep(0.08)
        finally:
            for i in bound:
                user.UnregisterHotKey(None, i)
            self.keys.clear()

    def start(self):
        if sys.platform == "win32":
            self.loop = asyncio.get_running_loop()
            from .overlay import display

            self.pump = self.spawn(self.hotkeys())
            self.spawn(display(self))
            if self.enabled:
                self.configure(True, save=False)

    async def close(self):
        self.configure(False, save=False)
        self.queue.assistant = None
        self.loop = None
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
