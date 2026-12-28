"""Contract tests for VISION's in-process VM manager and paired command surface."""

import asyncio
import base64
import json
import struct
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from vision import vm
from vision.actions import Observation, command
from vision.phone import phone_app, phone_task
from vision.providers import Problem, Route, Router
from vision.tasks import TARGETS, Queue, Request


def test_boot_is_diskless_and_offline(monkeypatch):
    monkeypatch.setattr(vm, "installed", lambda: True)
    monkeypatch.setattr(vm, "emulator", lambda: "qemu")
    args = vm.boot_command()
    assert args[args.index("-nic") + 1] == "none"
    assert args[args.index("-serial") + 1] == "stdio"
    assert args[args.index("-monitor") + 1] == "none"
    assert not {"-netdev", "-drive", "-fsdev", "-virtfs", "-vnc", "-chardev"}.intersection(args)


async def test_guest_frames_and_action_binding():
    image = base64.b64encode(
        b"\x89PNG\r\n\x1a\n" + b"\0" * 8 + struct.pack(">II", 1024, 720)
    ).decode()
    guest = vm.VirtualDesktop()
    frames = [
        {"ready": True},
        {"state_id": "one", "screenshot": image},
        {
            "status_code": 200,
            "body": {
                "ok": True,
                "data": {"results": [{"dispatched": True, "execution": {"status": "dispatched"}}]},
            },
        },
    ]
    stream = asyncio.StreamReader()
    stream.feed_data(b"VISION_DISPLAY\n")
    for row in frames:
        stream.feed_data(b"VISION_JSON " + json.dumps(row).encode() + b"\n")
    stream.feed_eof()
    guest.reader = stream
    guest.writer = Mock()
    guest.writer.drain = AsyncMock()
    assert (await guest._read(1))["ready"]
    view = await guest.observe()
    click = command('point "120,40"', view)
    await guest.execute(click, view)
    sent = json.loads(guest.writer.write.call_args.args[0])
    assert sent["body"]["state_id"] == "one"
    assert sent["body"]["actions"][0]["target"]["point"]["x"] == 120
    with pytest.raises(Problem):
        await guest.execute(click, view)
    assert guest.writer.write.call_count == 2
    with pytest.raises(Problem):
        await guest._read(1)


async def test_phone_vm_uses_pc_approval_without_a_target(tmp_path, monkeypatch):
    monkeypatch.setattr("vision.tasks.installed", lambda: True)
    guest = AsyncMock()
    guest.observe.return_value = Observation("editor", [], "data:image/png;base64,ABCD", 1024, 720)
    monkeypatch.setitem(TARGETS, "vm", lambda _: guest)
    route = Route("gemini", "fixture", "fake-credential", False)
    router = Router(None, {"gemini": route})
    router.complete = AsyncMock(side_effect=['point "500,410"', 'done "success"'])
    queue = Queue(router, tmp_path / "test.sqlite")
    app = phone_app(queue, "local")
    try:
        assert phone_task("/vm test").mode == "vm"
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            assert (await client.post("/v1/ultron/vm", json={"prompt": "edit"})).status_code == 401
            client.headers["X-Ultron-Phone"] = "local"
            response = await client.post(
                "/v1/ultron/vm", json={"prompt": "edit", "paid_limit": 20, "target": "host"}
            )
            assert response.json() == {"queued": True}
            await asyncio.sleep(0.05)
            job = queue.history()[0]
            assert job["source"] == "Android" and job["mode"] == "vm" and job["target"] == ""
            assert not job["paid_limit"] and job["state"] == "approval"
            guest.execute.assert_not_awaited()
            uid = job["id"]
            ticket = job["approval"]["ticket"]
            assert (await client.post(f"/api/tasks/{uid}/approve/{ticket}")).status_code == 404
            queue.approve(uid, ticket)
            await queue.active[uid]
            guest.execute.assert_awaited_once()
            guest.close.assert_awaited_once_with("succeeded")
            assert queue.history()[0]["final_view"]
            assert b"base64" not in (tmp_path / "test.sqlite").read_bytes()
            queue.clear()
            assert not queue.final_views
    finally:
        await queue.shutdown()


async def test_vm_blocks_metered_and_text_only_routes(tmp_path, monkeypatch):
    monkeypatch.setattr("vision.tasks.installed", lambda: True)
    queue = Queue(
        Router(None, {"deepseek": Route("deepseek", "text", "secret-key", True)}), tmp_path / "jobs"
    )
    try:
        with pytest.raises(Problem, match="image"):
            queue.submit(Request(mode="vm", prompt="read", paid_limit=5))
        with pytest.raises(Problem, match="target"):
            queue.submit(Request(mode="vm", prompt="read", target="PC"))
    finally:
        await queue.shutdown()


@pytest.mark.parametrize("valid", [True, False])
async def test_windows_serial_channel_verifies_boot_and_closes_listener(monkeypatch, valid):
    from types import SimpleNamespace

    monkeypatch.setattr(vm, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(vm, "installed", lambda: True)
    monkeypatch.setattr(vm, "emulator", lambda: "qemu")
    guest = vm.VirtualDesktop()
    peer = {}

    async def launch(args, *, pipes):
        assert not pipes
        spec = args[args.index("-chardev") + 1]
        assert "host=127.0.0.1" in spec and "server=off" in spec
        assert args[args.index("-nic") + 1] == "none"
        port = int(spec.split("port=")[1].split(",")[0])
        nonce = args[-1].split("vision.nonce=")[-1]
        assert len(nonce) == 48
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        peer.update(port=port, reader=reader, writer=writer)
        msg = {"ready": True, "nonce": nonce if valid else "different"}
        writer.write(b"VISION_JSON " + json.dumps(msg).encode() + b"\n")
        await writer.drain()

    monkeypatch.setattr(guest, "_launch", launch)
    try:
        if valid:
            await guest.start()
        else:
            with pytest.raises(Problem, match="initialize"):
                await guest.start()
        with pytest.raises(OSError):
            await asyncio.open_connection("127.0.0.1", peer["port"])
    finally:
        await guest.close("finished")
        if "writer" in peer:
            assert await asyncio.wait_for(peer["reader"].read(), timeout=3) == b""
            peer["writer"].close()
            await peer["writer"].wait_closed()
