"""Exercise the actual console, model switch and approval endpoint without live credentials."""

import asyncio
import os
import secrets
import socket
from pathlib import Path

import httpx
import pytest
import uvicorn
from playwright.async_api import async_playwright, expect

from vision.browser import Browser, browser_options
from vision.providers import Vault
from vision.server import create_app


async def test_console(tmp_path, monkeypatch):
    providers = []

    def hosted(req):
        providers.append(req.url.host)
        if len(providers) == 1:
            return httpx.Response(429, headers={"Retry-After": "120"})
        content = "click #1" if len(providers) == 2 else 'done "The current release is 2.0."'
        if len(providers) == 3:
            assert b"Release 2.0" in req.content
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    async def allow_fixture(url):
        return "docs.example.org"

    async def route(self, route):
        await route.fulfill(
            status=200,
            content_type="text/html",
            body="""<title>Releases</title>
        <button onclick="document.querySelector('p').innerText='Release 2.0'">View release notes</button>
        <p></p>""",
        )

    monkeypatch.setattr("vision.browser.public_origin", allow_fixture)
    monkeypatch.setattr(Browser, "_route", route)
    vault = Vault.__new__(Vault)
    vault.backend = None
    vault.saved = False
    async with async_playwright() as pw:
        opts = browser_options(pw.chromium)
        if opts.get("channel") == "msedge":
            pytest.skip("Install Chromium to exercise the console")
        chromium = await pw.chromium.launch(chromium_sandbox=True, **opts)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            token = secrets.token_urlsafe(32)
            app = create_app(token, tmp_path, port, httpx.MockTransport(hosted), vault)
            config = uvicorn.Config(app, log_level="warning", access_log=False)
            server = uvicorn.Server(config)
            worker = asyncio.create_task(server.serve(sockets=[sock]))
            errors = []
            try:
                async with asyncio.timeout(10):
                    while not server.started:  # noqa: ASYNC110 - Uvicorn exposes a flag
                        await asyncio.sleep(0.05)
                page = await chromium.new_page(viewport={"width": 1400, "height": 880})
                page.on("pageerror", lambda err: errors.append(str(err)))
                await page.goto(f"http://127.0.0.1:{port}/#{token}")
                assert token not in page.url
                await page.locator("#save").click()
                await expect(page.locator("#formError")).to_contain_text("at least one")
                await page.reload()
                await expect(page.locator("#setup")).to_be_visible()
                await page.evaluate("document.fonts.ready")

                async def capture(name):
                    if os.environ.get("VISION_SCREENSHOTS"):
                        await page.mouse.move(0, 0)
                        await page.wait_for_timeout(300)
                        await page.screenshot(
                            path=Path(os.environ["VISION_SCREENSHOTS"]) / (name + ".png")
                        )

                await capture("setup")
                for name in ["gemini", "nvidia", "openai", "xai", "deepseek", "custom"]:
                    await page.locator("#key-" + name).fill("dummy-test-" + name)
                await page.locator("#custom-url").fill("https://api.example.org/v1")
                await page.locator("#model-custom").fill("my-model")
                await page.locator("#save").click()
                await expect(page.locator("#routes button")).to_have_count(6)
                await expect(page.locator("#toast")).to_be_hidden(timeout=8500)
                await capture("workspace")
                await page.locator("[data-mode=browser]").click()
                await page.locator("#target").fill("https://docs.example.org/releases")
                await page.locator("#prompt").fill(
                    "Open the release notes and find the current version."
                )
                await page.locator("#approval").select_option("step")
                await page.locator("#run").click()
                approve = page.get_by_role("button", name="Approve once")
                await expect(approve).to_be_visible(timeout=35000)
                await expect(page.locator(".answer")).to_contain_text("View release notes")
                assert len(providers) == 2
                await capture("approval")
                await approve.click()
                await expect(page.locator(".answer")).to_contain_text(
                    "current release is 2.0", timeout=15000
                )
                assert providers == [
                    "generativelanguage.googleapis.com",
                    "integrate.api.nvidia.com",
                    "integrate.api.nvidia.com",
                ]
                await page.set_viewport_size({"width": 390, "height": 820})
                await page.locator("#menu").click()
                await page.locator("#new").click()
                await page.locator("[data-example=browser]").click()
                assert await page.evaluate("document.body.scrollWidth<=innerWidth")
                await capture("mobile")
                await page.locator("#manage").click()
                await expect(page.locator("#key-openai")).to_have_value("")
                assert not errors
            finally:
                server.should_exit = True
                await worker
                await chromium.close()


