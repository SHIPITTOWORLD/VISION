"""Spoken dialogue, foreground Gmail, concurrent work and local-only routing."""

import asyncio
import json
import threading
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from vision import assistant, quick, tasks
from vision.assistant import Assistant
from vision.listener import Microphone, command_for
from vision.mail import Page, location, walk
from vision.providers import Budget, Problem, Route, Router, Setup, build_routes
from vision.tasks import Queue, Request

PROFILES = {"Default": "Home", "Profile 4": "August", "Profile 5": "Sales Team"}


@pytest.mark.parametrize(
    "text,mode,expected",
    [
        ("unrelated speech", "ready", None),
        ("Hey Vision", "ready", ""),
        ("Hey Vision, open calculator", "ready", "open calculator"),
        ("in a vision of tomorrow", "ready", None),
        ("please continue", "active", "please continue"),
        ("Hey Vision open gmail", "speaking", None),
        ("Hey Vision stop", "speaking", "stop"),
        ("stop", "speaking", None),
        ("hey vision", "muted", None),
    ],
)
def test_wake_gate(text, mode, expected):
    assert command_for(text, mode) == expected


def test_select_profile_for_one_request():
    for text, name in [
        ("Hey Vision read all my unread emails in August Chrome", "Profile 4"),
        ("Read unread messages with Sales Team Chrome", "Profile 5"),
        ("Read my g mail using Chrome profile August", "Profile 4"),
        ("Read my email", "Default"),
    ]:
        result = quick.plan("auto", text, selected="Default", known=PROFILES)
        assert (
            result.profile == name and result.kind == "unread" and location(result.url) == (1, None)
        )
    with pytest.raises(Problem, match="profile"):
        quick.plan(
            "auto", "Read my unread emails in Wrong Chrome", selected="Default", known=PROFILES
        )
    assert quick.plan("auto", "Open August Chrome", known=PROFILES).profile == "Profile 4"


def test_gmail_origin_and_scope():
    base = "https://mail.google.com/mail/u/0/#search/is%3Aunread"
    assert location(base + "/p2/0123456789abcdef") == (2, "0123456789abcdef")
    for address in [
        base.replace("https", "http"),
        base.replace(".com", ".com.example.org"),
        base.replace("u/0", "u/1"),
        base.replace("unread", "starred"),
        base + "/x/extra",
    ]:
        assert location(address) is None


def test_pagination_handles_duplicates_and_clipping():
    reader = Mock()
    body = "message clipped"
    first = ((1, None), Page([("Same subject", "a")], older="Next", total=2))
    second = ((2, None), Page([("Same subject", "b")], total=2))
    reader.wait.side_effect = [
        first,
        ((1, "0123"), Page([], body)),
        first,
        second,
        ((2, "0456"), Page([], "Second body")),
        second,
    ]
    received = []
    result = walk(reader, lambda name, text: received.append(text))
    assert received == [body, "Second body"] and "clipped 1" in result
    assert reader.invoke.call_count == 3


async def test_mail_stream_not_truncated_persisted_or_sent_to_ai(tmp_path, monkeypatch):
    monkeypatch.setattr(quick, "profiles", lambda: PROFILES)
    monkeypatch.setattr(tasks, "public_origin", AsyncMock(return_value="mail.google.com"))

    def fake_mail(action, stopped, receive):
        assert action.profile == "Profile 4"
        for i in range(17):
            receive(f"Private title {i}", "private body " * 600 + f"tail {i}.")
        return "Read 17 Gmail conversations."

    monkeypatch.setattr(tasks, "read_unread", fake_mail)
    r = Router(None)
    r.complete = AsyncMock()
    path = tmp_path / "tasks.sqlite3"
    queue = Queue(r, path)
    voice = queue.assistant = Assistant(queue)
    spoken = []

    async def say(op, text):
        assert op == "say"
        spoken.append(text)

    monkeypatch.setattr(assistant, "native", say)
    try:
        voice.dispatch("read all unread emails in august chrome", True)
        uid = next(iter(queue.active))
        await queue.active[uid]
        await asyncio.sleep(0)
        if voice.speech:
            await voice.speech
        assert queue.history()[0]["mail_count"] == 17
        assert len(queue.mail[uid]) == 17 and queue.mail[uid][-1][1].endswith("tail 16.")
        assert "tail 16." in " ".join(spoken) and not voice.dialogue
        assert not r.complete.called
        assert b"private body" not in path.read_bytes()
        assert b"Private title" not in path.read_bytes()
        queue.clear()
        assert not queue.mail
    finally:
        await voice.close()
        await queue.shutdown()


