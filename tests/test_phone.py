import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from vision.phone import Pairing, phone_task
from vision.providers import Problem, Route, Router
from vision.tasks import Queue


def test_android_command_scope():
    assert phone_task("/windows open calculator").target == "Desktop"
    assert phone_task("/noca my-lite read window").target == "my-lite"
    assert phone_task("/browser https://example.org read page").mode == "browser"
    assert phone_task("/approve ticket").mode == "ask"
    assert phone_task("tell me something").paid_limit == 0


async def test_live_paired_port_only_exposes_phone_api(tmp_path, monkeypatch):
    def answer(req):
        assert req.headers["authorization"] == "Bearer dummy-vision-test"
        assert b"answer this" in req.content
        return httpx.Response(200, json={"choices": [{"message": {"content": "phone reply"}}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
        queue = Queue(
            Router(client, {"nvidia": Route("nvidia", "model", "dummy-vision-test", False)}),
            tmp_path / "tasks.sqlite3",
        )
        phone = Pairing(queue)
        exe = tmp_path / "tailscale"
        exe.write_text("""#!/bin/sh
case "$1 $2" in
'status --json') echo '{"Self":{"DNSName":"my-pc.example.ts.net."},"BackendState":"Running"}' ;;
'serve status') if [ -f "$0.url" ]; then cat "$0.url"; else echo '{}'; fi ;;
'serve --https=443') printf '{"url":"%s"}' "$3" > "$0.url"; exec sleep 90 ;;
*) exit 2 ;;
esac
""")
        exe.chmod(0o755)
        monkeypatch.setattr("vision.phone.tailscale", lambda: str(exe))
        try:
            invite = await phone.start()
            assert invite["address"] == "https://my-pc.example.ts.net"
            assert len(invite["qr"]) > 20
            assert (await phone.start())["key"] == invite["key"]
            url = json.loads((tmp_path / "tailscale.url").read_text())["url"]
            async with httpx.AsyncClient(base_url=url, trust_env=False) as peer:
                assert (await peer.get("/v1/ultron/phone")).status_code == 401
                check = await peer.options(
                    "/v1/ultron/phone",
                    headers={
                        "Origin": "https://tauri.localhost",
                        "Access-Control-Request-Method": "GET",
                        "Access-Control-Request-Headers": "X-Ultron-Phone",
                    },
                )
                assert check.status_code == 200
                peer.headers["X-Ultron-Phone"] = invite["key"]
                assert (await peer.get("/v1/ultron/phone")).is_success
                for url in ("/api/state", "/api/providers", "/v1/ultron/phone/keys", "/"):
                    assert (await peer.get(url)).status_code == 404
                result = await peer.post(
                    "/v1/ultron/reply/stream",
                    json={"messages": [{"role": "user", "content": "answer this"}]},
                )
                assert result.text == "phone reply"
                assert queue.history()[0]["source"] == "Android"
                assert not (await peer.get("/v1/ultron/history")).json()["entries"]
                data = {"entries": [{"id": "123", "ts": 1, "role": "user", "text": "hello"}]}
                await peer.post("/v1/ultron/history", json=data)
                assert (await peer.get("/v1/ultron/history")).json() == data
        finally:
            await asyncio.wait_for(phone.stop(), 5)
            await queue.shutdown()
        assert not phone.enabled and not phone.key


async def test_pairing_leaves_existing_serve_untouched(monkeypatch):
    monkeypatch.setattr(
        "vision.phone.status",
        AsyncMock(
            side_effect=[
                {"Self": {"DNSName": "pc.example.ts.net"}, "BackendState": "Running"},
                {"TCP": {"443": {}}},
            ]
        ),
    )
    phone = Pairing(None)
    with pytest.raises(Problem, match="left unchanged"):
        await phone.start()
    assert not phone.enabled and not phone.key
