"""Signed-in Chrome tasks use Windows accessibility on one newly opened window.

No remote debugging port, cookie access or credential/extension storage.
"""

import ctypes
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .providers import Problem
from .quick import JOBS, chrome, launch, profiles

FIELDS = {
    "first name": "first",
    "name": "full",
    "full name": "full",
    "current location": "location",
    "current company": "company",
    "portfolio": "portfolio",
    "portfolio url": "portfolio",
    "linkedin": "linkedin",
    "linkedin url": "linkedin",
    "linkedin profile url": "linkedin",
    "last name": "last",
    "email": "email",
    "email address": "email",
    "phone": "phone",
    "phone number": "phone",
    "linkedin profile": "linkedin",
}
PROPS = [30003, 30005, 30019, 30022, 30004]  # type, name, password, offscreen, local role


def field_key(label):
    name = " ".join(label.lower().strip(" *:").split())
    return FIELDS.get(name.removesuffix(" (required)").rstrip("* "))


def matching_page(actual, wanted):
    try:
        a, b = urlsplit(actual), urlsplit(wanted)
        if a.scheme != "https" or a.netloc != b.netloc or b.scheme != "https":
            return False

        def posting_query(url):
            return {
                key: value
                for key, value in parse_qs(url.query, keep_blank_values=True).items()
                if not key.lower().startswith("utm_")
                and key.lower() not in {"gh_src", "lever-source"}
            }

        if b.hostname in {"jobs.lever.co", "jobs.eu.lever.co", "jobs.ashbyhq.com"}:
            base = b.path.rstrip("/")
            return a.path.rstrip("/") in {
                base,
                base + "/apply",
                base + "/application",
            } and posting_query(a) == posting_query(b)
        if b.hostname in JOBS:
            return a.path == b.path and posting_query(a) == posting_query(b)
        if b.hostname == "mail.google.com":
            return a.path == b.path and a.fragment == b.fragment
        return b.hostname == "outlook.live.com" and a.path.startswith("/mail/0/inbox")
    except ValueError:
        return False


def documents(window, auto):
    """Only top-level documents. Ignore tabs in the background and nested frames."""
    stack = [window]
    for _ in range(600):
        if not stack:
            break
        elem = stack.pop()
        if elem.ControlTypeName == "DocumentControl":
            if not elem.IsOffscreen:
                yield elem
            continue
        if elem.ControlTypeName not in ("ToolBarControl", "TabControl", "MenuBarControl"):
            stack.extend(reversed(elem.GetChildren()))


def address(doc):
    try:
        return doc.GetValuePattern().Value
    except Exception:
        return ""


