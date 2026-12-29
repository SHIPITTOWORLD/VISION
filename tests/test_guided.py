"""Boundaries for local job automation, profile selection and voice commands."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from vision import applications, assistant, quick, tasks
from vision.actions import Observation
from vision.applications import classify, drive_application, posting
from vision.chrome import matching_page
from vision.listener import command_for, job_command
from vision.providers import Problem, Router

POST = "https://jobs.lever.co/acme/abc-123"
PROFILES = {"Default": "Main", "Profile 3": "August"}


@pytest.mark.parametrize(
    "url,valid",
    [
        (POST, True),
        (POST + "/apply", True),
        (POST + "/apply/second", False),
        ("https://job-boards.greenhouse.io/embed/job_app", False),
        ("https://job-boards.greenhouse.io/embed/job_app?for=a&token=12", True),
        ("https://job-boards.greenhouse.io/embed/job_app?for=a&token=12&token=13", False),
        ("https://job-boards.eu.greenhouse.io/company/jobs/333", True),
        ("https://jobs.ashbyhq.com/team/abc/application", True),
        ("https://jobs.ashbyhq.com/team/", False),
        ("https://user@jobs.lever.co/a/b", False),
        ("http://jobs.lever.co/a/b", False),
    ],
)
def test_postings(url, valid):
    assert posting(url) == valid


def test_tracking_can_drop_but_job_cannot_change():
    assert matching_page(POST + "/apply", POST + "?utm_source=referral")
    embed = "https://job-boards.greenhouse.io/embed/job_app?for=a&token="
    assert not matching_page(embed + "123", embed + "456")
    assert not matching_page(POST + "1", POST)


def test_local_labels():
    assert classify(["Button Next", "Button Continue"])[0] == ("manual", None)
    assert classify(["Button Apply", "Edit Full name [filled]", "Button Submit application"])[
        0
    ] == ("submit", 3)
    assert classify(["Button Submit and pay"])[0] == ("manual", None)
    assert classify(
        [
            "Edit Phone * [filled]",
            "Edit Work permit [required]",
            "CheckBox Consent *",
            "Button Next",
        ]
    )[1] == ["Work permit", "Consent"]


def test_local_job_speech():
    name = ("august",)
    phrase = "apply to this job in august chrome"
    assert job_command("apply to this jump in august chrome", phrase, name, "active") == phrase
    assert not job_command("apply to this job in sales chrome", phrase, name, "active")
    assert not job_command("do not apply to this job in august chrome", phrase, name, "active")
    assert not job_command(phrase, phrase, name, "ready")
    for wake in ("Hello Vision", "Okay Vision", "Hey Vision"):
        assert command_for(wake, "ready") == ""
    assert command_for("television", "ready", True) is None


def fixture(*observations):
    return SimpleNamespace(
        start=AsyncMock(),
        target=POST,
        resume="",
        notes=["Filled: first"],
        close=AsyncMock(),
        observe=AsyncMock(side_effect=observations),
        execute=AsyncMock(),
    )


def page(*labels, text="Application", url=POST):
    return Observation(text, list(labels), url=url, live=True)


async def test_local_application(monkeypatch, tmp_path):
    target = fixture(
        page("Button Apply now"),
        page("Edit Name [filled]", "Edit Experience *", "Edit Authorization *", "Button Next"),
        page(
            "Edit Name [filled]",
            "Edit Experience * [filled]",
            "Edit Authorization * [filled]",
            "Button Next",
        ),
        page("Button Submit application"),
        page(text="Thank you for applying!"),
    )
    monkeypatch.setattr(tasks, "ChromeTask", lambda action, req: target)
    monkeypatch.setattr(quick, "profiles", lambda: PROFILES)
    monkeypatch.setattr(assistant, "profiles", quick.profiles)
    monkeypatch.setattr(assistant, "foreground_job", lambda: POST)
    queue = tasks.Queue(Router(None), tmp_path / "db")
    voice = queue.assistant = assistant.Assistant(queue)
    voice.speak = False
    voice.profile = "Default"
    reply = dict(
        profile="Profile 3", target=POST, contact=dict(first="Jane"), resume="", remember=False
    )
    modes = []

    async def windows(op, data):
        modes.append(op)
        if op == "application":
            assert data["url"] == POST and data["selected"] == "Profile 3"
            return json.dumps(reply)
        if op == "handoff":
            assert "Experience" in data and "Authorization" in data
            return "yes"
        assert op == "submit" and target.execute.await_count == 2
        voice.dispatch("continue", True)
        assert not next(iter(queue.pending.values()))[1].done()
        return "yes"

    monkeypatch.setattr(assistant, "native", windows)
    voice.say = Mock()
    try:
        voice.dispatch("apply to this job in august chrome", True)
        await voice.application_panel
        await asyncio.wait_for(asyncio.gather(*queue.active.values()), 5)
        [job] = queue.history()
        assert job["state"] == "done" and job["paid_calls"] == 0
        assert job["profile"] == "Profile 3" and not voice.applicant
        assert "Jane" not in str(job)
        assert modes == ["application", "handoff", "submit"]
        assert target.execute.await_count == 3 and "confirmed" in job["result"]
    finally:
        await voice.close()
        await queue.shutdown()


async def test_submission_cannot_repeat(monkeypatch):
    monkeypatch.setattr(applications.asyncio, "sleep", AsyncMock())
    same = page("Button Submit application", text="Thank you for applying")
    target = fixture(same, *([same] * 12))
    confirm = AsyncMock()
    with pytest.raises(Problem, match="unconfirmed"):
        await drive_application(target, {"steps": 0}, Mock(), confirm)
    assert confirm.await_count == target.execute.await_count == 1
    assert confirm.await_args.kwargs["submit"]
    target.close.assert_awaited_once_with("failed")


async def test_refusal_and_site_change():
    target = fixture(page("Button Submit application"))
    with pytest.raises(asyncio.CancelledError):
        await drive_application(
            target, {"steps": 0}, Mock(), AsyncMock(side_effect=asyncio.CancelledError)
        )
    target.execute.assert_not_awaited()
    target = fixture(page("Button Submit", url=POST + "2"))
    with pytest.raises(Problem, match="left"):
        await drive_application(target, {"steps": 0}, Mock(), AsyncMock())
    target.execute.assert_not_awaited()
