import asyncio
import json
import time
from email.utils import formatdate

import httpx
import pytest

from vision.providers import (
    SERVICES,
    Budget,
    Problem,
    Router,
    Setup,
    Vault,
    build_routes,
    retry_seconds,
)


def routes(*providers):
    config = Setup(
        providers={
            name: {"model": SERVICES[name].model, "key": f"test-credential-{name}"}
            for name in providers
        }
    )
    return build_routes(config, {})


def success(text):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


async def test_fallback_prioritizes_unmetered_and_avoids_cooling_route():
    calls = []

    def handler(req):
        calls.append(req.url.host)
        if "googleapis" in req.url.host:
            return httpx.Response(429, headers={"Retry-After": "45"})
        assert req.headers["authorization"] == "Bearer test-credential-nvidia"
        assert "test-credential" not in req.content.decode()
        return success("NVIDIA answer")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = Router(client, routes("openai", "gemini", "nvidia"))
        budget = Budget(5)
        for _ in range(2):
            assert (
                await router.complete("sys", "job", budget, lambda *args: None) == "NVIDIA answer"
            )
        assert budget.paid_calls == 0
        assert calls == [
            "generativelanguage.googleapis.com",
            "integrate.api.nvidia.com",
            "integrate.api.nvidia.com",
        ]
        assert router.routes["gemini"].until >= time.time() + 44


