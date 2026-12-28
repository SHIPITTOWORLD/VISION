"""A separate, opt-in Tailscale Serve listener for the OpenUltron Android protocol."""

import asyncio
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
from contextlib import nullcontext, suppress
from pathlib import Path

import qrcode
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import ValidationError

from .providers import Problem
from .tasks import Request as Task


def phone_task(text):
    command, _, rest = text.strip().partition(" ")
    mode = command.lower().removeprefix("/")
    if command.lower() == "/vm":
        return Task(mode="vm", prompt=rest)
    if command.startswith("/") and mode in ("windows", "noca", "browser"):
        if mode == "windows":
            return Task(mode=mode, target="Desktop", prompt=rest)
        target, _, goal = rest.strip().partition(" ")
        return Task(mode=mode, target=target, prompt=goal)
    return Task(mode="ask", prompt=text)


def phone_app(queue, key):
    # This listener has no route to approve actions, retrieve provider keys or read PC history.
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    exchanges = {}
    active = set()

    @app.middleware("http")
    async def authorize(request: Request, call_next):
        incoming = request.headers.get("x-ultron-phone", "").encode()
        if not secrets.compare_digest(incoming, key.encode()):
            return JSONResponse({"error": "Pair this device first."}, 401)
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            if not size.isdecimal() or len(size) > 7 or int(size) > 512000:
                return JSONResponse({"error": "Text only. Shorten the request."}, 413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["https://tauri.localhost", "http://tauri.localhost"],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Ultron-Phone", "X-Ultron-Owner", "Authorization"],
    )

    @app.get("/v1/ultron/phone")
    async def linked():
        return {"linked": True, "service": "VISION"}

    @app.get("/v1/ultron/history")
    async def history(limit: int = 30):
        return {"entries": list(exchanges.values())[-max(1, min(limit, 100)) :]}

    @app.post("/v1/ultron/history")
    async def log(request: Request):
        data = await request.json()
        for item in data.get("entries", [])[:400]:
            if (
                isinstance(item, dict)
                and item.get("role") in ("user", "ultron")
                and isinstance(item.get("id"), str)
            ):
                exchanges[item["id"]] = item
        while len(exchanges) > 100:
            del exchanges[next(iter(exchanges))]
        return {"ok": True}

    @app.post("/v1/ultron/vm")
    async def virtual_desktop(request: Request):
        try:
            if len(active) >= 2:
                return {"queued": False}
            data = await request.json()
            task = Task(mode="vm", prompt=data["prompt"])
            uid = queue.submit(task, source="Android")
            active.add(uid)
            queue.active[uid].add_done_callback(lambda _: active.discard(uid))
            return {"queued": True}
        except (Problem, KeyError, TypeError, ValueError):
            return {"queued": False}

    @app.post("/v1/ultron/reply/stream", response_class=PlainTextResponse)
    async def reply(request: Request):
        try:
            data = await request.json()
            if data.get("image"):
                return "Paired VISION accepts text only. Use standalone mode for pictures."
            messages = data["messages"]
            last = messages[-1]
            if last["role"] != "user" or not isinstance(last["content"], str):
                raise ValueError
            task = phone_task(last["content"])
            if len(active) >= 2:
                return "Finish or stop a phone task on your PC first."
            uid = queue.submit(task, source="Android")
            active.add(uid)
            worker = queue.active[uid]
            worker.add_done_callback(lambda _: active.discard(uid))
            if task.mode != "ask":
                return "Task queued. Open VISION on your computer to review and approve each input."
            try:
                await asyncio.wait_for(asyncio.shield(worker), timeout=80)
            except TimeoutError:
                return "Still waiting for a provider. You can follow this task on the PC."
            if worker.cancelled():
                return "The PC stopped this task."
            job = next((job for job in queue.history() if job["id"] == uid), None)
            return (job and job["result"]) or "Check this task in the desktop queue."
        except Problem as exc:
            return str(exc)
        except (KeyError, ValueError, IndexError, TypeError, AttributeError, ValidationError):
            return (
                "Send a short text task. For a VM, use /noca followed by a sandbox name and a task."
            )

    return app


