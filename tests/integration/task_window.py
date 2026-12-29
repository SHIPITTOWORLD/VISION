"""Queue through real Chrome UIA, with launch redirected to an owner-controlled fixture."""

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from playwright.sync_api import sync_playwright

from vision import chrome_task, quick
from vision.providers import Route, Router
from vision.tasks import Contact, Queue, Request

URL = "https://jobs.lever.co/acme/example-job"
PROFILES = {"Profile 3": "August"}
PAGE = """<title>Fixture application</title>
    <button onclick="this.remove(); document.querySelector('main').hidden=false">Apply for this job</button>
    <main hidden><label>First Name<input id="name"></label><label>Role<input id="role"></label>
    <button onclick="document.querySelector('main').hidden=true;document.querySelector('aside').hidden=false">Next</button></main>
    <aside hidden>Review application<button onclick="window.submitted=true">Submit application</button></aside>
    """


def show(args, done):
    assert "--profile-directory=Profile 3" in args and args[-1] == URL
    with sync_playwright() as p:
        chrome = p.chromium.launch(
            channel="chrome", headless=False, args=["--force-renderer-accessibility"]
        )
        page = chrome.new_page()
        page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=PAGE))
        page.goto(URL)
        page.bring_to_front()
        assert done.wait(80)
        values = (
            page.locator("#name").input_value(),
            page.locator("#role").input_value(),
            page.evaluate("!!window.submitted"),
        )
        chrome.close()
        return values


async def test(folder):
    router = Router(None, {"gemini": Route("gemini", "fixture", "test-secret", False)})
    router.complete = AsyncMock(
        side_effect=[
            "click #1",
            'fill #2 "Engineer"',
            'ask "Check the role"',
            "click #3",
            "click #1",
        ]
    )
    queue = Queue(router, folder / "jobs.db")
    done = threading.Event()
    windows = []
    pool = ThreadPoolExecutor(max_workers=1)

    def launch(args):
        windows.append(pool.submit(show, args, done))

    with (
        patch.object(quick, "profiles", lambda: PROFILES),
        patch.object(chrome_task, "profiles", lambda: PROFILES),
        patch.object(chrome_task, "public_origin", AsyncMock(return_value="jobs.lever.co")),
        patch.object(chrome_task, "subprocess", SimpleNamespace(Popen=launch)),
    ):
        try:
            req = Request(
                mode="auto",
                prompt="Apply to this job in August Chrome " + URL,
                approval="task",
                contact=Contact(first="Jane"),
            )
            uid = queue.submit(req)
            resumed = False
            async with asyncio.timeout(65):
                while True:
                    await asyncio.sleep(0.1)
                    job = queue.history()[0]
                    assert uid in queue.active, job["events"][-2:]
                    if job["state"] != "approval":
                        continue
                    proposed = job["approval"]
                    print("Checkpoint", proposed["description"], flush=True)
                    if proposed["handoff"]:
                        assert job["steps"] == 2 and not resumed
                        queue.approve(uid, proposed["ticket"])
                        resumed = True
                        continue
                    assert "Submit" in proposed["description"] and resumed and job["steps"] == 3
                    queue.stop(uid)
                    break
        finally:
            done.set()
            await queue.shutdown()
            await asyncio.to_thread(pool.shutdown)
    assert len(windows) == 1
    assert windows[0].result() == ("Jane", "Engineer", False)
    print(
        "Queue verified profile argument, one Chrome window, fields, handoff, continuation and stop before submission."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        asyncio.run(test(Path(folder)))
