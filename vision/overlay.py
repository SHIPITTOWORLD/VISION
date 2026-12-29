"""An optional non-activating Windows status strip. No task contents leave the process."""

import asyncio
import os
import subprocess
from pathlib import Path

# Only fixed status words and a count are sent, never utterances, prompts or account details.
PROGRAM = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Windows.Forms -TypeDefinition @'
using System.Windows.Forms;
public class VisionStrip : Form {
    protected override bool ShowWithoutActivation {get {return true;}}
    protected override CreateParams CreateParams {
        get {
            CreateParams p=base.CreateParams;
            p.ExStyle|=0x080800A0;
            return p;
        }
    }
}
'@
$f=New-Object VisionStrip
$f.Text="VISION · Voice status"
$f.FormBorderStyle='None'
$f.TopMost=$true
$f.StartPosition='Manual'
$f.ShowInTaskbar=$false
$f.Opacity=0.95
$f.AutoScaleMode='None'
$f.ClientSize=[Drawing.Size]::new(258,44)
$area=[Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$f.Location=[Drawing.Point]::new(($area.Right-278),($area.Top+18))
$f.BackColor=[Drawing.ColorTranslator]::FromHtml('#0A1D29')
$mark=New-Object Windows.Forms.Label
$mark.SetBounds(0,0,84,44)
$mark.Text='VISION'
$mark.TextAlign='MiddleCenter'
$mark.Font=[Drawing.Font]::new('Segoe UI',10,[Drawing.FontStyle]::Bold)
$mark.ForeColor=[Drawing.ColorTranslator]::FromHtml('#76E2D6')
$f.Controls.Add($mark)
$line=New-Object Windows.Forms.Label
$line.SetBounds(84,0,174,44)
$line.Font=[Drawing.Font]::new('Segoe UI',10)
$line.TextAlign='MiddleLeft'
$line.ForeColor=[Drawing.Color]::White
$f.Controls.Add($line)
$reader=[IO.StreamReader]::new([Console]::OpenStandardInput())
$script:next=$reader.ReadLineAsync()
$timer=New-Object Windows.Forms.Timer
$timer.Interval=90
$timer.Add_Tick({
    if(!$script:next.IsCompleted){return}
    $message=$script:next.Result
    if($null -eq $message){[Windows.Forms.Application]::ExitThread(); return}
    if($message -eq 'hide'){$f.Hide()}
    else {
        $line.Text=$message
        if(!$f.Visible){$f.Show()}
    }
    $script:next=$reader.ReadLineAsync()
})
$timer.Start()
[Windows.Forms.Application]::Run()
$f.Dispose()
"""


def label(assistant):
    if not assistant.enabled or not assistant.show_status:
        return "hide"
    if assistant.error:
        return "Check audio settings"
    state = assistant.status
    if state == "speaking":
        return "Speaking"
    if assistant.queue.pending:
        return "Waiting for you"
    if assistant.queue.active:
        return f"Working  /  {len(assistant.queue.active)} active"
    return {
        "active": "Listening",
        "starting": "Starting microphone",
        "muted": "Listening once",
    }.get(state, "hide")


async def display(assistant):
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    proc = None
    previous = None
    try:
        while True:
            if (assistant.enabled and assistant.show_status) or proc:
                if not proc:
                    proc = await asyncio.create_subprocess_exec(
                        str(exe),
                        "-NoProfile",
                        "-STA",
                        "-NonInteractive",
                        "-Command",
                        PROGRAM,
                        stdin=asyncio.subprocess.PIPE,
                        stdout=subprocess.DEVNULL,
                        stderr=None
                        if os.environ.get("VISION_TEST_OVERLAY")
                        else subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                value = label(assistant)
                if value != previous:
                    proc.stdin.write((value + "\n").encode())
                    await proc.stdin.drain()
                    previous = value
                if proc.returncode is not None:
                    return
            await asyncio.sleep(0.16)
    except OSError:
        return
    finally:
        if proc and proc.returncode is None:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 2)
            except TimeoutError:
                proc.kill()
                await proc.wait()