def read_tree(doc, auto, *, attachments=None, controls=None, lines=None):
    from uiautomation import uiautomation as U

    iu = U._AutomationClient.instance().IUIAutomation
    req = iu.CreateCacheRequest()
    for prop in PROPS:
        req.AddProperty(prop)
    req.TreeScope = 7
    req.TreeFilter = iu.RawViewCondition
    root = doc.Element.BuildUpdatedCache(req)
    stack = [(root, 0)]
    rows = []
    fields = []
    in_resume = False
    while stack:
        entry, level = stack.pop()
        kind = U.ControlTypeNames.get(entry.CachedControlType, "")
        if level and (kind == "DocumentControl" or entry.CachedIsPassword):
            continue
        role = (entry.CachedLocalizedControlType or "").lower()
        name = " ".join((entry.CachedName or "").split())
        if (
            lines is not None
            and kind in ("TextControl", "HeadingControl")
            and name
            and len(lines) < 300
        ):
            if not lines or name != lines[-1]:
                lines.append(name[:500])
        if (
            controls is not None
            and len(controls) < 240
            and kind
            in {
                "HyperlinkControl",
                "ButtonControl",
                "EditControl",
                "CheckBoxControl",
                "RadioButtonControl",
                "ComboBoxControl",
                "ListItemControl",
                "TabItemControl",
                "MenuItemControl",
            }
            and not re.search(
                r"password|one.time.code|passcode|credit.card|\b(?:pin|otp|cvv|ssn)\b", name, re.I
            )
        ):
            controls.append(
                (kind.removesuffix("Control"), name, auto.Control.CreateControlFromElement(entry))
            )
        if attachments is not None:
            clean = name.strip(" *:").lower().removesuffix(": no file chosen")
            if kind == "TextControl" and clean:
                if re.fullmatch(r"(?:r[eé]sum[eé]|cv)(?:\s*/\s*cv)?", clean):
                    in_resume = True
                elif "cover letter" in clean:
                    in_resume = False
            if kind == "ButtonControl" and (
                re.fullmatch(r"(?:attach |upload )?(?:r[eé]sum[eé]|cv)(?:\s*/\s*cv)?", clean)
                or (in_resume and clean in {"attach", "choose file", "browse", "upload"})
            ):
                attachments.append(auto.Control.CreateControlFromElement(entry))
                in_resume = False
        if kind == "EditControl" and field_key(name):
            fields.append((field_key(name), auto.Control.CreateControlFromElement(entry)))
        if not entry.CachedIsOffscreen and (
            kind in ("DataItemControl", "ListItemControl") or role == "row"
        ):
            if len(name) >= 12 and name not in rows:
                rows.append(name[:300])
        children = entry.GetCachedChildren()
        if children:
            stack.extend(
                (children.GetElement(i), level + 1) for i in reversed(range(children.Length))
            )
    return rows, fields


def fill_contact(doc, url, fields, contact, stopped):
    written = []
    for key, control in fields:
        if stopped.is_set() or not matching_page(address(doc), url):
            break
        value = contact.get(key)
        if not value or key in written or control.IsPassword or field_key(control.Name) != key:
            continue
        pattern = control.GetValuePattern()
        if pattern and not pattern.IsReadOnly and not pattern.Value:
            pattern.SetValue(value)
            if pattern.Value == value:
                written.append(key)
    return written


def chrome_process(pid, binary):
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = wintypes.HANDLE(kernel.OpenProcess(0x1000, False, pid))
    if not handle:
        return False
    try:
        path = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(path))
        ok = kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(length))
        return bool(ok and os.path.samefile(path.value, binary))
    finally:
        kernel.CloseHandle(handle)


def attach_file(window, doc, url, buttons, path, stopped):
    """Only use a uniquely labelled résumé picker owned by the verified Chrome window."""
    if len(buttons) != 1 or stopped.is_set() or not matching_page(address(doc), url):
        return False
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetWindow.restype = ctypes.c_void_p
    owner = window.NativeWindowHandle

    def dialogs():
        result = []

        def visit(element, depth):
            if depth > 2:
                return
            if (
                element.ClassName == "#32770"
                and user.GetWindow(ctypes.c_void_p(element.NativeWindowHandle), 4) == owner
            ):
                result.append(element)
            if depth == 0:
                for child in element.GetChildren():
                    if child.ControlTypeName == "WindowControl":
                        visit(child, 1)

        visit(window, 0)
        return result

    if dialogs():
        return False
    buttons[0].GetInvokePattern().Invoke()
    for _ in range(30):
        if stopped.wait(0.15):
            return False
        choices = dialogs()
        if len(choices) != 1:
            continue
        dialog = choices[0]
        name = dialog.EditControl(AutomationId="1148")
        choose = dialog.ButtonControl(AutomationId="1")
        if not name.Exists(0.5) or not choose.Exists(0.5) or not matching_page(address(doc), url):
            return False
        if stopped.is_set() or not choose.Name.lower().startswith("open"):
            return False
        value = name.GetValuePattern()
        value.SetValue(str(path))
        if value.Value != str(path) or stopped.is_set() or not matching_page(address(doc), url):
            return False
        choose.GetInvokePattern().Invoke()
        return True
    return False


