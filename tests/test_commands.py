"""Task scope, profile selection, failure recovery and privacy."""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from vision import tasks
from vision.actions import Observation, command
from vision.approval import routine
from vision.browser import STALE, Browser, NotDispatched
from vision.chrome import matching_page
from vision.providers import Problem, Route, Router
from vision.quick import plan
from vision.tasks import Queue, Request

PROFILES = {"Default": "Personal", "Profile 3": "August"}
FORM = "https://job-boards.greenhouse.io/embed/job_app?for=test&token=12345"


def test_quick_commands_choose_exact_profiles():
    assert plan("auto", "Open my emails").name == "gmail"
    assert plan("auto", "Open my emails", mailbox="outlook").name == "outlook"
    assert plan("auto", "Open Downloads").kind == "folder"
    assert plan("windows", "Open Calculator", "Desktop").kind == "app"
    assert plan("auto", "Open Calculator and type 4") is None
    assert plan("ask", "Open my emails") is None
    assert (
        plan("auto", "Read my unread emails in August Chrome", known=PROFILES).profile
        == "Profile 3"
    )
    assert plan("auto", "open my emails", selected="Profile 3", known=PROFILES).use_chrome
    assert plan("windows", "open my emails", "Pinned window") is None
    assert plan("auto", "Delete my emails") is None
    with pytest.raises(Problem, match="profile"):
        plan("auto", "Open my emails in Missing Chrome", known=PROFILES)
    assert (
        plan("auto", "open my email in August Chrome", selected="Default", known=PROFILES).profile
        == "Profile 3"
    )
    with pytest.raises(Problem, match="profile"):
        plan(
            "auto",
            "open my email in August Chrome",
            known={"Default": "August", "Profile 3": "August"},
        )


def test_greenhouse_identity():
    q = plan("browser", "Open this in August Chrome and apply to this job", FORM, known=PROFILES)
    assert q.kind == "application" and q.url == FORM and q.profile == "Profile 3"
    assert matching_page(FORM, FORM)
    assert not matching_page(FORM + "6", FORM)
    assert not matching_page(FORM.replace(".io/", ".io.example.org/"), FORM)
    assert not matching_page("http" + FORM[5:], FORM)
    with pytest.raises(Problem, match="complete Greenhouse"):
        plan("browser", "apply", FORM.split("?")[0])


@pytest.mark.parametrize(
    "label,role,url,expected",
    [
        ("button View details", "button", "", True),
        ("button Submit application", "button", "", False),
        ("button View and delete", "button", "", False),
        ("button Open", "submit", "", False),
        ("text Search", "text", "", True),
        ("a Inbox", "a", "https://x.org/inbox", True),
        ("a Mail", "a", "https://x.org/delete", False),
        ("a Mail", "a", "https://other.org/", False),
        ("button Unknown", "button", "", False),
    ],
)
def test_review_controls(label, role, url, expected):
    obs = Observation("page", [label], roles=[(role, url)], url="https://x.org/")
    assert routine("browser", command("click #1", obs), obs) == expected
    assert not routine("browser", command("press enter", obs), obs)
    assert not routine("noca", command("press down", obs), obs)


def router():
    r = Router(None, {"gemini": Route("gemini", "fixture", "private-key", False)})
    r.complete = AsyncMock()
    return r


async def test_mail_uses_no_cloud_calls_and_never_saves_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(tasks, "public_origin", AsyncMock(return_value="mail.google.com"))
    opened = Mock(return_value="Opened mail")
    seen = Mock(return_value="Private subject line")
    monkeypatch.setattr(tasks, "launch", opened)
    monkeypatch.setattr(tasks, "native_preview", seen)
    r = router()
    r.routes.clear()
    queue = Queue(r, tmp_path / "db")
    try:
        for text in ["Open my emails", "read my email previews"]:
            uid = queue.submit(Request(mode="auto", prompt=text, approval="task"))
            await queue.active[uid]
            assert queue.history()[0]["state"] == "done"
        assert opened.call_count == seen.call_count == 1
        assert queue.history()[0]["result"] == "Private subject line"
        assert b"Private subject" not in (tmp_path / "db").read_bytes()
        r.complete.assert_not_awaited()
    finally:
        await queue.shutdown()


