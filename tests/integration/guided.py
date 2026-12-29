"""Verify the Windows dialogs and real Chrome accessibility against an intercepted local job."""

import asyncio
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from playwright.async_api import async_playwright

from vision import assistant, chrome_task, quick
from vision.chrome import chrome_process
from vision.engines.openultron import desktop  # noqa: F401
from vision.providers import Router
from vision.tasks import Queue

URL = "https://jobs.lever.co/acme/example-job"
PROFILES = {"Default": "Work", "Profile 3": "August"}
PAGE = """<title>Fixture role</title>
<button onclick="this.remove(); document.querySelector('main').hidden=false">Apply for this job</button>
<main hidden>
  <label>Full name<input id="name" required></label>
  <label>Email<input id="email" required></label>
  <button onclick="document.querySelector('main').hidden=true;document.querySelector('aside').hidden=false">Next</button>
</main>
<aside hidden>Review application
  <button onclick="window.sent=(window.sent||0)+1;this.parentElement.innerText='Your application has been submitted.'">Submit application</button>
</aside>
"""


async def test():
    if os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Only run in an isolated Windows CI desktop.")
    import uiautomation as auto

    queue = Queue(Router(None), ":memory:")
    voice = queue.assistant = assistant.Assistant(queue)
    voice.speak = False
    voice.profile = "Default"
    launched = asyncio.Event()
    calls = []

    def launch(args):
        calls.append(args)
        launched.set()

    async def wait_for_panel(title):
        root = auto.GetRootControl()
        async with asyncio.timeout(25):
            while True:
                await asyncio.sleep(0.25)
                for w in root.GetChildren():
                    if w.Name == title:
                        await asyncio.sleep(0.2)
                        return w
                if voice.error or queue.history() and not queue.active:
                    raise AssertionError((voice.error, queue.history()))

    async with async_playwright() as p:
        chrome = await p.chromium.launch(
            channel="chrome", headless=False, args=["--force-renderer-accessibility"]
        )

        async def page():
            tab = await chrome.new_page(service_workers="block")
            await tab.route("**/*", lambda r: r.fulfill(content_type="text/html", body=PAGE))
            await tab.goto(URL)
            await tab.bring_to_front()
            await asyncio.sleep(0.6)
            return tab

        try:
            original = await page()
            wins = [
                w
                for w in auto.GetRootControl().GetChildren()
                if w.ClassName == "Chrome_WidgetWin_1"
                and w.Name.startswith("Fixture role")
                and chrome_process(w.ProcessId, quick.chrome())
            ]
            assert len(wins) == 1
            assert desktop.focus(wins[0].NativeWindowHandle)
            with (
                patch.object(quick, "profiles", lambda: PROFILES),
                patch.object(assistant, "profiles", lambda: PROFILES),
                patch.object(chrome_task, "profiles", lambda: PROFILES),
                patch.object(chrome_task, "public_origin", AsyncMock(return_value="jobs.lever.co")),
                patch.object(chrome_task, "subprocess", SimpleNamespace(Popen=launch)),
            ):
                voice.dispatch("Apply to this job in August Chrome", False)
                panel = await wait_for_panel("VISION - Job application")

                def field(key):
                    return panel.EditControl(searchDepth=2, AutomationId=key).GetValuePattern()

                assert field("Posting").Value == URL, field("Posting").Value
                print("Read the posting from foreground Chrome", flush=True)
                for key, value in [
                    ("first", "Jane"),
                    ("last", "Example"),
                    ("email", "jane@example.test"),
                ]:
                    field(key).SetValue(value)
                panel.ButtonControl(
                    searchDepth=2, Name="Start application"
                ).GetInvokePattern().Invoke()
                await asyncio.wait_for(launched.wait(), 10)
                assert (
                    len(calls) == 1
                    and "--profile-directory=Profile 3" in calls[0]
                    and calls[0][-1] == URL
                ), calls
                print("Selected August and requested one new Chrome window", flush=True)
                task = await page()
                review = await wait_for_panel("VISION - Review application")
                job = queue.history()[0]
                assert job["steps"] == 2 and job["approval"]["submit"], job
                assert await task.locator("#name").input_value() == "Jane Example"
                assert await task.locator("#email").input_value() == "jane@example.test"
                assert not await task.evaluate("window.sent")
                print("Filled both fields and stopped at one native submission review", flush=True)
                review.ButtonControl(searchDepth=2, Name="Submit once").GetInvokePattern().Invoke()
                async with asyncio.timeout(25):
                    await asyncio.gather(*queue.active.values())
                job = queue.history()[0]
                assert job["state"] == "done" and job["steps"] == 3 and job["paid_calls"] == 0, job
                assert await task.evaluate("window.sent") == 1
                assert not await original.evaluate("window.sent")
                assert "jane@example.test" not in str(job)
                print(
                    "Confirmed exactly one click, new receipt and no provider or Edge interaction."
                )
        finally:
            await voice.close()
            await queue.shutdown()
            await chrome.close()


if __name__ == "__main__":
    asyncio.run(test())
