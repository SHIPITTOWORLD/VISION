"""Explicit integration test. Requires the VM bundle and QEMU, no API accounts."""

import asyncio
import base64
import json
import secrets
import socket

import httpx
import uvicorn

from vision.phone import phone_app
from vision.providers import Route, Router
from vision.tasks import Queue
from vision.vm import installed


async def test_phone_to_local_vm(tmp_path):
    assert installed()
    token = secrets.token_urlsafe()
    calls = []
    screenshots = []
    commands = iter(['point "440,300"', 'type "From my phone"', 'done "Typed"'])

    def inference(req):
        calls.append(req.url.host)
        image = json.loads(req.content)["messages"][-1]["content"][-1]["image_url"]["url"]
        screenshots.append(base64.b64decode(image.split(",", 1)[1], validate=True))
        if len(calls) == 1:
            assert req.headers["authorization"] == "Bearer fixture-gemini"
            return httpx.Response(429, headers={"Retry-After": "300"})
        assert req.headers["authorization"] == "Bearer fixture-nvidia"
        return httpx.Response(200, json={"choices": [{"message": {"content": next(commands)}}]})

    routes = {k: Route(k, "test", "fixture-" + k, False) for k in ("gemini", "nvidia")}
    async with httpx.AsyncClient(transport=httpx.MockTransport(inference)) as model:
        queue = Queue(Router(model, routes), tmp_path / "history.db")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}"
            app = phone_app(queue, token)
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
            run = asyncio.create_task(server.serve(sockets=[sock]))
            try:
                async with asyncio.timeout(10):
                    while not server.started:  # noqa: ASYNC110
                        await asyncio.sleep(0.1)
                async with httpx.AsyncClient(base_url=url, trust_env=False) as phone:
                    phone.headers.update({"Origin": "https://tauri.localhost"})
                    data = {"prompt": "Type From my phone into the editor"}
                    assert (await phone.post("/v1/ultron/vm", json=data)).status_code == 401
                    phone.headers.update({"X-Ultron-Phone": token})
                    reply = await phone.post("/v1/ultron/vm", json=data)
                    assert reply.json()["queued"]
                    uid = queue.history()[0]["id"]
                    print("Authenticated phone request queued. Waiting for VM.", flush=True)
                    async with asyncio.timeout(340):
                        previous = None
                        while uid in queue.active:
                            job = queue.history()[0]
                            approval = job.get("approval", {})
                            ticket = approval.get("ticket")
                            if ticket and ticket != previous:
                                path = f"/api/tasks/{uid}/approve/{ticket}"
                                assert (await phone.post(path)).status_code == 404
                                assert job["source"] == "Android" and approval["image"]
                                print("Desktop approval", approval["description"], flush=True)
                                assert previous is None, "Task approval requested twice"
                                previous = ticket
                                queue.approve(uid, ticket, scope="task")
                            await asyncio.sleep(0.2)
                job = queue.history()[0]
                assert previous and job["approval_mode"] == "task"
                assert job["result"] == "Typed", job["events"][:3]
                assert job["steps"] == 2 and job["paid_calls"] == 0 and job["final_view"]
                assert len(calls) == 4 and calls[0] != calls[1] and calls[1:] == [calls[1]] * 3
                assert screenshots[0] == screenshots[1] and screenshots[2] != screenshots[3]
                (tmp_path / "phone-result.png").write_bytes(screenshots[-1])
                print("Passed simulated rate limit and real VM input", calls, flush=True)
            finally:
                server.should_exit = True
                await run
                await queue.shutdown()
