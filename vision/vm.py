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


class LiveDesktop:
    """Desktop-only, in-memory guest. One controller owns the serial stream at a time."""

    def __init__(self):
        self.lock = asyncio.Lock()
        self.guest = self.view = self.boot = None
        self.session = self.frame = self.issue = ""
        self.phase = "off"

    def status(self):
        return dict(
            session=self.session,
            frame=self.frame,
            issue=self.issue,
            phase=self.phase,
            busy=self.lock.locked(),
        )

    def launch(self):
        if self.phase != "off":
            raise Problem("A live desktop is already open.")
        if not installed():
            raise Problem("The bundled NOCA desktop is missing.")
        self.phase = "starting"
        self.session = secrets.token_hex(12)
        self.issue = ""
        self.guest = VirtualDesktop()
        self.boot = asyncio.create_task(self._boot())

    async def _boot(self):
        async with self.lock:
            try:
                await self.guest.start()
                await self.observe()
                self.phase = "ready"
            except Exception:
                self.issue = "Could not boot NOCA. Check available memory and try again."
                await self._discard()

    async def _discard(self):
        guest, self.guest = self.guest, None
        self.session = self.frame = ""
        self.view = None
        if guest:
            await guest.close("interrupted")
        self.phase = "off"

    async def shutdown(self):
        if self.boot and not self.boot.done():
            self.boot.cancel()
            await asyncio.gather(self.boot, return_exceptions=True)
        async with self.lock:
            await self._discard()

    async def start(self):
        if self.phase != "ready":
            raise Problem("Wait until your live desktop is ready.")

    async def observe(self):
        if not self.guest:
            raise Problem("No live desktop.")
        self.frame = ""
        self.view = await self.guest.observe()
        self.view.text = (
            self.view.text.split("Changes disappear")[0]
            + "Live session. Changes persist until closed."
        )
        self.frame = secrets.token_hex(12)
        return self.view

    async def execute(self, action, observed):
        self.frame = ""
        await self.guest.execute(action, observed)

    async def close(self, status):
        # Pilot returned control. A stop during serial I/O must never cause a
        # stale response to be consumed as the next command's acknowledgement.
        if self.guest and not self.frame:
            await self._discard()
            self.issue = "The guest stopped during input. Start a fresh desktop."

    async def manual(self, session, frame, raw):
        from .actions import command

        if self.lock.locked() or self.phase != "ready":
            raise Problem("Wait for VISION to return control.")
        async with self.lock:
            if not session or session != self.session or not frame or frame != self.frame:
                raise Problem("The desktop changed. Refresh it before sending input.")
            if raw:
                action = command(raw, self.view)
                if isinstance(action, str):
                    raise Problem("Choose a mouse or keyboard action.")
            try:
                if raw:
                    await self.execute(action, self.view)
                await self.observe()
            except BaseException:
                await self._discard()
                raise
