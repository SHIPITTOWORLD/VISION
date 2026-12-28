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
