"""Regression tests for multi-step work and handoffs in the local session."""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from vision import assistant, quick, tasks, vm
from vision.actions import Observation, command
from vision.approval import routine
from vision.browser import Browser
from vision.chrome import matching_page
from vision.listener import Microphone
from vision.providers import Problem, Route, Router
from vision.tasks import Queue, Request

PROFILES = {"Default": "Work", "Profile 3": "August"}


@pytest.mark.parametrize("site", ["jobs.lever.co", "jobs.ashbyhq.com", "jobs.eu.lever.co"])
def test_application_link_identifies_one_job(site):
    url = f"https://{site}/acme/job-abc"
    action = quick.plan("auto", "Apply here in August Chrome " + url, known=PROFILES)
    assert action.profile == "Profile 3" and action.kind == "application"
    assert matching_page(url + "/apply", url)
    assert not matching_page(url + "-other", url)
    assert not matching_page(url + "/apply?job=another", url)
    assert not matching_page(url.replace(site, "other.example"), url)


def test_open_or_continue():
    url = "https://example.org/report?ref=abc"
    assert quick.plan("auto", url).kind == "link"
    assert quick.plan("auto", "open example.org").url == "https://example.org"
    assert quick.plan("auto", "Open " + url + " in August Chrome", known=PROFILES).kind == "link"
    req = quick.plan(
        "auto", "Open " + url + " in August Chrome and find the report", known=PROFILES
    )
    assert req.kind == "work" and req.profile == "Profile 3" and req.url == url
    assert quick.plan("browser", "Find the report", url, known=PROFILES) is None


def test_only_windows_can_double_and_right_click():
    obs = Observation("page", ["Button Next"], windows=True)
    assert command("double click #1", obs).count == 2
    assert command("right click #1", obs).button == "right"
    obs.windows = False
    with pytest.raises(Problem):
        command("right click #1", obs)
    screen = Observation("screen", [], "img", 640, 400, True)
    assert not routine("windows", command('point "300,300"', screen), screen)
    with pytest.raises(Problem):
        command('point "640,399"', screen)


async def test_wake_answers_and_keeps_listening_without_calling_a_model(monkeypatch):
    say = AsyncMock()
    monkeypatch.setattr(assistant, "native", say)
    voice = assistant.Assistant(Mock())
    voice.enabled = voice.ready = True
    voice.audio_settings("", True)
    voice.mic = Microphone()
    voice.receive(voice.mic, "ready", "")
    await voice.speech
    say.assert_awaited_once_with("say", "I'm here. What can I do?")
    assert voice.status == "active" and voice.deadline == float("inf")
    voice.dispatch("go to sleep", True)
    assert voice.status == "ready" and not voice.queue.submit.called
    await voice.close()


async def test_input_loss_and_device_reselection(monkeypatch):
    calls = []

    def run(mic, notify):
        calls.append(mic.device)
        if not mic.device:
            raise OSError("device unplugged")
        notify("ready", None)
        mic.stopped.wait(3)

    monkeypatch.setattr(Microphone, "run", run)
    voice = assistant.Assistant(Mock())
    try:
        voice.configure(True)
        for _ in range(100):
            if voice.error:
                break
            await asyncio.sleep(0.01)
        assert voice.enabled and "Retrying" in voice.error
        voice.audio_settings("New input", False)
        for _ in range(100):
            if voice.ready:
                break
            await asyncio.sleep(0.01)
        assert voice.ready and not voice.error and calls == ["", "New input"]
    finally:
        await voice.close()


