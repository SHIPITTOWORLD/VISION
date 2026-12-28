"""A disposable Debian desktop with the NOCA computer controller on a private serial bus."""

import asyncio
import base64
import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from .actions import Observation
from .providers import Problem
from .remote import check_dispatch

BUNDLE = Path(os.environ.get("VISION_VM_DIR", Path(sys.executable).resolve().parent.parent / "vm"))
MAX_FRAME = 8 * 1024 * 1024


def emulator():
    if sys.platform == "win32":
        binary = BUNDLE / "qemu-system-x86_64.exe"
        return str(binary) if binary.is_file() else None
    return shutil.which("qemu-system-x86_64")


def installed():
    return bool(emulator() and all((BUNDLE / f).is_file() for f in ("kernel", "desktop.zst")))


def boot_command():
    if not installed():
        raise Problem(
            "The bundled NOCA desktop is missing. Install the full Windows build or configure VISION_VM_DIR."
        )
    return [
        emulator(),
        *(["-L", str(BUNDLE / "share/qemu")] if sys.platform == "win32" else []),
        "-nodefaults",
        "-no-user-config",
        "-no-reboot",
        "-machine",
        "pc",
        "-accel",
        "tcg,thread=single",
        "-cpu",
        "max",
        "-m",
        "2048",
        "-smp",
        "1",
        "-nic",
        "none",
        "-display",
        "none",
        "-monitor",
        "none",
        "-serial",
        "stdio",
        "-kernel",
        str(BUNDLE / "kernel"),
        "-initrd",
        str(BUNDLE / "desktop.zst"),
        "-append",
        "console=ttyS0,115200n8 rdinit=/init quiet loglevel=3 panic=1 mitigations=auto",
    ]


class VirtualDesktop:
    """One VM per task. No guest network, mounted host paths or shared session state."""

    def __init__(self, target=""):
        self.proc = None
        self.state = None

    async def _read(self, seconds):
        try:
            async with asyncio.timeout(seconds):
                while line := await self.proc.stdout.readline():
                    if os.environ.get("VISION_E2E_OUT") and line.strip() in (
                        b"VISION_BOOT",
                        b"VISION_DISPLAY",
                        b"VISION_STOPPED",
                    ):
                        print("VM phase", line.strip().decode(), flush=True)
                    if line.startswith(b"VISION_JSON "):
                        data = json.loads(line[12:])
                        if not isinstance(data, dict) or "error" in data:
                            raise Problem(
                                "The NOCA guest rejected the request. No automatic retry."
                            )
                        return data
                    if b"VISION_STOPPED" in line:
                        break
        except (TimeoutError, ValueError, OSError):
            raise Problem(
                "The VM stopped responding. Check available memory and try a fresh desktop."
            ) from None
        raise Problem("The NOCA desktop exited. Check free memory or reinstall VISION.")

    async def start(self):
        args = boot_command()
        try:
            self.proc = await asyncio.create_subprocess_exec(
                *args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=None if os.environ.get("VISION_E2E_OUT") else asyncio.subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                limit=MAX_FRAME,
                cwd=BUNDLE,
            )
        except OSError:
            raise Problem(
                "Windows could not launch the bundled VM. Check the installation."
            ) from None
        if (await self._read(240)).get("ready") is not True:
            raise Problem("NOCA failed to initialize.")

    async def _exchange(self, message):
        try:
            self.proc.stdin.write(json.dumps(message).encode() + b"\n")
            await self.proc.stdin.drain()
        except OSError:
            raise Problem("The VM disconnected. Check task state before retrying.") from None
        return await self._read(65)

    async def observe(self):
        data = await self._exchange({"operation": "view"})
        image = data["screenshot"]
        raw = base64.b64decode(image, validate=True)
        if (
            not raw.startswith(b"\x89PNG\r\n\x1a\n")
            or len(raw) < 24
            or struct.unpack(">II", raw[16:24]) != (1024, 720)
        ):
            raise Problem("NOCA returned an invalid VM image.")
        self.state = data["state_id"]
        if not self.state:
            raise Problem("NOCA did not return a screen identifier.")
        return Observation(
            "Isolated offline Debian desktop, 1024 by 720. Mousepad editor, calculator and file manager available. Changes disappear at task end.",
            [],
            "data:image/png;base64," + image,
            1024,
            720,
        )

    async def execute(self, action, observed):
        if not self.state:
            raise Problem("Observe the VM before sending another action.")
        state, self.state = self.state, None
        reply = await self._exchange(
            {
                "operation": "send",
                "body": {"state_id": state, "actions": [action.model_dump(exclude_defaults=True)]},
            }
        )
        check_dispatch(reply)
        await asyncio.sleep(0.4)

    async def close(self, status):
        if self.proc:
            if self.proc.returncode is None:
                try:
                    self.proc.kill()
                except ProcessLookupError:
                    pass
            await self.proc.communicate()
            self.proc = None
