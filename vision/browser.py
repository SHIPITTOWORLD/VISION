"""Disposable Chromium, with top-level navigation pinned to the requested origin."""

import asyncio
import ipaddress
import shutil
import socket
import sys
from urllib.parse import urlsplit

from playwright.async_api import Error, async_playwright

from .actions import KEYS, Click, KeyPress, Observation
from .engines.openultron.browser import _browser_binary
from .providers import Problem

# Capture actual handles and their labels together. Never re-target an index on a new page.
SELECTOR = 'a[href],button,input,textarea,[role="button"],[role="link"],[role="textbox"],summary'
LABEL = """e => {
  const info = [e.type || e.getAttribute('role') || e.localName,
    e.getAttribute('aria-label') || e.innerText || e.placeholder || e.title ||
    e.labels?.[0]?.innerText || e.name || '', e.href || ''];
  return info.join(' ').trim().replace(/\\s+/g,' ').slice(0,200);
}"""
SENSITIVE = """e => !e || /password|one-time-code|cc-|credit.?card|passcode|cvv|\\bpin\\b|\\botp\\b/i
.test([e.type,e.autocomplete,e.name,e.id,e.placeholder,e.getAttribute('aria-label')].join(' '))"""
STALE = "The target changed before approval. Start a new task after checking the page."


async def public_origin(url):
    try:
        loc = urlsplit(url)
        if (
            loc.scheme != "https"
            or not loc.hostname
            or loc.username is not None
            or loc.port not in (443, None)
            or "\\" in url
            or any(c.isspace() for c in url)
        ):
            return None
        ips = await asyncio.get_running_loop().getaddrinfo(
            loc.hostname, 443, type=socket.SOCK_STREAM
        )
        if ips and all(ipaddress.ip_address(row[4][0]).is_global for row in ips):
            return loc.hostname.encode("idna").decode()
    except (ValueError, OSError, UnicodeError):
        return None


def browser_options(chromium):
    from pathlib import Path

    # Ubuntu grants the installed browser sandbox permissions via its AppArmor profile.
    if sys.platform.startswith("linux") and shutil.which("google-chrome"):
        return {"executable_path": shutil.which("google-chrome")}
    if Path(chromium.executable_path).exists():
        return {}
    result = _browser_binary()
    if "executable_path" in result and "channel" not in result:
        return result
    if shutil.which("google-chrome") or Path("/Applications/Google Chrome.app").exists():
        return {"channel": "chrome"}
    return {"channel": "msedge"}


class Browser:
    def __init__(self, target):
        self.target = target
        self.engine = self.browser = None

    async def start(self):
        self.origin = await public_origin(self.target)
        if not self.origin:
            raise Problem("Use a public HTTPS page without credentials on port 443.")
        self.engine = await async_playwright().start()
        try:
            self.browser = await self.engine.chromium.launch(
                chromium_sandbox=True, **browser_options(self.engine.chromium)
            )
        except Error:
            raise Problem(
                "Chromium could not start. Run uv run playwright install chromium and check sandbox support."
            ) from None
        context = await self.browser.new_context(accept_downloads=False, service_workers="block")
        context.set_default_timeout(6000)
        self.page = await context.new_page()
        await context.route("**/*", self._route)
        await context.route_web_socket("**/*", lambda ws: ws.close())
        context.on("page", lambda other: other.close())
        try:
            response = await self.page.goto(
                self.target, wait_until="domcontentloaded", timeout=30000
            )
            if response is None or not response.ok:
                raise Problem("Page unavailable. Check its address or access requirements.")
        except Error:
            raise Problem(
                "Could not load this page. Use the final HTTPS address after redirects."
            ) from None

    async def _route(self, route):
        req = route.request
        origin = await public_origin(req.url)
        if not origin or (req.is_navigation_request() and origin != self.origin):
            await route.abort()
        else:
            await route.continue_()

    async def observe(self):
        await asyncio.sleep(0.45)
        if await public_origin(self.page.url) != self.origin:
            raise Problem("The page left the selected site.")
        self.url = self.page.url
        self.focused = await self.page.evaluate_handle("document.activeElement")
        refs = await self.page.query_selector_all(SELECTOR)
        self.controls = []
        labels = []
        for ref in refs[:250]:
            if not await ref.is_visible() or not await ref.is_enabled():
                continue
            if await ref.evaluate(SENSITIVE):
                continue
            label = await ref.evaluate(LABEL)
            self.controls.append(ref)
            labels.append(label)
            if len(labels) == 90:
                break
        text = await self.page.locator("body").inner_text()
        return Observation(f"{await self.page.title()} · {self.url}\n{text[:10000]}", labels)

    async def execute(self, action, observed):
        if self.page.url != self.url:
            raise Problem(STALE)
        if isinstance(action, Click):
            i = int(action.target.ref[2:]) - 1
            el = self.controls[i]
            if await el.evaluate(LABEL) != observed.labels[i] or await el.evaluate(SENSITIVE):
                raise Problem(STALE)
            await el.click()
            return
        if not await self.focused.evaluate("e => e === document.activeElement"):
            raise Problem(STALE)
        if await self.focused.evaluate(SENSITIVE):
            raise Problem("Input blocked in a sensitive field.")
        if isinstance(action, KeyPress):
            await self.page.keyboard.press(KEYS[action.key])
        else:
            if not await self.focused.evaluate(
                "e => e.matches('input,textarea') || e.isContentEditable"
            ):
                raise Problem("No editable field is focused.")
            await self.page.keyboard.insert_text(action.text)

    async def close(self, status):
        try:
            if self.browser:
                await self.browser.close()
        finally:
            if self.engine:
                await self.engine.stop()
