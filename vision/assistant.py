"""Windows shell commands and local speech. No microphone capture until invoked."""

import asyncio
import ctypes
import json
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

from .providers import Problem
from .tasks import Request

# Constant program. All task text travels as JSON through stdin, never as shell text.
PROGRAM = r"""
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
if($job.op -eq 'review'){
  $form.ClientSize=[Drawing.Size]::new(560,350)
  $head.Text='VISION    /    REVIEW ACTION'
  $inputBox.Multiline=$true
  $inputBox.ReadOnly=$true
  $inputBox.ScrollBars='Vertical'
  $inputBox.Font=$form.Font
  $inputBox.Height=190
  $inputBox.Text=$job.text
  $note.Top=254
  $note.Text='Only this action will be approved.'
  $ok.Top=294
  $ok.Text='Approve'
  $alt.Top=294
  $alt.Text='Stop task'
  $form.AcceptButton=$null
  $form.CancelButton=$alt
}
$form.Add_Shown({$form.Activate(); $inputBox.Focus() | Out-Null})
$reply=$form.ShowDialog()
if($job.op -eq 'review'){
  if($reply -eq 'OK'){ [Console]::Write('yes') } else { [Console]::Write('no') }
}elseif($reply -eq 'Retry'){ [Console]::Write('::listen') }
elseif($reply -eq 'OK'){ [Console]::Write($inputBox.Text) }
$form.Dispose()
"""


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
        async with asyncio.timeout(300 if op in {"palette", "review"} else 45):
            out, err = await proc.communicate(json.dumps(dict(op=op, text=text)).encode())
        if proc.returncode:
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
        self.modal = asyncio.Lock()

    def schedule(self, mode):
        if self.loop and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.trigger, mode)

    def spawn(self, work):
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    def trigger(self, mode):
        if mode == "stop":
            for uid in list(self.queue.active):
                self.queue.stop(uid)
            for task in list(self.tasks):
                if task != self.pump:
                    task.cancel()
            return
        if not self.interactive or self.interactive.done():
            self.interactive = self.spawn(self.command(mode))

    def say(self, text):
        if self.speech and not self.speech.done():
            self.speech.cancel()
        self.speech = self.spawn(self._say(text))

    async def _say(self, text):
        try:
            await native("say", text[:520])
        except (OSError, Problem):
            self.error = "Windows couldn't play speech. Check the installed voice and audio output."

    async def hear(self):
        if self.listening:
            raise Problem("Already listening.")
        if self.speech and not self.speech.done():
            self.speech.cancel()
        self.listening = True
        try:
            text = await native("listen")
            if not text:
                raise Problem("I didn't catch that. Try again or type your command.")
            return text
        finally:
            self.listening = False

    async def command(self, mode):
        self.error = ""
        try:
            prompt = "::listen" if mode == "listen" else await native("palette")
            if prompt == "::listen":
                prompt = await self.hear()
            if not prompt:
                return
            if prompt.lower().strip(" .!") in (
                "stop",
                "stop task",
                "stop all tasks",
                "vision stop",
            ):
                self.trigger("stop")
                return
            req = Request(
                mode="auto",
                prompt=prompt,
                profile=self.profile,
                mailbox=self.mailbox,
                approval="task",
                speak=self.speak or mode == "listen",
            )
            self.queue.submit(req)
        except (OSError, Problem, ValueError) as exc:
            self.error = (
                str(exc)
                if isinstance(exc, Problem)
                else "I couldn't start the command. Check your Windows settings."
            )
            self.say(self.error)

    def review(self, job, ticket, label, decision):
        async def run():
            async with self.modal:
                if decision.done():
                    return
                try:
                    reply = await native(
                        "review",
                        f"{job['target']}\n{job['prompt'][:300]}\n\nProposed action\n{label}",
                    )
                    if decision.done():
                        return
                    if reply == "yes":
                        self.queue.approve(job["id"], ticket)
                    elif reply == "no":
                        self.queue.stop(job["id"])
                except (Problem, OSError):
                    self.error = "Review the requested action in the VISION workspace."

        task = self.spawn(run())
        decision.add_done_callback(lambda _: task.cancel())

    async def hotkeys(self):
        user = ctypes.WinDLL("user32", use_last_error=True)
        modes = {1: ("palette", 0x20), 2: ("listen", ord("V")), 3: ("stop", ord("X"))}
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
                await asyncio.sleep(0.08)
        finally:
            for i in bound:
                user.UnregisterHotKey(None, i)
            self.keys.clear()

    def start(self):
        if sys.platform == "win32":
            self.loop = asyncio.get_running_loop()
            self.pump = self.spawn(self.hotkeys())

    async def close(self):
        self.queue.assistant = None
        self.loop = None
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