async def test_same_guest_is_reused_without_replaying_manual_input(tmp_path, monkeypatch):
    guest = AsyncMock()
    guest.observe.return_value = Observation("image", [], "fixture", 1024, 720)
    monkeypatch.setattr(vm, "installed", lambda: True)
    monkeypatch.setattr(tasks, "installed", lambda: True)
    monkeypatch.setattr(vm, "VirtualDesktop", lambda: guest)
    router = Router(None, {"gemini": Route("gemini", "test", "private-key", False)})
    router.complete = AsyncMock(side_effect=['point "100,120"', 'done "ok"'])
    queue = Queue(router, tmp_path / "test.db")
    live = queue.live
    try:
        live.launch()
        await live.boot
        session, frame = live.session, live.frame
        await live.manual(session, frame, 'type "Sample"')
        with pytest.raises(Problem, match="changed"):
            await live.manual(session, frame, 'type "Sample"')
        uid = queue.submit(Request(mode="vm", session=session, approval="task", prompt="open"))
        await queue.active[uid]
        assert guest.execute.await_count == 2 and guest.start.await_count == 1
        guest.close.assert_not_called()
        assert queue.history()[0]["result"] == "ok"
    finally:
        await queue.shutdown()
    guest.close.assert_awaited_once()
    assert live.phase == "off" and not live.session


async def test_work_in_chrome_handoff_does_not_submit(tmp_path, monkeypatch):
    chrome = AsyncMock()
    chrome.observe.return_value = Observation(
        "Page", ["Edit Role", "Button Next", "Button Submit"], live=True
    )
    monkeypatch.setattr(quick, "profiles", lambda: PROFILES)
    monkeypatch.setattr(tasks, "ChromeTask", lambda *_: chrome)
    router = Router(None, {"gemini": Route("gemini", "test", "private-key", False)})
    router.complete = AsyncMock(
        side_effect=['fill #1 "Engineer"', 'ask "Answer the question"', "click #2", "click #3"]
    )
    queue = Queue(router, tmp_path / "test.db")
    try:
        uid = queue.submit(
            Request(
                mode="auto",
                prompt="Open https://example.org in August Chrome and fill in my role as Engineer",
                approval="task",
            )
        )
        await asyncio.sleep(0.04)
        waiting = queue.history()[0]["approval"]
        assert waiting["handoff"] and chrome.execute.await_count == 1
        queue.approve(uid, waiting["ticket"])
        await asyncio.sleep(0.04)
        last = queue.history()[0]["approval"]
        assert "Submit" in last["description"] and not last["handoff"]
        assert chrome.execute.await_count == 2
        assert chrome.start.await_count == 1
    finally:
        await queue.shutdown()


async def test_no_approval_request_stops_without_sending(tmp_path, monkeypatch):
    target = AsyncMock()
    target.observe.return_value = Observation("Page", ["Button Next", "Button Submit"], live=True)
    monkeypatch.setitem(tasks.TARGETS, "browser", lambda _: target)
    router = Router(None, {"gemini": Route("gemini", "test", "private-key", False)})
    router.complete = AsyncMock(side_effect=["click #1", "click #2"])
    queue = Queue(router, tmp_path / "test.db")
    try:
        uid = queue.submit(
            Request(
                mode="browser",
                prompt="Complete the form without asking",
                target="https://example.org",
            )
        )
        await asyncio.wait_for(queue.active[uid], 1)
        assert not queue.pending and target.execute.await_count == 1
        assert "needs review" in queue.history()[0]["events"][-1]["text"]
    finally:
        await queue.shutdown()


async def test_browser_follows_new_tabs_and_returns_to_opener(monkeypatch):
    async def route(self, route):
        await route.fulfill(
            content_type="text/html",
            body=(
                '<a href="/details" target="_blank">View details</a>'
                if route.request.url.endswith("/")
                else "<p>Found details</p>"
            ),
        )

    monkeypatch.setattr("vision.browser.public_origin", AsyncMock(return_value="fixture.invalid"))
    monkeypatch.setattr(Browser, "_route", route)
    browser = Browser("https://fixture.invalid/")
    try:
        await browser.start()
        obs = await browser.observe()
        await browser.execute(command("click #1", obs), obs)
        assert "Found details" in (await browser.observe()).text
        await browser.page.close()
        assert "View details" in (await browser.observe()).text
    finally:
        await browser.close("done")
