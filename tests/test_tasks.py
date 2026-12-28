import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from vision import tasks
from vision.actions import Observation, command
from vision.browser import Browser, public_origin
from vision.providers import Problem, Route, Router
from vision.remote import Remote
from vision.tasks import Queue, Request


@pytest.mark.parametrize(
    "line",
    [
        "open calculator",
        "press ctrl+r",
        "click #1\nclick #2",
        'type "a"\npress enter',
        "click #0",
        "click #4",
        'point "10,10"',
        'type ""',
        "click #1 right",
    ],
)
def test_reject_unsafe_or_unsupported_pilot_commands(line):
    with pytest.raises(Problem):
        command(line, Observation("test", ["One", "Two"]))


@pytest.mark.parametrize(
    "url",
    [
        "file:///home",
        "https://127.0.0.1/",
        "http://test.com",
        "https://user:password@site.com",
        "https://[::1]/",
    ],
)
async def test_browser_url_policy(url):
    assert await public_origin(url) is None


async def test_noca_uses_screenshot_state_id_and_checks_inner_result():
    remote = Remote("lite-demo")
    remote.call = AsyncMock(
        side_effect=[
            {},
            {"state_id": "s1", "screenshot": "abcd", "width": 100, "height": 200},
            {
                "status_code": 200,
                "body": {
                    "ok": True,
                    "data": {
                        "results": [{"dispatched": True, "execution": {"status": "dispatched"}}]
                    },
                },
            },
            {"status_code": 409, "body": {"ok": False}},
            {},
        ]
    )
    await remote.start()
    obs = await remote.observe()
    with pytest.raises(Problem):
        command('point "100,1"', obs)
    action = command('point "50,100"', obs)
    await remote.execute(action, obs)
    forwarded = json.loads(remote.call.call_args.args[-1])
    assert forwarded["state_id"] == "s1"
    assert forwarded["actions"][0]["target"]["point"]["space"] == "capture_px"
    with pytest.raises(Problem):
        await remote.execute(action, obs)
    await remote.close("failed")
    remote.call.assert_called_with("session", "terminate", "lite-demo", "--status", "failed")


async def until(queue, state):
    async with asyncio.timeout(30):
        while True:
            job = queue.history()[0]
            if job["state"] == state:
                return job
            if job["state"] == "failed":
                pytest.fail(str(job["events"]))
            await asyncio.sleep(0.02)


def fake_router(handler):
    return Router(
        httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        {
            "gemini": Route("gemini", "flash", "dummy-gemini", False),
            "nvidia": Route("nvidia", "model", "dummy-nvidia", False),
        },
    )


async def test_approval_is_single_use_and_provider_switch_does_not_replay(tmp_path, monkeypatch):
    executions = []

    class Screen:
        def __init__(self, name):
            pass

        async def start(self):
            pass

        async def observe(self):
            return Observation("page", ["Test button"])

        async def execute(self, action, obs):
            executions.append(action)

        async def close(self, status):
            pass

    monkeypatch.setitem(tasks.TARGETS, "browser", Screen)
    calls = []

    def handler(req):
        calls.append(req.url.host)
        if len(calls) == 2:
            return httpx.Response(429)
        text = "click #1" if len(calls) == 1 else 'done "success"'
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    queue = Queue(fake_router(handler), tmp_path / "tasks.sqlite3")
    try:
        uid = queue.submit(Request(prompt="click", mode="browser", target="https://test.invalid"))
        job = await until(queue, "approval")
        assert not executions
        ticket = job["approval"]["ticket"]
        assert ticket.encode() not in (tmp_path / "tasks.sqlite3").read_bytes()
        with pytest.raises(Problem):
            queue.approve(uid, "wrong")
        queue.approve(uid, ticket)
        with pytest.raises(Problem):
            queue.approve(uid, ticket)
        complete = await until(queue, "done")
        assert complete["result"] == "success"
        assert len(executions) == 1 and complete["steps"] == 1
        assert calls == ["generativelanguage.googleapis.com"] * 2 + ["integrate.api.nvidia.com"]
    finally:
        await queue.shutdown()
        await queue.router.client.aclose()


async def test_rejected_input_never_executes(tmp_path, monkeypatch):
    target = AsyncMock()
    target.observe.return_value = Observation("demo", ["Delete"])
    monkeypatch.setitem(tasks.TARGETS, "browser", lambda _: target)

    def handler(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": "click #1"}}]})

    queue = Queue(fake_router(handler), tmp_path / "tasks.sqlite3")
    uid = queue.submit(Request(mode="browser", prompt="read", target="demo"))
    await until(queue, "approval")
    queue.stop(uid)
    await until(queue, "stopped")
    target.execute.assert_not_called()
    await queue.shutdown()
    await queue.router.client.aclose()


async def test_watch_schedules_another_read_and_can_be_stopped(tmp_path, monkeypatch):
    page = AsyncMock()
    page.observe.return_value = Observation("Page", "")
    monkeypatch.setattr(tasks, "Browser", lambda _: page)

    def handler(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": "v2"}}]})

    queue = Queue(fake_router(handler), tmp_path / "tasks.sqlite3")
    with pytest.raises(Problem):
        queue.submit(Request(mode="watch", prompt="version", target="demo", paid_limit=1))
    uid = queue.submit(Request(mode="watch", prompt="version", target="demo", interval=900))
    job = await until(queue, "scheduled")
    assert job["result"] == "v2" and job["wake"] > job["created"] + 899
    page.execute.assert_not_called()
    queue.stop(uid)
    await until(queue, "stopped")
    await queue.shutdown()
    await queue.router.client.aclose()


async def test_real_chromium_with_offline_fixture(monkeypatch):
    from playwright.async_api import async_playwright

    from vision.browser import browser_options

    async with async_playwright() as engine:
        options = browser_options(engine.chromium)
        if options.get("channel") == "msedge":
            pytest.skip("Install Playwright Chromium for this integration test")

    async def allow_fixture(url):
        return "fixture.invalid"

    async def respond(self, route):
        await route.fulfill(
            status=200,
            content_type="text/html",
            body="""<title>Test</title>
            <input placeholder="Notes"><input type=password>
            <button onclick="document.querySelector('p').innerText = document.querySelector('input').value">Save</button>
            <p></p>""",
        )

    monkeypatch.setattr("vision.browser.public_origin", allow_fixture)
    monkeypatch.setattr(Browser, "_route", respond)
    page = Browser("https://fixture.invalid")
    try:
        await page.start()
        for line in ("click #1", 'type "42"', "click #2"):
            obs = await page.observe()
            assert len(obs.labels) == 2
            await page.execute(command(line, obs), obs)
        obs = await page.observe()
        assert "42" in obs.text
        await page.page.evaluate("document.querySelector('button').innerText='Changed'")
        with pytest.raises(Problem):
            await page.execute(command("click #2", obs), obs)
    finally:
        await page.close("succeeded")
