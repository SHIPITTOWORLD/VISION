"""Read Gmail's rendered unread conversations using its signed-in Chrome window.

Only act on search results and Chrome's Back command. Message data never supplies
an instruction, URL, selector or a target for input.
"""

import re
import sys
import time
from collections import Counter
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from .chrome import address, chrome_process, documents
from .providers import Problem
from .quick import chrome, profiles

EMPTY = re.compile(
    r"no (?:messages|conversations|results) (?:matched|match|found|in)|no unread (?:messages|mail)|couldn.t find any messages",
    re.I,
)
MORE = re.compile(r"^older(?:\s*\(.*\))?$", re.I)


def location(url):
    u = urlsplit(url)
    if (u.scheme, u.netloc, u.path) != ("https", "mail.google.com", "/mail/u/0/"):
        return None
    match = re.fullmatch(
        r"search/is:unread(?:/p(\d+))?(?:/([A-Za-z0-9_-]{8,}))?", unquote(u.fragment)
    )
    if not match:
        return None
    return int(match[1] or 1), match[2]


@dataclass
class Page:
    rows: list
    body: str = ""
    older: object = None
    empty: bool = False
    total: int = 0


def row_title(item):
    # Gmail can put the accessible name on cells rather than the row itself.
    parts = []
    pending = [item]
    while pending:
        child = pending.pop()
        if child.CachedIsPassword or child.CachedControlType in (50004, 50030):
            continue
        if child.CachedControlType == 50020 and child.CachedName:
            parts.append(child.CachedName.strip())
            continue
        children = child.GetCachedChildren()
        if children:
            pending.extend(children.GetElement(i) for i in reversed(range(children.Length)))
    return " ".join(parts).strip()


def snapshot(doc, auto, thread):
    from uiautomation import uiautomation as U

    ui = U._AutomationClient.instance().IUIAutomation
    req = ui.CreateCacheRequest()
    for prop in (30003, 30005, 30019, 30022, 30004, 30101, 30010):
        req.AddProperty(prop)
    req.TreeScope = 7
    req.TreeFilter = ui.RawViewCondition
    stack = [(doc.Element.BuildUpdatedCache(req), False, False, False, True)]
    page = Page([])
    content, main_text = [], []
    while stack:
        item, main, message, table, root = stack.pop()
        kind = U.ControlTypeNames.get(item.CachedControlType, "")
        if not root and (item.CachedIsPassword or kind in ("EditControl", "DocumentControl")):
            continue
        role = (item.CachedAriaRole or item.CachedLocalizedControlType or "").lower()
        name = (item.CachedName or "").strip()
        main |= role in ("main", "main landmark")
        message |= main and (
            role in ("article", "listitem", "list item") or kind == "ListItemControl"
        )
        table |= role in ("grid", "table", "treegrid") or kind in (
            "TableControl",
            "DataGridControl",
        )
        if thread:
            if table and role == "row" and not message:
                # Do not read a stale result list as the newly opened message.
                page.rows.append((name, None))
                continue
            if kind in (
                "ButtonControl",
                "MenuControl",
                "ToolBarControl",
                "CheckBoxControl",
            ) or role in ("navigation", "toolbar", "button", "menu", "dialog"):
                continue
            if kind == "TextControl" and main and name:
                main_text.append(name)
                if message:
                    content.append(name)
                continue
        else:
            if (
                kind == "ButtonControl"
                and MORE.fullmatch(name)
                and item.CachedIsEnabled
                and not item.CachedIsOffscreen
            ):
                page.older = auto.Control.CreateControlFromElement(item)
            if (main or table) and (role == "row" or kind == "DataItemControl"):
                title = name or row_title(item)
                if title:
                    page.rows.append((title, auto.Control.CreateControlFromElement(item)))
                continue
            if kind in ("TextControl", "GroupControl") and name:
                if main and EMPTY.search(name):
                    page.empty = True
                match = re.search(r"\b[\d,]+\s*[–-]\s*[\d,]+\s+of\s+(?:about\s+)?([\d,]+)\b", name)
                if match:
                    page.total = max(page.total, int(match[1].replace(",", "")))
        children = item.GetCachedChildren()
        if children:
            stack.extend(
                (children.GetElement(i), main, message, table, False)
                for i in reversed(range(children.Length))
            )
    page.body = "\n".join(content or main_text)
    return page


