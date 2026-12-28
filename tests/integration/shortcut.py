"""Exercise the global shortcut and inbox command on a disposable Windows CI runner."""

import asyncio
import ctypes
import os
import sys
import time
from unittest.mock import patch

import httpx

from vision.assistant import Assistant
from vision.providers import Router
from vision.tasks import Queue


async def test():
    if sys.platform != "win32" or os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Run only on the dedicated Windows Actions desktop.")
    import uiautomation as auto

    async with httpx.AsyncClient() as client:
        queue = Queue(Router(client), ":memory:")
        shell = Assistant(queue)
        shell.speak = False
        queue.assistant = shell
        shell.start()
        try:
            await asyncio.sleep(0.35)
            assert "palette" in shell.keys
            root = auto.GetRootControl()
            before = {w.NativeWindowHandle for w in root.GetChildren()}
            with patch("vision.quick.webbrowser.open_new_tab", return_value=True) as launch:
                start = time.perf_counter()
                keys = [0x11, 0x12, 0x20]
                user = ctypes.WinDLL("user32", use_last_error=True)
                for key in keys:
                    user.keybd_event(key, 0, 0, 0)
                for key in reversed(keys):
                    user.keybd_event(key, 0, 2, 0)
                async with asyncio.timeout(15):
                    while True:
                        await asyncio.sleep(0.12)
                        panel = next(
                            (
                                w
                                for w in root.GetChildren()
                                if w.NativeWindowHandle not in before and w.Name == "VISION"
                            ),
                            None,
                        )
                        if panel:
                            break
                print("Shortcut opened command box in", round(time.perf_counter() - start, 2), "s")
                edit = panel.EditControl(searchDepth=2)
                edit.GetValuePattern().SetValue("Open my emails")
                run = panel.ButtonControl(searchDepth=2, Name="Run")
                start = time.perf_counter()
                run.GetInvokePattern().Invoke()
                async with asyncio.timeout(15):
                    while not queue.history() or queue.active:
                        await asyncio.sleep(0.02)
                        assert not queue.pending
                job = queue.history()[0]
                assert job["state"] == "done", job
                assert job["provider"] is None and job["paid_calls"] == 0
                launch.assert_called_once_with("https://mail.google.com/mail/u/0/#inbox")
                print("Reached browser handoff in", round(time.perf_counter() - start, 2), "s")
                print("Inbox destination verified, no approvals, no model calls.")
        finally:
            await shell.close()
            queue.db.close()


if __name__ == "__main__":
    asyncio.run(test())
