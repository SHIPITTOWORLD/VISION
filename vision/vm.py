"""A disposable Debian desktop with the NOCA computer controller on a private serial bus."""

import asyncio
import base64
import json
import os
import secrets
import shutil
import socket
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


def boot_command(port=None, nonce=""):
    if not installed():
        raise Problem(
            "The bundled NOCA desktop is missing. Install the full Windows build or configure VISION_VM_DIR."
        )
    serial = ["-serial", "stdio"]
    if port is not None:
        # QEMU's Win32 stdio backend can block with redirected pipes and no console.
        # The emulator connects to one ephemeral listener. No guest networking.
        serial = [
            "-chardev",
            f"socket,id=guest,host=127.0.0.1,port={port},server=off",
            "-serial",
            "chardev:guest",
        ]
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
        *serial,
        "-kernel",
        str(BUNDLE / "kernel"),
        "-initrd",
        str(BUNDLE / "desktop.zst"),
        "-append",
        "console=ttyS0,115200n8 rdinit=/init quiet loglevel=3 panic=1 mitigations=auto"
        + (f" vision.nonce={nonce}" if nonce else ""),
    ]


class VirtualDesktop:
    """One VM per task. No guest network, mounted host paths or shared session state."""

    def __init__(self, target=""):
        self.proc = None
        self.state = None
        self.reader = None
        self.writer = None

    async def _read(self, seconds):
        try:
            async with asyncio.timeout(seconds):
                while line := await self.reader.readline():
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

    async def _launch(self, args, *, pipes):
        self.proc = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.PIPE if pipes else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE if pipes else asyncio.subprocess.DEVNULL,
            stderr=None if os.environ.get("VISION_E2E_OUT") else asyncio.subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            limit=MAX_FRAME,
            cwd=BUNDLE,
        )

    async def _connect(self, nonce):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            listener.setblocking(False)
            args = boot_command(listener.getsockname()[1], nonce)
            await self._launch(args, pipes=False)
            async with asyncio.timeout(45):
                conn, _ = await asyncio.get_running_loop().sock_accept(listener)
        try:
            self.reader, self.writer = await asyncio.open_connection(sock=conn, limit=MAX_FRAME)
        except BaseException:
            conn.close()
            raise

    async def start(self):
        nonce = secrets.token_hex(24) if sys.platform == "win32" else ""
        try:
            if nonce:
                await self._connect(nonce)
            else:
                await self._launch(boot_command(), pipes=True)
                self.reader, self.writer = self.proc.stdout, self.proc.stdin
        except OSError:
            raise Problem(
                "Could not launch the bundled VM. Check the installation and available memory."
            ) from None
        hello = await self._read(240)
        if hello.get("ready") is not True or (nonce and hello.get("nonce") != nonce):
            raise Problem("NOCA failed to initialize. Restart the task in a fresh desktop.")

    async def _exchange(self, message):
        try:
            self.writer.write(json.dumps(message).encode() + b"\n")
            await self.writer.drain()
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
        if self.writer:
            self.writer.close()
            self.writer = None
        if self.proc:
            if self.proc.returncode is None:
                try:
                    self.proc.kill()
                except ProcessLookupError:
                    pass
            await self.proc.communicate()
            self.proc = None