def native_preview(action, contact, stopped, resume=""):
    """Read visible inbox previews or fill exact contact fields. Leave the window open."""
    if sys.platform != "win32":
        return launch(action) + " The profile assistant requires Windows."
    import uiautomation as auto

    binary = chrome()
    if action.profile and action.profile not in profiles():
        raise Problem("The selected profile is unavailable.")
    if resume and resume not in resumes():
        raise Problem("Select a current PDF or DOCX résumé in Downloads.")
    with auto.UIAutomationInitializerInThread():
        top = auto.GetRootControl()
        before = {w.NativeWindowHandle for w in top.GetChildren()}
        args = [binary, "--force-renderer-accessibility", "--new-window"]
        if action.profile:
            args.append("--profile-directory=" + action.profile)
        subprocess.Popen([*args, action.url])
        deadline = time.monotonic() + 17
        hwnd = None
        while time.monotonic() < deadline and not stopped.wait(0.4):
            try:
                candidates = [
                    w
                    for w in top.GetChildren()
                    if w.NativeWindowHandle not in before
                    and w.ClassName == "Chrome_WidgetWin_1"
                    and chrome_process(w.ProcessId, binary)
                    and (hwnd is None or w.NativeWindowHandle == hwnd)
                ]
                for window in candidates:
                    for doc in documents(window, auto):
                        if not matching_page(address(doc), action.url):
                            continue
                        hwnd = window.NativeWindowHandle
                        attachments = []
                        rows, fields = read_tree(doc, auto, attachments=attachments)
                        if not matching_page(address(doc), action.url) or stopped.is_set():
                            break
                        if action.kind == "inbox" and rows:
                            return "Visible inbox previews.\n" + "\n".join(rows)
                        if action.kind == "application" and (fields or attachments):
                            try:
                                completed = fill_contact(doc, action.url, fields, contact, stopped)
                            except Exception:
                                return "The form changed while filling it. Review the open application. Nothing was submitted."
                            note = ""
                            if resume:
                                try:
                                    path = Path.home() / "Downloads" / resume
                                    sent = resume in resumes() and attach_file(
                                        window, doc, action.url, attachments, path, stopped
                                    )
                                    if sent:
                                        note = (
                                            "I chose the résumé in Chrome. Check the attachment. "
                                        )
                                    elif not stopped.is_set():
                                        show_resume(resume)
                                        note = "The résumé control wasn’t clear. I selected your file in Downloads for drag and drop. "
                                except Exception:
                                    note = "Check the résumé attachment in Chrome. I did not retry it. "
                            return (
                                f"Verified the application and filled {len(completed)} empty contact fields. "
                                f"{note}Review any remaining questions in Chrome. Nothing was submitted."
                            )
            except Exception:
                # Chrome replaces its accessibility tree while the document loads.
                continue
    if action.kind == "inbox":
        raise Problem(
            "Opened Chrome, but couldn't read the inbox rows. Check the signed-in account and that Chrome accessibility is enabled. No messages were sent."
        )
    raise Problem(
        "Opened the job link, but couldn't verify an editable application. Check the full link, job ID and sign-in in Chrome. Nothing was submitted."
    )


def resumes():
    """List likely resumes, never read their contents or follow links."""
    root = Path.home() / "Downloads"
    if sys.platform != "win32" or not root.is_dir() or root.is_symlink():
        return []
    try:
        choices = [
            p
            for p in root.iterdir()
            if p.suffix.lower() in (".pdf", ".docx")
            and re.search(r"resume|résumé|(?:^|[^a-z])cv(?:[^a-z]|$)", p.stem, re.I)
            and not p.is_symlink()
            and p.is_file()
        ]
        return [p.name for p in sorted(choices, key=lambda p: p.stat().st_mtime, reverse=True)[:20]]
    except OSError:
        return []


def show_resume(name):
    if name not in resumes():
        raise Problem("Choose a current résumé in Downloads.")
    path = Path.home() / "Downloads" / name
    subprocess.Popen([str(Path(os.environ["SystemRoot"]) / "explorer.exe"), "/select,", str(path)])
