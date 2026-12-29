"""Windows speech and assistant command tests, no microphone required."""

import asyncio
import ctypes
import os
from unittest.mock import Mock

from vision.assistant import Assistant, native


async def test():
    size = int(await native("test", "Vision is ready."))
    assert size > 1024
    print("Local Windows speech rendered", size, "bytes")
    queue = Mock()
    os.environ["VISION_TEST_OVERLAY"] = "1"
    shell = Assistant(queue)
    shell.start()
    try:
        await asyncio.sleep(0.35)
        print("Registered hotkeys", shell.keys)
        assert not shell.pump.done() and "palette" in shell.keys
        shell.enabled = shell.ready = True
        shell.extend()
        for _ in range(80):
            await asyncio.sleep(0.15)
            hwnd = ctypes.windll.user32.FindWindowW(None, "VISION · Voice status")
            if hwnd and ctypes.windll.user32.IsWindowVisible(hwnd):
                assert ctypes.windll.user32.GetForegroundWindow() != hwnd
                break
        else:
            raise AssertionError("No voice status strip")
        print("Non-activating Windows voice indicator appeared.")
        shell.enabled = False
        shell.trigger("palette")
        await asyncio.sleep(2)
        assert not shell.interactive.done()
        print("Quick command panel opened.")
    finally:
        await shell.close()


if __name__ == "__main__":
    asyncio.run(test())
