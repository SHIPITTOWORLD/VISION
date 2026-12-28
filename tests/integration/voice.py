"""Windows speech and assistant command tests, no microphone required."""

import asyncio
from unittest.mock import Mock

from vision.assistant import Assistant, native


async def test():
    size = int(await native("test", "Vision is ready."))
    assert size > 1024
    print("Local Windows speech rendered", size, "bytes")
    queue = Mock()
    shell = Assistant(queue)
    shell.start()
    try:
        await asyncio.sleep(0.35)
        print("Registered hotkeys", shell.keys)
        assert not shell.pump.done() and "palette" in shell.keys
        shell.trigger("palette")
        await asyncio.sleep(2)
        assert not shell.interactive.done()
        print("Quick command panel opened.")
    finally:
        await shell.close()


if __name__ == "__main__":
    asyncio.run(test())