async def test_voice_during_background_model_work_and_session_reset(tmp_path, monkeypatch):
    waiting = asyncio.Event()
    release = asyncio.Event()
    questions = []

    async def provider(req):
        text = json.loads(req.content)["messages"][-1]["content"]
        if text == "slow":
            waiting.set()
            await release.wait()
        else:
            questions.append(text)
        return httpx.Response(200, json={"choices": [{"message": {"content": "Lima"}}]})

    monkeypatch.setattr(assistant, "native", AsyncMock(return_value=""))
    async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as client:
        r = Router(client, {"gemini": Route("gemini", "fixture", "placeholder-secret", False)})
        queue = Queue(r, tmp_path / "tasks.db")
        voice = queue.assistant = Assistant(queue)
        voice.mic = mic = Microphone()
        voice.enabled = voice.ready = True
        try:
            async with asyncio.timeout(6):
                background = queue.submit(Request(mode="ask", prompt="slow"))
                await waiting.wait()
                for i, text in enumerate(["what is the capital of peru", "how big is it"]):
                    voice.receive(mic, "active" if i else "ready", text)
                    uid = next(key for key in queue.active if key != background)
                    await queue.active[uid]
                    await asyncio.sleep(0)
                    if voice.speech:
                        await voice.speech
                assert background in queue.active
                assert json.loads(questions[1])["earlier"] == [
                    ["what is the capital of peru", "Lima"]
                ]
                voice.dispatch("go to sleep", True)
                assert not voice.dialogue and voice.status == "ready"
                release.set()
                await queue.active[background]
        finally:
            release.set()
            await voice.close()
            await queue.shutdown()


async def test_local_only_blocks_cloud_even_if_ollama_fails(tmp_path, monkeypatch):
    setup = Setup(providers={}, ollama="model:1b")
    routes = build_routes(setup, {})
    routes["gemini"] = Route("gemini", "test", "some-secret", False)
    r = Router(None, routes)
    r.offline = True
    queue = Queue(r, tmp_path / "local.db")
    try:
        uid = queue.submit(Request(mode="auto", prompt="what time is it"))
        await queue.active[uid]
        assert queue.history()[0]["state"] == "done"
        with pytest.raises(Problem, match="Local only"):
            queue.submit(Request(mode="auto", prompt="Read my unread mail"))
        called = []

        async def fail(route, *args):
            called.append(route.name)
            route.blocked = True

        monkeypatch.setattr(r, "_request", fail)
        with pytest.raises(Problem):
            await r.complete("Answer", "test", Budget(), lambda *args: None)
        assert called == ["ollama"]
    finally:
        await queue.shutdown()


async def test_pause_mail_and_keep_conversing(monkeypatch):
    voice = Assistant(Mock())
    calls = []
    started = asyncio.Event()

    async def say(op, text):
        calls.append(text)
        if len(calls) == 1:
            started.set()
            await asyncio.sleep(30)

    monkeypatch.setattr(assistant, "native", say)
    try:
        voice.say("First message", mail=("a", 1))
        await asyncio.wait_for(started.wait(), 1)
        voice.playback("pause")
        voice.say("Second message", mail=("a", 2))
        voice.say("Answer during pause")
        await voice.speech
        assert calls == ["First message", "Answer during pause"]
        voice.playback("next email")
        await voice.speech
        assert calls[-1] == "Second message"
    finally:
        await voice.close()


async def test_mic_stops_and_discards_pending_input(monkeypatch):
    voice = Assistant(Mock())
    started = threading.Event()

    def fake_worker(mic, notify):
        notify("ready", None)
        started.set()
        mic.stopped.wait(4)
        notify("ready", "open my email")

    monkeypatch.setattr(Microphone, "run", fake_worker)
    try:
        voice.configure(True)
        assert await asyncio.to_thread(started.wait, 2)
        voice.configure(False)
        await voice.worker
        assert voice.status == "off"
        voice.queue.submit.assert_not_called()
    finally:
        await voice.close()


def test_mail_recognition_needs_corroboration_from_both_decoders():
    from vision.listener import clarify_mail

    expected = "read all my unread emails in august chrome"
    heard = "read all my in red males in august grown"
    assert clarify_mail(heard, "hey vision " + expected, ["home", "august"]) == expected
    assert clarify_mail(heard, expected, ["home"]) == heard
    for different in (
        "read my email in stephen chrome",
        "search for red meat in august",
        "read only email previews in august chrome",
    ):
        assert clarify_mail(different, expected, ["august"]) == different
    assert clarify_mail(None, expected, ["august"]) is None