async def test_desktop_voice_and_message_controls(tmp_path, monkeypatch):
    """Exercise the desktop UI with no real microphone, personal mailbox or API key."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from vision import assistant, quick, tasks
    from vision import server as desktop

    monkeypatch.setattr("vision.listener.devices", lambda: ["USB microphone"])

    def simulated_microphone(mic, notify):
        if mic.device == "USB microphone":
            mic.level = 62
            mic.heard = "hey vision"
        notify("ready", None)
        mic.stopped.wait(60)

    def simulated_gmail(action, stopped, receive):
        assert action.profile == "Profile 3"
        for index in range(12):
            receive(f"Message {index + 1}", f"Body {index + 1} from the Windows mail fixture.")
        return "Read 12 unread Gmail conversations."

    monkeypatch.setattr(desktop, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(assistant.Assistant, "start", lambda self: None)
    monkeypatch.setattr(assistant.Microphone, "run", simulated_microphone)
    monkeypatch.setattr(assistant, "native", AsyncMock(return_value=""))
    monkeypatch.setattr(quick, "profiles", lambda: {"Default": "Home", "Profile 3": "August"})
    monkeypatch.setattr(desktop, "profiles", quick.profiles)
    monkeypatch.setattr(assistant, "profiles", quick.profiles)
    monkeypatch.setattr(assistant, "foreground_job", lambda: "")
    monkeypatch.setattr(tasks, "public_origin", AsyncMock(return_value="mail.google.com"))
    monkeypatch.setattr(tasks, "read_unread", simulated_gmail)
    vault = Vault.__new__(Vault)
    vault.backend = None
    vault.saved = False
    async with async_playwright() as pw:
        opts = browser_options(pw.chromium)
        if opts.get("channel") == "msedge":
            pytest.skip("Install Chromium for the console test.")
        browser = await pw.chromium.launch(chromium_sandbox=True, **opts)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            token = secrets.token_urlsafe()
            app = create_app(token, tmp_path, port, vault=vault, desktop=True)
            service = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
            worker = asyncio.create_task(service.serve(sockets=[sock]))
            errors = []
            try:
                async with asyncio.timeout(10):
                    while not service.started:  # noqa: ASYNC110
                        await asyncio.sleep(0.1)
                page = await browser.new_page(viewport={"width": 1440, "height": 980})
                page.on("pageerror", lambda e: errors.append(str(e)))
                await page.goto(f"http://127.0.0.1:{port}/#{token}")
                await page.locator("#skipSetup").click()
                await page.locator("#handsfree").click()
                await expect(page.locator("#voiceMode")).to_contain_text("Listening for")
                await page.locator("#soundSettings").click()
                await expect(page.locator("#audioPanel")).to_be_visible()
                async with page.expect_response("**/api/preferences"):
                    await page.locator("#inputDevice").select_option("USB microphone")
                await expect(page.locator("#heard")).to_contain_text("hey vision")
                await expect(page.locator("#level")).to_have_js_property("value", 62)
                async with page.expect_response("**/api/preferences"):
                    await page.locator("#continuous").check()
                assert app.state.assistant.continuous
                assert app.state.assistant.device == "USB microphone"
                async with page.expect_response("**/api/audio/test"):
                    await page.locator("#testVoice").click()
                assistant.native.assert_awaited_with("say", "Vision online. You can hear me.")
                await page.locator("#checkMic").click()
                await expect(page.locator("#checkState")).to_contain_text("on its own")
                voice = app.state.assistant
                mic = voice.mic
                mic.rate = 16000
                mic.blocks += 10
                voice.receive(mic, "ready", "")
                await expect(page.locator("#checkState")).to_contain_text("Open Calculator")
                voice.receive(mic, "active", "open calculator")
                await expect(page.locator("#checkState")).to_contain_text("16000 Hz")
                assert voice.check_state["phase"] == "passed"
                assert not voice.queue.history()
                if os.environ.get("VISION_SCREENSHOTS"):
                    await page.locator("#audioPanel").screenshot(
                        path=Path(os.environ["VISION_SCREENSHOTS"]) / "audio.png"
                    )
                await page.locator("#closeSound").click()
                await expect(page.locator("#application")).to_be_hidden()
                async with page.expect_response("**/api/application"):
                    await page.locator("#startApplication").click()
                await voice.application_panel
                assert assistant.native.await_args.args[0] == "application"
                await page.locator("#prompt").fill("Apply to https://jobs.lever.co/team/1234")
                await page.locator("#application summary").click()
                await expect(page.locator("#given")).to_be_editable()
                await page.locator("#prompt").fill("")
                await expect(page.locator("#application")).to_be_hidden()
                await expect(page.locator("#startApplication")).to_be_visible()
                async with page.expect_response("**/api/preferences"):
                    await page.locator("#profile").select_option("Profile 3")
                await page.locator("#offline").check()
                await expect(page.locator("#offline")).to_be_checked()
                await page.locator("#prompt").fill("What time is it")
                await page.locator("#run").click()
                await expect(page.locator(".answer")).to_contain_text("It’s")
                await page.locator("#new").click()
                async with page.expect_response("**/api/preferences"):
                    await page.locator("#offline").uncheck()
                await page.mouse.move(0, 0)
                if os.environ.get("VISION_SCREENSHOTS"):
                    await page.evaluate("document.fonts.ready")
                    await page.wait_for_timeout(600)
                    await page.screenshot(
                        path=Path(os.environ["VISION_SCREENSHOTS"]) / "handsfree.png"
                    )
                await page.locator("#prompt").fill("Read all my unread emails in August Chrome")
                await expect(page.locator("#mailWarning")).to_be_visible()
                await page.locator("#run").click()
                await expect(page.locator(".mailBody")).to_contain_text("Body 1 ")
                await page.get_by_role("button", name="Next", exact=True).click()
                await expect(page.locator(".mailBody")).to_contain_text("Body 2 ")
                await expect(page.locator("#detail")).to_contain_text("of 12")
                await page.locator("#handsfree").click()
                await expect(page.locator("#voiceMode")).to_contain_text("off")
                from vision.server import Preferences

                saved = Preferences.model_validate_json((tmp_path / "desktop.json").read_text())
                assert saved.device == "USB microphone" and saved.continuous and not saved.handsfree
                assert "hey vision" not in (tmp_path / "desktop.json").read_text().lower()
                assert not errors
            finally:
                service.should_exit = True
                await worker
                await browser.close()
