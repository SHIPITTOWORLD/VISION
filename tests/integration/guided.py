"""Verify the Windows dialogs and real Chrome accessibility against an intercepted local job."""

import asyncio
import os
import sys
import wave
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from playwright.async_api import async_playwright

from vision import assistant, chrome_task, quick
from vision.chrome import chrome_process
from vision.engines.openultron import desktop  # noqa: F401
from vision.providers import Router
from vision.tasks import Queue

URL = "https://jobs.lever.co/acme/example-job"
HANDOFF = os.environ.get("VISION_TEST_HANDOFF") == "1"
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


def speak(stream, filename):
    with wave.open(filename) as inp:
        assert inp.getframerate() == 16000 and inp.getsampwidth() == 2
        stream.frames.put(inp.readframes(inp.getnframes()))


async def spoken_job(voice, stack):
    """Drive the actual audio worker with Windows speech and render its responses in memory."""
    import runpy

    import sounddevice

    stream = runpy.run_path(str(Path(__file__).with_name("voice_loop.py")))["Stream"]()
    native = assistant.native

    async def speech(op, text):
        if op == "say":
            assert int(await native("test", text)) > 1000
            print("Synthesized reply:", text, flush=True)
            return ""
        return await native(op, text)

    stack.enter_context(patch.object(sounddevice, "check_input_settings"))
    stack.enter_context(patch.object(sounddevice, "RawInputStream", return_value=stream))
    stack.enter_context(patch.object(assistant, "native", speech))
    voice.configure(True)
    async with asyncio.timeout(25):
        while not voice.ready:  # noqa: ASYNC110
            await asyncio.sleep(0.1)
    await asyncio.sleep(0.7)
    speak(stream, "spoken-job.wav")
    async with asyncio.timeout(18):
        while not voice.application_panel:
            await asyncio.sleep(0.2)
            if voice.error or voice.queue.history():
                raise AssertionError((voice.mic.heard, voice.error, voice.queue.history()))
    print("The offline microphone worker opened the application panel", voice.mic.heard, flush=True)

    return stream


def capture(panel, name):
    if os.environ.get("VISION_SCREENSHOTS"):
        from PIL import ImageGrab

        bounds = panel.BoundingRectangle
        ImageGrab.grab(bbox=(bounds.left, bounds.top, bounds.right, bounds.bottom)).save(
            Path(os.environ["VISION_SCREENSHOTS"]) / name
        )


async def test():
    if os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Only run in an isolated Windows CI desktop.")
    import uiautomation as auto

    queue = Queue(Router(None), ":memory:")
    voice = queue.assistant = assistant.Assistant(queue)
    voice.speak = False
    voice.profile = "Default"
    body = PAGE
    if HANDOFF:
        if len(sys.argv) == 1:
            raise RuntimeError("Use --speech for the spoken handoff case.")
        resume = Path.home() / "Downloads" / "Vision Resume Example.pdf"
        resume.parent.mkdir(exist_ok=True)
        with resume.open("xb") as tmp:
            tmp.write(b"%PDF-1.4 test fixture")
        body = body.replace(
            "<main hidden>",
            """<main hidden>
            <label>Resume<input aria-label="Resume" id="resume" type="file"></label>
            <label>Why this role *<input id="why" required></label>
            <label>Availability *<input id="when" required></label>""",
        )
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
            await tab.route("**/*", lambda r: r.fulfill(content_type="text/html", body=body))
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
                with ExitStack() as patches:
                    if len(sys.argv) > 1:
                        stream = await spoken_job(voice, patches)
                    else:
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
                    await asyncio.sleep(0.35)
                    if HANDOFF:
                        picker = panel.ComboBoxControl(
                            searchDepth=2, AutomationId="Resume from Downloads"
                        )
                        assert desktop.focus(panel.NativeWindowHandle)
                        picker.SetFocus()
                        await asyncio.sleep(0.2)
                        auto.SendKeys("{END}")
                        await asyncio.sleep(0.4)
                        print("Selected the only PDF in the disposable user profile", flush=True)
                    capture(panel, "application.png")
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
                    if HANDOFF:
                        turn = await wait_for_panel("VISION - Your turn")
                        text = turn.EditControl(searchDepth=2).GetValuePattern().Value
                        print("Grouped handoff", text, flush=True)
                        assert "Why this role" in text and "Availability" in text
                        assert (
                            await task.locator("#resume").evaluate("el=>el.files[0]?.name")
                            == resume.name
                        )
                        print(
                            "Verified Windows file selection for the chosen test resume.",
                            flush=True,
                        )
                        capture(turn, "handoff.png")
                        await task.locator("#why").fill("Example supplied by the test applicant")
                        await task.locator("#when").fill("Available next month")
                        await asyncio.sleep(1.5)
                        speak(stream, "continue.wav")
                    review = await wait_for_panel("VISION - Review application")
                    job = queue.history()[0]
                    assert job["steps"] == 2 and job["approval"]["submit"], job
                    assert await task.locator("#name").input_value() == "Jane Example"
                    assert await task.locator("#email").input_value() == "jane@example.test"
                    assert not await task.evaluate("window.sent")
                    print(
                        "Filled both fields and stopped at one native submission review", flush=True
                    )
                    message = review.EditControl(searchDepth=2).GetValuePattern().Value
                    assert message.splitlines()[0] == URL and "full name" in message, message
                    capture(review, "final-review.png")
                    review.ButtonControl(
                        searchDepth=2, Name="Submit once"
                    ).GetInvokePattern().Invoke()
                    async with asyncio.timeout(25):
                        await asyncio.gather(*queue.active.values())
                    job = queue.history()[0]
                    assert (
                        job["state"] == "done" and job["steps"] == 3 and job["paid_calls"] == 0
                    ), job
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
            if HANDOFF:
                resume.unlink(missing_ok=True)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] != "--speech":
        sys.executable = str(Path(sys.argv[1]).resolve() / "runtime/python.exe")
    asyncio.run(test())
