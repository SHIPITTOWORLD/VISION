"""NOCA Lite transport. Model output can never select the CLI, path or sandbox."""

import asyncio
import json
import re
import subprocess

from .actions import Observation
from .noca_setup import cli, environment
from .providers import Problem


class Remote:
    def __init__(self, target):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", target):
            raise Problem("Enter a valid NOCA Lite sandbox name.")
        self.target = target
        self.started = False

    async def call(self, *args):
        proc = await asyncio.create_subprocess_exec(
            *cli(),
            "--output",
            "json",
            "task",
            *args,
            env=environment(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            stdin=asyncio.subprocess.DEVNULL,
        )
        try:
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=100)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if proc.returncode:
            raise Problem("NOCA failed. Check the Lite session and target before retrying.")
        data = json.loads(stdout)
        if "ok" in data and "command" in data:
            if not data["ok"]:
                raise Problem("NOCA rejected the request.")
            return data["data"]
        return data

    async def start(self):
        await self.call("session", "start", self.target)
        self.started = True

    async def observe(self):
        view = await self.call("view", self.target)
        self.state = view["state_id"]
        if not self.state or not view["screenshot"]:
            raise Problem("NOCA returned no usable observation.")
        w, h = view["width"], view["height"]
        return Observation(
            f"Desktop {w} by {h} pixels", [], "data:image/png;base64," + view["screenshot"], w, h
        )

    async def execute(self, action, observed):
        body = {"state_id": self.state, "actions": [action.model_dump(exclude_defaults=True)]}
        result = await self.call(
            "send",
            self.target,
            "--service",
            "computer",
            "--method",
            "POST",
            "--path",
            "/actions",
            "--json",
            json.dumps(body),
        )
        reply = result.get("body") or {}
        if result.get("status_code") != 200 or reply.get("ok") is not True:
            raise Problem("NOCA rejected the action. Check the current target state.")
        item = reply["data"]["results"][0]
        if (
            item.get("error")
            or not item["dispatched"]
            or item["execution"]["status"] != "dispatched"
        ):
            raise Problem("NOCA could not confirm the action. Inspect the desktop before retrying.")

    async def close(self, status):
        if self.started:
            await self.call("session", "terminate", self.target, "--status", status)