async def test_all_limited_waits_then_recovers_and_never_touches_paid():
    calls = []
    events = []

    def handler(req):
        calls.append(req.url.host)
        return (
            httpx.Response(429, headers={"retry-after": "1"})
            if len(calls) == 1
            else success("resumed")
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = Router(client, routes("gemini", "openai"))
        result = await router.complete("sys", "job", Budget(), lambda *e: events.append(e))
        assert result == "resumed"
        assert any(ev[0] == "waiting" for ev in events)
        assert calls == ["generativelanguage.googleapis.com"] * 2


async def test_cancellation_interrupts_long_wait():
    waiting = asyncio.Event()

    def observe(state, *args):
        if state == "waiting":
            waiting.set()

    transport = httpx.MockTransport(lambda _: httpx.Response(429, headers={"retry-after": "86400"}))
    async with httpx.AsyncClient(transport=transport) as client:
        router = Router(client, routes("nvidia"))
        task = asyncio.create_task(router.complete("sys", "job", Budget(), observe))
        await asyncio.wait_for(waiting.wait(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


@pytest.mark.parametrize("code", [401, 402, 403, 404, 429])
async def test_bad_credential_or_hard_quota_blocked_and_no_error_echo(code):
    events = []

    def reject(req):
        return httpx.Response(code, text="insufficient_quota " + req.headers["authorization"])

    async with httpx.AsyncClient(transport=httpx.MockTransport(reject)) as client:
        router = Router(client, routes("gemini", "openai"))
        with pytest.raises(Problem):
            await router.complete("", "", Budget(), lambda *e: events.append(e))
        assert router.routes["gemini"].blocked
        assert not router.routes["openai"].calls
        assert "test-credential" not in repr(events)


async def test_paid_cap_charges_attempts_and_xai_image_shape():
    def handler(req):
        data = json.loads(req.content)
        assert req.url.path == "/v1/responses"
        assert data["input"][0]["content"][1]["image_url"] == "demo"
        return httpx.Response(
            200, json={"output": [{"content": [{"type": "output_text", "text": "read"}]}]}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = Router(client, routes("xai", "openai"))
        budget = Budget(1)
        assert await router.complete("s", "p", budget, lambda *args: None, "demo") == "read"
        with pytest.raises(Problem):
            await router.complete("s", "p", budget, lambda *args: None)
        assert budget.paid_calls == 1 and router.routes["openai"].calls == 0


async def test_paid_opt_in_and_transient_fallback():
    def handler(req):
        if "nvidia" in req.url.host:
            raise httpx.ReadTimeout("timeout")
        assert req.url.host == "api.openai.com"
        return success("fallback")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = Router(client, routes("nvidia", "openai"))
        budget = Budget(1)
        assert await router.complete("s", "p", budget, lambda *args: None) == "fallback"
        assert budget.paid_calls == 1


def test_http_date_and_invalid_retry_hints():
    assert 29 <= retry_seconds(formatdate(time.time() + 30, usegmt=True), 1) <= 31
    assert retry_seconds("bad", 2) == 40
    assert retry_seconds(None, 100) == 900


def test_vault_roundtrip_no_plaintext_fallback():
    class Memory:
        raw = None

        def set_password(self, s, u, raw):
            self.raw = raw

        def get_password(self, s, u):
            return self.raw

        def delete_password(self, s, u):
            self.raw = None

    vault = Vault.__new__(Vault)
    vault.backend = Memory()
    vault.saved = False
    form = Setup(providers={"gemini": {"key": "fake-key-000", "model": "flash"}}, remember=True)
    vault.store(form)
    assert vault.load() == form
    vault.store(None)
    assert not vault.load()
    vault.backend = None
    with pytest.raises(Problem):
        vault.store(form)


async def test_local_fallback_has_no_authorization_header(monkeypatch):
    def cloud(req):
        return httpx.Response(429)

    local_requests = []

    def local(req):
        local_requests.append(req)
        return httpx.Response(200, json={"message": {"content": "offline"}})

    original = httpx.AsyncClient
    async with original(transport=httpx.MockTransport(cloud)) as client:

        def isolated(**kwargs):
            assert kwargs["trust_env"] is False
            return original(transport=httpx.MockTransport(local), **kwargs)

        monkeypatch.setattr(httpx, "AsyncClient", isolated)
        setup = Setup(
            providers={
                "gemini": {"key": "example-test-credential", "model": "flash"},
                "xai": {"key": "another-test-credential", "model": "grok"},
            },
            ollama="qwen3.5:2b",
        )
        router = Router(client, build_routes(setup, {}))
        budget = Budget(1)
        assert await router.complete("sys", "test", budget, lambda *e: None) == "offline"
        assert budget.paid_calls == 0 and router.routes["xai"].calls == 0
        assert str(local_requests[0].url) == "http://127.0.0.1:11434/api/chat"
        assert "authorization" not in local_requests[0].headers


def manual(base="https://example.org/api/v1/", key="example-custom-key"):
    return Setup(
        providers={"custom": {"model": "model:v2", "endpoint": base, "key": key, "metered": True}}
    )


async def test_manual_route_and_deepseek_limit():
    endpoints = []

    def handler(request):
        endpoints.append(str(request.url))
        if "deepseek" in request.url.host:
            assert json.loads(request.content)["thinking"]["type"] == "disabled"
            return httpx.Response(429)
        assert request.headers["authorization"] == "Bearer example-custom-key"
        return success("done")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = Router(client, routes("deepseek") | build_routes(manual(), {}))
        with pytest.raises(Problem):
            await router.complete("test", "test", Budget(), lambda *_: None)
        assert await router.complete("test", "test", Budget(2), lambda *_: None) == "done"
        assert endpoints == [
            "https://api.deepseek.com/v1/chat/completions",
            "https://example.org/api/v1/chat/completions",
        ]
        with pytest.raises(Problem):
            await Router(client, routes("deepseek")).complete(
                "test", "test", Budget(1), lambda *_: None, "image"
            )
        assert len(endpoints) == 2


@pytest.mark.parametrize(
    "url",
    [
        "http://insecure",
        "https://user@wrong.example",
        "https://api.example/?key=bad",
        "https://host:99999",
        "https://host/api/chat/completions",
        "https://a/b/../api",
    ],
)
def test_invalid_manual_destination(url):
    with pytest.raises(Problem):
        build_routes(manual(url), {})


def test_saved_key_is_bound_to_base_url():
    old = build_routes(manual(), {})
    assert build_routes(manual(key=None), old)["custom"].key == old["custom"].key
    for key in (None, old["custom"].key):
        with pytest.raises(Problem):
            build_routes(manual("https://different.example", key), old)
    with pytest.raises(Problem):
        build_routes(manual(key="test-credential-gemini"), routes("gemini"))
