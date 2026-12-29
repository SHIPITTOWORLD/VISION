"""Run on an isolated interactive Windows runner using the installed VISION runtime."""

import asyncio
import ctypes
import secrets
import subprocess

from vision.actions import command
from vision.windows import Windows

# Own the target window. Never select an unrelated desktop application.
FORM = r"""
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object System.Windows.Forms.Form
$form.Text = 'TITLE'
$form.Width = 480
$form.Height = 260
$form.StartPosition = 'CenterScreen'
$button = New-Object System.Windows.Forms.Button
$button.Text = 'Check Pilot'
$button.Width = 240
$button.Height = 60
$button.Left = 60
$button.Top = 50
$button.Add_Click({if($button.Text -eq 'Check Pilot'){$button.Text = 'Pilot confirmed'}else{$button.Text='Visual confirmed'}})
$form.Controls.Add($button)
$form.Add_Shown({$form.Activate()})
[void]$form.ShowDialog()
"""


async def check():
    name = "PilotFixture-" + secrets.token_hex(10)
    window = Windows(name)
    form = await asyncio.create_subprocess_exec(
        "powershell.exe",
        "-NoProfile",
        "-STA",
        "-Command",
        FORM.replace("TITLE", name),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        # PowerShell and WinForms can take longer than five seconds on a cold runner.
        user = ctypes.windll.user32
        async with asyncio.timeout(30):
            while True:
                assert form.returncode is None, "The test window closed before becoming visible."
                handle = user.FindWindowW(None, name)
                if handle and user.IsWindowVisible(handle):
                    break
                await asyncio.sleep(0.15)
        await window.start()
        assert window.pid == form.pid
        obs = await window.observe()
        buttons = [i for i, label in enumerate(obs.labels, 1) if "Check Pilot" in label]
        assert len(buttons) == 1, obs.labels
        action = command(f"click #{buttons[0]}", obs)
        print("Windows UI Automation identified the test button.", flush=True)
        await window.execute(action, obs)
        await asyncio.sleep(1)
        result = await window.observe()
        assert any("Pilot confirmed" in label for label in result.labels), result.labels
        print("Windows Pilot clicked the fixture and observed the updated label.", flush=True)
        visual = Windows("Screen: " + name)
        await visual.start()
        screenshot = await visual.observe()
        assert screenshot.image.startswith("data:image/png;base64,")
        await visual.execute(command('point "180,105"', screenshot), screenshot)
        await asyncio.sleep(0.4)
        updated = await window.observe()
        assert any("Visual confirmed" in label for label in updated.labels), updated.labels
        await visual.close("finished")
        print("Verified screenshot and click within the selected window.", flush=True)
    finally:
        await window.close("finished")
        if form.returncode is None:
            form.terminate()
            await form.wait()


if __name__ == "__main__":
    asyncio.run(check())