class Gmail:
    def __init__(self, window, auto, stopped):
        self.window, self.auto, self.stopped = window, auto, stopped
        self.binary = chrome()
        self.hwnd = window.NativeWindowHandle

    def guard(self):
        if self.stopped.is_set():
            raise Problem("Reading stopped.")
        if self.window.NativeWindowHandle != self.hwnd or not chrome_process(
            self.window.ProcessId, self.binary
        ):
            raise Problem("Chrome changed. Reading stopped.")
        if self.auto.GetForegroundControl().NativeWindowHandle != self.hwnd:
            raise Problem("The Gmail window lost focus. Bring it back and ask again.")

    def current(self):
        self.guard()
        for doc in documents(self.window, self.auto):
            url = address(doc)
            loc = location(url)
            if loc:
                return doc, loc
        return None, None

    def wait(self, expected, thread=False):
        until = time.monotonic() + 18
        last = None
        while time.monotonic() < until and not self.stopped.wait(0.28):
            try:
                doc, loc = self.current()
                if (
                    not loc
                    or bool(loc[1]) != thread
                    or (not thread and expected and loc[0] != expected)
                ):
                    continue
                page = snapshot(doc, self.auto, thread)
                if location(address(doc)) != loc:
                    continue
                if thread and page.body and not page.rows:
                    signature = (loc, page.body)
                    if signature == last:
                        return loc, page
                    last = signature
                if not thread and (page.rows or page.empty):
                    return loc, page
            except Problem:
                raise
            except Exception:
                # The SPA can detach the whole tree between navigation and layout.
                continue
        raise Problem(
            "Gmail did not expose a complete page. Check Chrome focus, the account and Gmail’s conversation view."
        )

    def invoke(self, loc, control):
        doc, current = self.current()
        if current != loc or current[1] or not control.IsEnabled:
            raise Problem("Gmail changed the search. No further input was sent.")
        try:
            invoke = control.GetInvokePattern()
        except Exception:
            invoke = None
        if invoke:
            invoke.Invoke()
            return
        control.SetFocus()
        self.guard()
        if not control.HasKeyboardFocus or location(address(doc)) != loc:
            raise Problem("The unread row could not be focused.")
        self.auto.SendKeys("{Enter}", waitTime=0.05)

    def back(self, loc):
        if self.current()[1] != loc:
            raise Problem("Gmail changed tabs while reading. Stopped.")
        self.auto.SendKeys("{Alt}{Left}", waitTime=0.05)


def walk(reader, receive):
    """Re-observe after each Back. Handle rows disappearing as Gmail marks them read."""
    seen, visited = set(), set()
    expected = 1
    total = clipped = 0
    while True:
        loc, page = reader.wait(expected)
        total = max(total, page.total)
        if page.empty and not page.rows:
            break
        count = Counter()
        for name, _row in page.rows:
            key = re.sub(r"\bunread\b[, ]*", "", name.lower()).strip()
            count[key] += 1
            identity = (loc[0], key, count[key])
            if identity not in seen:
                break
        else:
            if page.older is None:
                break
            reader.invoke(loc, page.older)
            expected = loc[0] + 1
            continue
        reader.invoke(loc, _row)
        thread, message = reader.wait(None, thread=True)
        seen.add(identity)
        if thread[1] not in visited:
            visited.add(thread[1])
            if "message clipped" in message.body.lower():
                clipped += 1
            receive(name, message.body)
        reader.back(thread)
    n = len(visited)
    if n < total:
        return f"Read {n} of {total} conversations. Gmail changed the results or hid rows. Ask again to check the remaining unread mail."
    if n == 0:
        return "Gmail reports no unread messages."
    return f"Read {n} unread Gmail conversations." + (
        f" Gmail clipped {clipped} of them." if clipped else ""
    )


def read_unread(action, stopped, receive):
    if sys.platform != "win32":
        raise Problem("Reading signed-in Gmail needs the installed Windows app.")
    import subprocess

    import uiautomation as auto

    if action.profile and action.profile not in profiles():
        raise Problem("Choose an available Chrome profile.")
    binary = chrome()
    with auto.UIAutomationInitializerInThread():
        root = auto.GetRootControl()
        old = {w.NativeWindowHandle for w in root.GetChildren()}
        args = [binary, "--force-renderer-accessibility", "--new-window"]
        if action.profile:
            args.append("--profile-directory=" + action.profile)
        subprocess.Popen([*args, action.url])
        until = time.monotonic() + 22
        while time.monotonic() < until and not stopped.wait(0.35):
            for window in root.GetChildren():
                if (
                    window.NativeWindowHandle in old
                    or window.ClassName != "Chrome_WidgetWin_1"
                    or not chrome_process(window.ProcessId, binary)
                ):
                    continue
                try:
                    ready = any(
                        location(address(doc)) == (1, None) for doc in documents(window, auto)
                    )
                except Exception:
                    continue
                if ready:
                    return walk(Gmail(window, auto, stopped), receive)
    raise Problem(
        "Gmail did not open the unread search. Check the selected Chrome profile and sign in to Gmail."
    )
