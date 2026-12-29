"""Exercise installed VISION in a real browser and VM. Only the provider is simulated."""

import asyncio
import base64
import json
import os
import secrets
import socket
import tempfile
from pathlib import Path
from types import SimpleNamespace

import httpx
import uvicorn
from playwright.async_api import async_playwright

from vision.browser import browser_options
from vision.server import create_app
from vision.vm import installed


async def exercise():
    assert installed(), "Missing emulator or guest"
    frames = []
    commands = ['point "440,300"', 'type "VISION works"', 'done "Guest task completed"']

    def model(req):
        assert req.headers["Authorization"] == "Bearer fixture-credential"
        body = json.loads(req.content)
        url = body["messages"][-1]["content"][-1]["image_url"]["url"]
        picture = base64.b64decode(url.partition(",")[2], validate=True)
        assert picture.startswith(b"\x89PNG") and len(picture) > 4000
        frames.append(picture)
        print(f"NOCA observation {len(frames)} ({len(picture)} bytes)", flush=True)
        if os.environ.get("VISION_E2E_OUT"):
            Path(os.environ["VISION_E2E_OUT"], f"guest-{len(frames)}.png").write_bytes(picture)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": commands[len(frames) - 1]}}]}
        )

    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        token = secrets.token_urlsafe(32)
        vault = SimpleNamespace(saved=False, backend=None, load=lambda: None, store=lambda _: None)
        app = create_app(token, Path(folder), port, httpx.MockTransport(model), vault)
        service = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        worker = asyncio.create_task(service.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(15):
                while not service.started:  # noqa: ASYNC110
                    await asyncio.sleep(0.1)
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(
                    chromium_sandbox=True, **browser_options(pw.chromium)
                )
                page = await browser.new_page()
                page.on("pageerror", lambda err: print("UI error", err))
                try:
                    await page.goto(f"http://127.0.0.1:{port}/#{token}")
                    await page.locator("#key-gemini").fill("fixture-credential")
                    await page.locator("#save").click()
                    await page.locator("[data-mode=vm]").click()
                    assert not await page.locator("#target").is_visible()
                    await page.locator("#boot").click()
                    screen = page.locator("#display")
                    await screen.wait_for(timeout=300000)
                    await page.wait_for_function(
                        "document.querySelector('#display').naturalWidth === 1024"
                    )
                    print("Live guest booted via the console", flush=True)
                    old = await screen.get_attribute("src")
                    await page.locator("#guestText").fill("Manual input")
                    await page.locator("#typeGuest").click()
                    await page.wait_for_function(
                        "old=>document.querySelector('#display').src!==old", arg=old, timeout=90000
                    )
                    print("Manual input changed the guest frame", flush=True)
                    await page.locator("#prompt").fill("Type VISION works into the editor.")
                    await page.locator("#run").click()
                    print("VM task submitted from the console", flush=True)
                    assert await page.locator("#approval").input_value() == "task"
                    outcome = page.get_by_text("Guest task completed", exact=False).first
                    await (
                        outcome.or_(page.get_by_text("Task interrupted", exact=True))
                        .or_(page.get_by_text("Review the next action", exact=True))
                        .first.wait_for(timeout=325000)
                    )
                    if not await outcome.is_visible():
                        raise AssertionError((await page.locator("#detail").inner_text())[:1200])
                    await page.locator(".vm-result img[src]").wait_for()
                    assert len(frames) == 3 and frames[1] != frames[2]
                    print(
                        "Live VM screenshots, no repeated approvals, input and final frame passed.",
                        flush=True,
                    )
                    assert "VM closed" not in await page.locator(".vm-result").inner_text()
                    await page.get_by_role("button", name="Return to live desktop").click()
                    await page.wait_for_function(
                        "last=>document.querySelector('#display').src===last",
                        arg="data:image/png;base64," + base64.b64encode(frames[-1]).decode(),
                    )
                    page.on("dialog", lambda dialog: dialog.accept())
                    await page.locator("#endGuest").click()
                    await page.locator("#boot").wait_for()
                    print("Verified live desktop retention and explicit shutdown", flush=True)
                finally:
                    await browser.close()
        finally:
            service.should_exit = True
            await worker


if __name__ == "__main__":
    asyncio.run(exercise())
