"""Disposable Chromium, with top-level navigation pinned to the requested origin."""

import asyncio
import ipaddress
import shutil
import socket
import sys
from urllib.parse import urlsplit

from playwright.async_api import Error, async_playwright
from playwright.async_api import TimeoutError as BrowserTimeout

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
STALE = "The page changed before input. Refresh the controls before acting."


class NotDispatched(Problem):
    """A preflight failed. The model can inspect the page again without duplicating input."""


# One browser-side pass captures both labels and the *same* DOM node references.
# Clicking still validates the original handle immediately before dispatch.
CAPTURE = (
    """() => {
  const sensitive = """
    + SENSITIVE
    + """;
  const label = """
    + LABEL
    + """;
  const controls = [], labels = [], roles = [];
  for (const e of document.querySelectorAll(`{{selector}}`)) {
    if (e.matches(':disabled,[aria-disabled=true],input[type=file],input[type=hidden]') ||
        sensitive(e) || !e.getClientRects().length || getComputedStyle(e).visibility !== 'visible') continue;
    controls.push(e); labels.push(label(e));
    const kind = e.localName==='a' ? 'a' : e.localName==='button' && !e.form ? 'button' : (e.type || e.getAttribute('role') || e.localName);
    roles.push([kind,e.href || '']);
    if (controls.length>=120) break;
  }
  const f=document.activeElement;
  return { controls, focused:f, data: {labels, roles, url:location.href,
    title:document.title, text:document.body?.innerText.slice(0,10000)||'',
    editable: !!f && !sensitive(f) && f.matches('textarea,input[type=text],input:not([type]),input[type=email],input[type=url],input[type=tel],input[type=search]'),
    focus: !f || f===document.body || sensitive(f) ? '' : label(f)
  }};
}""".replace("{{selector}}", SELECTOR)
)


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
        self.bundle = None
        self.allowed = set()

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
        context.set_default_timeout(8500)
        self.page = await context.new_page()
        await context.route("**/*", self._route)
        await context.route_web_socket("**/*", lambda ws: ws.close())
        self.allowed.add(self.origin)
        self.pages = [self.page]
        context.on("page", self.pages.append)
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
        if not origin or (req.is_navigation_request() and origin not in self.allowed):
            await route.abort()
        else:
            await route.continue_()

    async def observe(self):
        for _ in range(3):
            try:
                # A real link may open a new tab. Keep its opener available when it closes.
                self.pages[:] = [page for page in self.pages if not page.is_closed()]
                if not self.pages:
                    raise Problem("The site closed its last tab.")
                self.page = self.pages[-1]
                await self.page.wait_for_load_state("domcontentloaded", timeout=5000)
                await self.page.locator("body").wait_for(state="attached", timeout=5000)
                origin = await public_origin(self.page.url)
                if origin not in self.allowed:
                    raise Problem("The page left the selected site.")
                self.origin = origin
                if self.bundle:
                    await self.bundle.dispose()
                self.bundle = await self.page.evaluate_handle(CAPTURE)
                data = await self.bundle.evaluate("o=>o.data")
                if (
                    urlsplit(data["url"]).hostname != self.origin
                    or urlsplit(data["url"]).scheme != "https"
                ):
                    raise Problem("The page left the selected site.")
                self.url = data["url"]
                return Observation(
                    f"{data['title']} · {self.url}\n{data['text']}",
                    data["labels"],
                    roles=data["roles"],
                    url=self.url,
                    editable=data["editable"],
                    focus_label=data["focus"],
                )
            except Error:
                await asyncio.sleep(0.25)
        raise Problem(
            "The page kept navigating or had no readable content. Check its address and sign-in requirements."
        )

    async def execute(self, action, observed):
        try:
            await self._execute(action, observed)
            await asyncio.sleep(0.18)
        except BrowserTimeout:
            raise Problem(
                "The page did not respond after input. Check the result before trying again. VISION did not repeat it."
            ) from None
        except Error:
            raise Problem(
                "The page changed during input. Check what happened before retrying."
            ) from None

    async def _execute(self, action, observed):
        if self.page.url != self.url:
            raise NotDispatched(STALE)
        if isinstance(action, Click):
            i = int(action.target.ref[2:]) - 1
            el = (await self.bundle.evaluate_handle("(o,i)=>o.controls[i]", i)).as_element()
            if not el or not await el.evaluate("e=>e.isConnected"):
                raise NotDispatched(STALE)
            if await el.evaluate(LABEL) != observed.labels[i] or await el.evaluate(SENSITIVE):
                raise NotDispatched(STALE)
            try:
                await el.click(trial=True, timeout=2600)
            except Error:
                raise NotDispatched(
                    f"Control #{i + 1} was blocked or moved. Look for a dialog or another route."
                ) from None
            if (
                self.page.url != self.url
                or await el.evaluate(LABEL) != observed.labels[i]
                or await el.evaluate(SENSITIVE)
            ):
                raise NotDispatched(STALE)
            if i < len(observed.roles) and observed.roles[i][0] == "a":
                href = observed.roles[i][1]
                if href and not href.lower().startswith("javascript:"):
                    if await el.evaluate("e=>e.href") != href:
                        raise NotDispatched(STALE)
                    destination = await public_origin(href)
                    if not destination:
                        raise Problem("Only public HTTPS links can open here.")
                    self.allowed.add(destination)
            await el.click()
            return
        self.focused = await self.bundle.get_property("focused")
        if not await self.focused.evaluate("e => e === document.activeElement"):
            raise NotDispatched(STALE)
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