class PhoneServer(uvicorn.Server):
    def capture_signals(self):
        # Only the main console owns process signals.
        return nullcontext()


def tailscale():
    if sys.platform == "win32":
        path = (
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "Tailscale"
            / "tailscale.exe"
        )
        if path.is_file():
            return str(path)
    elif found := shutil.which("tailscale"):
        return found
    raise Problem("Install Tailscale and sign in on both devices first.")


async def status(*args):
    proc = await asyncio.create_subprocess_exec(
        tailscale(),
        *args,
        "--json",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        data, _ = await asyncio.wait_for(proc.communicate(), 8)
        if not proc.returncode:
            return json.loads(data or b"{}")
        raise Problem("Check Tailscale permissions and login.")
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


class Pairing:
    def __init__(self, queue):
        self.queue = queue
        self.lock = asyncio.Lock()
        self.proc = self.worker = self.server = self.sock = None
        self.key = self.host = ""

    @property
    def enabled(self):
        return bool(
            self.proc and self.proc.returncode is None and self.worker and not self.worker.done()
        )

    async def start(self):
        async with self.lock:
            if not self.enabled:
                await self._stop()
                try:
                    await self._open()
                except BaseException as exc:
                    await self._stop()
                    if isinstance(exc, (OSError, ValueError, AttributeError, TimeoutError)):
                        raise Problem(
                            "Check Tailscale login and HTTPS Serve permissions."
                        ) from None
                    raise
            qr = qrcode.QRCode(border=4, error_correction=qrcode.constants.ERROR_CORRECT_L)
            qr.add_data(f"ultron-link:{self.host}#{self.key}")
            qr.make(fit=True)
            return {"address": "https://" + self.host, "key": self.key, "qr": qr.get_matrix()}

    async def _open(self):
        info = await status("status")
        self.host = info.get("Self", {}).get("DNSName", "").lower().rstrip(".")
        if info.get("BackendState") != "Running" or not re.fullmatch(
            r"[a-z0-9.-]+\.ts\.net", self.host
        ):
            raise Problem("Turn on Tailscale and MagicDNS on this PC first.")
        current = await status("serve", "status")
        if current and any(current.values()):
            raise Problem(
                "An existing Tailscale Serve or Funnel configuration is active. It was left unchanged."
            )
        self.key = secrets.token_urlsafe(24)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{self.sock.getsockname()[1]}"
        self.server = PhoneServer(
            uvicorn.Config(
                phone_app(self.queue, self.key),
                log_config=None,
                access_log=False,
                proxy_headers=False,
                lifespan="off",
                timeout_graceful_shutdown=2,
            )
        )
        self.worker = asyncio.create_task(self.server.serve(sockets=[self.sock]))
        self.proc = await asyncio.create_subprocess_exec(
            tailscale(),
            "serve",
            "--https=443",
            url,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            stdin=asyncio.subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        # Foreground Serve is scoped to this process. No persistent config or Funnel.
        for _ in range(12):
            await asyncio.sleep(0.5)
            if not self.enabled:
                break
            if self.server.started and url in json.dumps(await status("serve", "status")):
                return
        raise Problem("Enable HTTPS and Serve in your Tailscale admin console, then try again.")

    async def stop(self):
        async with self.lock:
            await self._stop()

    async def _stop(self):
        if self.proc and self.proc.returncode is None:
            with suppress(ProcessLookupError):
                self.proc.terminate()
            try:
                await asyncio.wait_for(self.proc.wait(), 3)
            except TimeoutError:
                self.proc.kill()
                await self.proc.wait()
        if self.worker:
            self.server.should_exit = True
            await asyncio.gather(self.worker, return_exceptions=True)
        if self.sock:
            self.sock.close()
        self.proc = self.worker = self.server = self.sock = None
        self.key = self.host = ""
