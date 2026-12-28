"""Inside the guest. Only two operations travel over a private emulated serial port."""

import asyncio
import base64
import json
import os
import secrets
import struct
import sys
from pathlib import Path

import httpx
from computer_controller.main import app


def emit(body):
    print("VISION_JSON " + json.dumps(body, separators=(",", ":")), flush=True)


async def serve():
    token = secrets.token_urlsafe(32)
    path = Path(os.environ["XDG_RUNTIME_DIR"]) / "controller"
    path.write_text(token + "\tcomputer.observe.visual,computer.act.visual\n")
    os.environ["NOCA_SERVICE_AUTH_TOKEN_FILE"] = str(path)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://guest",
            headers={"authorization": "Bearer " + token},
        ) as client,
    ):
        args = Path("/proc/cmdline").read_text().split()
        nonce = next((a.partition("=")[2] for a in args if a.startswith("vision.nonce=")), "")
        emit({"ready": True, "nonce": nonce})
        while raw := await asyncio.to_thread(sys.stdin.buffer.readline, 16384):
            try:
                request = json.loads(raw)
                if request["operation"] == "view":
                    response = await client.get("/screenshot/?deadline_ms=30000")
                    envelope = response.json()
                    if not envelope.get("ok"):
                        emit({"error": envelope.get("error", {}).get("code", "capture")})
                        continue
                    state = envelope["data"]["state"]
                    image = state["image"]
                    if image["disposition"] == "artifact":
                        artifact = await client.get("/artifacts/" + image["artifact_id"])
                        artifact.raise_for_status()
                        encoded = base64.b64encode(artifact.content).decode()
                    else:
                        encoded = image["base64"]
                    width, height = struct.unpack(">II", base64.b64decode(encoded[:32])[16:24])
                    emit(
                        {
                            "state_id": state["header"]["state_id"],
                            "screenshot": encoded,
                            "width": width,
                            "height": height,
                        }
                    )
                elif request["operation"] == "send":
                    body = request["body"]
                    actions = body["actions"]
                    if len(actions) != 1 or actions[0]["action"] not in {
                        "click",
                        "key_press",
                        "type_text",
                    }:
                        raise ValueError
                    response = await client.post("/actions", json={**body, "deadline_ms": 30000})
                    data = response.json()
                    if data.get("ok"):
                        data = {"ok": True, "data": {"results": data["data"]["results"]}}
                    emit({"status_code": response.status_code, "body": data})
                else:
                    raise ValueError
            except Exception as exc:
                emit({"error": type(exc).__name__})


if __name__ == "__main__":
    asyncio.run(serve())
