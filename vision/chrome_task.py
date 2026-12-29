"""Operate a newly opened Chrome window through Windows accessibility only."""

import asyncio
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

from .actions import Click, Fill, KeyPress, Observation
from .browser import STALE, NotDispatched, Problem, public_origin
from .chrome import (
    address,
    attach_file,
    chrome,
    chrome_process,
    documents,
    fill_contact,
    matching_page,
    profiles,
    read_tree,
    resumes,
)
from .windows import Windows


class ChromeTask(Windows):
    def __init__(self, action, req):
        super().__init__(action.url)
        self.action = action
        self.contact = req.contact.model_dump() if req.contact else {}
        if req.contact and req.contact.first and req.contact.last:
            self.contact["full"] = f"{req.contact.first} {req.contact.last}"
        self.resume = req.resume
        self.notes = []
        self.prepared = set()

    async def start(self):
        if not await public_origin(self.target):
            raise Problem("Use a public HTTPS address without credentials.")
        await super().start()

    def _bind(self):
        from .engines.openultron import desktop  # noqa: I001

        import uiautomation as auto

        self.driver = desktop
        self.binary = chrome()
        if self.resume and self.resume not in resumes():
            raise Problem("Select an existing résumé in Downloads.")
        with auto.UIAutomationInitializerInThread():
            root = auto.GetRootControl()
            before = {w.NativeWindowHandle for w in root.GetChildren()}
            args = [self.binary, "--new-window", "--force-renderer-accessibility"]
            if self.action.profile:
                if self.action.profile not in profiles():
                    raise Problem("That Chrome profile is unavailable.")
                args.append("--profile-directory=" + self.action.profile)
            if self.stopped.is_set():
                return
            subprocess.Popen([*args, self.target])
            deadline = time.monotonic() + 35
            while time.monotonic() < deadline and not self.stopped.wait(0.3):
                for w in root.GetChildren():
                    try:
                        if (
                            w.NativeWindowHandle in before
                            or w.ClassName != "Chrome_WidgetWin_1"
                            or not chrome_process(w.ProcessId, self.binary)
                        ):
                            continue
                        for doc in documents(w, auto):
                            url = address(doc)
                            if self.accept(url) and (
                                self.action.kind != "application" or matching_page(url, self.target)
                            ):
                                self.handle, self.pid = w.NativeWindowHandle, w.ProcessId
                                return
                    except Exception:
                        continue
        raise Problem(
            "Chrome opened, but I couldn't verify the new tab. Check its sign-in and use the final job URL."
        )

    def accept(self, url):
        a, b = urlsplit(url), urlsplit(self.target)
        return a.scheme == "https" and a.netloc == b.netloc and bool(a.hostname)

    def current(self, auto):
        win = auto.ControlFromHandle(self.handle)
        if not win or win.ProcessId != self.pid or not chrome_process(win.ProcessId, self.binary):
            raise Problem("The original Chrome window closed.")
        docs = [d for d in documents(win, auto) if self.accept(address(d))]
        if len(docs) == 1 and self.accept(address(docs[0])):
            return win, docs[0]
        raise NotDispatched("Return to the task tab in the original Chrome window.")

    def snapshot(self, auto):
        win, doc = self.current(auto)
        url = address(doc)
        controls, lines, buttons = [], [], []
        rows, fields = read_tree(doc, auto, controls=controls, lines=lines, attachments=buttons)
        if address(doc) != url or self.stopped.is_set():
            raise NotDispatched(STALE)
        return win, doc, url, controls, lines, buttons, fields

    async def observe(self):
        return await self._worker(self._read)

    async def _worker(self, fn):
        task = asyncio.create_task(asyncio.to_thread(fn))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            self.stopped.set()
            await asyncio.gather(task, return_exceptions=True)
            raise

    @staticmethod
    def label(item):
        kind, name, _ = item
        return f"{kind} {name[:160] or '(unlabelled)'}"

    def _read(self):
        import uiautomation as auto

        with auto.UIAutomationInitializerInThread():
            for i in range(24):
                try:
                    win, doc, url, controls, lines, buttons, fields = self.snapshot(auto)
                    if controls or lines or i >= 15:
                        break
                except Exception as exc:
                    if i == 23:
                        raise Problem(
                            "I lost the task page. Return to the same site in the original Chrome window."
                        ) from exc
                if self.stopped.wait(0.3):
                    raise Problem("Task stopped.")
            if self.action.kind == "application" and matching_page(url, self.target):
                pending = {k: v for k, v in self.contact.items() if v and k not in self.prepared}
                if pending and fields:
                    # Never replay a partially dispatched batch on a page redraw.
                    self.prepared.update(k for k, c in fields if k in pending)
                    written = fill_contact(doc, url, fields, pending, self.stopped)
                    if written:
                        display = {
                            "first": "first name",
                            "last": "last name",
                            "full": "full name",
                            "linkedin": "LinkedIn",
                        }
                        self.notes.append(
                            "Completed fields\n" + ", ".join(display.get(k, k) for k in written)
                        )
                if self.resume and buttons:
                    name, self.resume = self.resume, ""
                    ok = name in resumes() and attach_file(
                        win, doc, url, buttons, Path.home() / "Downloads" / name, self.stopped
                    )
                    self.notes.append(
                        "Résumé chosen. Verify it."
                        if ok
                        else "Please check the résumé picker manually."
                    )
                    self.stopped.wait(0.6)
                    win, doc, url, controls, lines, buttons, fields = self.snapshot(auto)
            self.url = url
            self.labels = [self.label(c) for c in controls]
            labels = self.labels.copy()
            focused = ""
            self.focus = None
            for i, (kind, _name, ctrl) in enumerate(controls):
                try:
                    if ctrl.HasKeyboardFocus:
                        focused = labels[i]
                        self.focus = i
                        labels[i] += " [focused]"
                    if kind in {"Edit", "CheckBox", "ComboBox", "RadioButton"}:
                        if ctrl.IsRequiredForForm:
                            labels[i] += " [required]"
                        if (
                            kind in {"Edit", "ComboBox"}
                            and ctrl.GetValuePattern().Value
                            or kind == "CheckBox"
                            and ctrl.GetTogglePattern().ToggleState == 1
                            or kind == "RadioButton"
                            and ctrl.GetSelectionItemPattern().IsSelected
                        ):
                            labels[i] += " [filled]"
                except Exception:
                    continue
            text = "\n".join([doc.Name, " · ".join(self.notes), *lines])
            if self.resume:
                text = "Résumé selected but no verified file field found yet.\n" + text
            return Observation(
                text[:12000],
                labels,
                url=url,
                live=True,
                editable=focused.startswith("Edit "),
                focus_label=focused,
            )

    async def execute(self, action, observed):
        await super().execute(action, observed)
        await asyncio.sleep(0.45)

    def _apply(self, action):
        import uiautomation as auto

        with auto.UIAutomationInitializerInThread():
            if self.stopped.is_set() or not self.driver.focus(self.handle):
                raise NotDispatched("Chrome needs focus.")
            win, doc, url, controls, *_ = self.snapshot(auto)
            if url != self.url or self.labels != [self.label(c) for c in controls]:
                raise NotDispatched(STALE)
            idx = (
                action.index
                if isinstance(action, Fill)
                else int(action.target.ref[2:]) - 1
                if isinstance(action, Click)
                else self.focus
            )

            def guard():
                if (
                    self.stopped.is_set()
                    or self.driver._user32.GetForegroundWindow() != self.handle
                    or address(doc) != url
                ):
                    raise NotDispatched(STALE)

            self.driver.HALT = lambda: (
                self.stopped.is_set()
                or self.driver._user32.GetForegroundWindow() != self.handle
                or bool(self.driver._user32.GetAsyncKeyState(0x1B) & 0x8000)
            )
            guard()
            if idx is None:
                if isinstance(action, KeyPress) and action.key in ("pageup", "pagedown"):
                    doc.SetFocus()
                    guard()
                    self.driver.press(action.key)
                    return
                raise NotDispatched("Focus a page control first.")
            kind, name, ctrl = controls[idx]
            if ctrl.IsPassword or not ctrl.IsEnabled or " ".join(ctrl.Name.split()) != name:
                raise NotDispatched(STALE)
            guard()
            if isinstance(action, Click):
                if kind in ("Edit", "ComboBox"):
                    ctrl.SetFocus()
                elif kind == "ListItem":
                    ctrl.GetSelectionItemPattern().Select()
                elif kind == "CheckBox":
                    ctrl.GetTogglePattern().Toggle()
                elif kind == "RadioButton":
                    ctrl.GetSelectionItemPattern().Select()
                else:
                    ctrl.GetInvokePattern().Invoke()
            elif isinstance(action, KeyPress):
                if not ctrl.HasKeyboardFocus:
                    raise NotDispatched(STALE)
                self.driver.press(action.key)
            else:
                if kind != "Edit" or (not isinstance(action, Fill) and not ctrl.HasKeyboardFocus):
                    raise NotDispatched("Choose an empty text field.")
                pattern = ctrl.GetValuePattern()
                if not pattern or pattern.IsReadOnly or pattern.Value:
                    raise NotDispatched("This field is read-only or already populated.")
                guard()
                pattern.SetValue(action.text)
                if pattern.Value != action.text:
                    raise Problem("Chrome could not verify the field after input. Check the form.")