async def test_link_parameters_live_only_until_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(tasks, "public_origin", AsyncMock(return_value="job-boards.greenhouse.io"))
    opened = Mock(return_value="Opened")
    monkeypatch.setattr(tasks, "launch", opened)
    queue = Queue(router(), tmp_path / "db")
    try:
        uid = queue.submit(Request(mode="auto", prompt="Apply here " + FORM))
        await queue.active[uid]
        assert opened.call_args.args[0].url == FORM
        assert queue.history()[0]["original_link"] == FORM
        assert b"token=12345" not in (tmp_path / "db").read_bytes()
    finally:
        await queue.shutdown()


async def test_task_scope_does_not_authorize_submit_or_next_job(tmp_path, monkeypatch):
    target = AsyncMock()
    target.observe.return_value = Observation(
        "page",
        ["button View details", "button Submit"],
        roles=[("button", ""), ("submit", "")],
        url="https://test.org/",
    )
    monkeypatch.setitem(tasks.TARGETS, "browser", lambda _: target)
    r = router()
    r.complete.side_effect = ["click #1", "click #2", 'done "Sent"', "click #1"]
    queue = Queue(r, tmp_path / "db")
    try:
        req = Request(mode="browser", prompt="test", target="https://test.org")
        uid = queue.submit(req)
        await asyncio.sleep(0.05)
        assert target.execute.await_count == 0
        ticket = queue.history()[0]["approval"]["ticket"]
        queue.approve(uid, ticket, "task")
        await asyncio.sleep(0.05)
        assert target.execute.await_count == 1
        last = queue.history()[0]["approval"]
        assert "Submit" in last["description"]
        with pytest.raises(Problem):
            queue.approve(uid, ticket)
        queue.approve(uid, last["ticket"])
        await queue.active[uid]
        assert target.execute.await_count == 2
        uid = queue.submit(req)
        await asyncio.sleep(0.05)
        assert queue.history()[0]["state"] == "approval"
        assert target.execute.await_count == 2
    finally:
        await queue.shutdown()


async def test_recover_preflight_never_replay_after_dispatch(tmp_path, monkeypatch):
    target = AsyncMock()
    target.observe.return_value = Observation(
        "page", ["button View details"], roles=[("button", "")]
    )
    target.execute.side_effect = [NotDispatched(STALE), TimeoutError()]
    monkeypatch.setitem(tasks.TARGETS, "browser", lambda _: target)
    r = router()
    r.complete.side_effect = ["bogus", "click #1", "click #1"]
    queue = Queue(r, tmp_path / "db")
    try:
        uid = queue.submit(
            Request(mode="browser", prompt="test", target="https://test.org", approval="task")
        )
        await queue.active[uid]
        assert queue.history()[0]["state"] == "failed"
        assert "did not repeat" in queue.history()[0]["events"][-1]["text"]
        assert target.execute.await_count == 2
        assert r.complete.await_count == 3
    finally:
        await queue.shutdown()


async def test_browser_dispatch_after_stale_and_obstructed_control(monkeypatch):
    async def route(self, route):
        await route.fulfill(
            content_type="text/html",
            body="""<title>Stale</title>
            <input type=password aria-label="Sensitive"><button type=button onclick="window.clicks++">Open mail</button>
            <script>window.clicks=0</script>""",
        )

    monkeypatch.setattr("vision.browser.public_origin", AsyncMock(return_value="x.org"))
    monkeypatch.setattr(Browser, "_route", route)
    browser = Browser("https://x.org/")
    try:
        await browser.start()
        view = await browser.observe()
        assert len(view.labels) == 1
        click = command("click #1", view)
        await browser.page.evaluate(
            "const b=document.querySelector('button'); b.replaceWith(b.cloneNode(true))"
        )
        with pytest.raises(NotDispatched):
            await browser.execute(click, view)
        view = await browser.observe()
        await browser.page.evaluate(
            "document.body.insertAdjacentHTML('beforeend','<div style=\"position:fixed;inset:0;z-index:99\"></div>')"
        )
        with pytest.raises(NotDispatched):
            await browser.execute(click, view)
        assert await browser.page.evaluate("window.clicks") == 0
        await browser.page.evaluate("document.querySelector('div').remove()")
        await browser.execute(click, await browser.observe())
        assert await browser.page.evaluate("window.clicks") == 1
    finally:
        await browser.close("done")
