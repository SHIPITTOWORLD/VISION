"""Supervised Windows Pilot for a single window or the desktop app switcher."""

import asyncio
import base64
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from .actions import Click, Hotkey, KeyPress, Observation
from .browser import NotDispatched
from .providers import Problem

PROGRAMS = {
    "Calculator": "System32/calc.exe",
    "Notepad": "System32/notepad.exe",
    "Paint": "System32/mspaint.exe",
    "File Explorer": "explorer.exe",
}


def start_menu():
    """Discover registered apps without evaluating any user or model text."""
    if sys.platform != "win32":
        return {}
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        data = subprocess.run(
            [
                str(ps),
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); ConvertTo-Json -Compress -InputObject @(Get-StartApps | Select-Object Name,AppID)",
            ],
            capture_output=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=True,
        )
        result = {}
        for app in json.loads(data.stdout):
            name, key = app["Name"], app["AppID"]
            if (
                not re.fullmatch(r"[\w .+()&'-]{1,90}", name)
                or not re.fullmatch(r"[\w.!\-{} ]{1,210}", key)
                or re.search(
                    r"uninstall|remove|powershell|command prompt|terminal|registry editor|admin|script|shell|developer console",
                    name,
                    re.I,
                )
            ):
                continue
            result[name] = key if name not in result else None
        return {n: v for n, v in result.items() if v and n not in PROGRAMS}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return {}


def launch_registered(appid):
    exe = Path(os.environ["SystemRoot"]) / "explorer.exe"
    subprocess.Popen([str(exe), "shell:AppsFolder\\" + appid], cwd=exe.parent)


def switchable(win):
    return (
        win.NativeWindowHandle
        and win.Name
        and "VISION ·" not in win.Name
        and win.ControlTypeName == "WindowControl"
        and win.ProcessId != os.getpid()
    )


class Windows:
    def __init__(self, target):
        self.visual = target.lower().startswith("screen:")
        if self.visual:
            target = target.partition(":")[2].strip()
            if not target or target.casefold() == "desktop":
                raise Problem("After Screen: enter the unique title of a single open window.")
        self.target = target
        self.desktop = target.casefold() == "desktop"
        self.handle = None
        self.menu = {}
        self.apps = {}
        self.stopped = threading.Event()

    async def start(self):
        if sys.platform != "win32":
            raise Problem("Windows Pilot requires a Windows desktop.")
        await asyncio.to_thread(self._bind)

    def _bind(self):
        from .engines.openultron import desktop as d  # noqa: I001

        # Initialize UI Automation only after desktop sets COM apartment flags.
        import uiautomation as auto

        with auto.UIAutomationInitializerInThread():
            self.driver = d
            if self.desktop:
                self.apps = start_menu()
                return
            candidates = [
                win
                for win in auto.GetRootControl().GetChildren()
                if self.target.casefold() in win.Name.casefold()
                and win.NativeWindowHandle
                and "VISION ·" not in win.Name
            ]
            if len(candidates) != 1:
                raise Problem("Use a unique part of one open window title, such as Calculator.")
            self.handle = candidates[0].NativeWindowHandle
            self.pid = candidates[0].ProcessId

    def _window(self):
        import uiautomation as auto

        win = auto.ControlFromHandle(self.handle)
        if (
            not win
            or win.ProcessId != self.pid
            or (not self.desktop and self.target.casefold() not in win.Name.casefold())
            or "VISION ·" in win.Name
        ):
            raise Problem("The selected window changed. Check it before continuing.")
        return win

    async def observe(self):
        return await asyncio.to_thread(self._read)

    def _read(self):
        import uiautomation as auto

        d = self.driver
        with auto.UIAutomationInitializerInThread():
            text = "Desktop. Click a Switch or Launch entry first. After launching, switch to the new window."
            labels = []
            if self.handle is not None:
                win = self._window()
                items = d._elements(win)
                if any(e.password for e in d._snapshot(win)):
                    raise Problem("A password control is visible. Pilot stopped.")
                if self.visual:
                    if not d.focus(self.handle):
                        raise Problem("Bring the task window to the front.")
                    from PIL import ImageGrab

                    self.bounds = self._rect(win)
                    img = ImageGrab.grab(window=self.handle)
                    self.pixels = img.size
                    img.thumbnail((1440, 1000))
                    self.size = img.size
                    buf = io.BytesIO()
                    img.save(buf, format="PNG")
                    return Observation(
                        win.Name
                        + " · selected app window. Coordinates are relative to this image.",
                        [],
                        "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
                        *self.size,
                        windows=True,
                    )
                d._SHOWN[self.handle] = items
                text = win.Name + "\n" + "\n".join(d._texts(win))
                labels = [f"{item.type} {item.name[:100]}" for item in items]
            self.menu.clear()
            if self.desktop:
                for win in auto.GetRootControl().GetChildren():
                    if switchable(win) and win.NativeWindowHandle != self.handle:
                        labels.append("Switch to window: " + win.Name[:180])
                        self.menu[len(labels)] = (win.NativeWindowHandle, win.ProcessId, win.Name)
                        if len(self.menu) >= 50:
                            break
                for name, path in PROGRAMS.items():
                    if (Path(os.environ["SystemRoot"]) / path).is_file():
                        labels.append("Launch " + name)
                        self.menu[len(labels)] = name
                for name in sorted(self.apps)[:150]:
                    labels.append("Start app: " + name)
                    self.menu[len(labels)] = name
            return Observation(text, labels, windows=True)

    @staticmethod
    def _rect(win):
        rect = win.BoundingRectangle
        return (rect.left, rect.top, rect.right, rect.bottom)

    def _switch(self, auto, choice):
        if self.stopped.is_set():
            raise Problem("Desktop task stopped.")
        if isinstance(choice, str):
            if choice in self.apps:
                launch_registered(self.apps[choice])
                self.handle = None
                time.sleep(1.2)
                return
            # Resolve only the fixed system binaries, never model text or PATH.
            exe = Path(os.environ["SystemRoot"]) / PROGRAMS[choice]
            subprocess.Popen([str(exe)], cwd=exe.parent)
            self.handle = None
            time.sleep(1.2)
            return
        hwnd, pid, title = choice
        win = auto.ControlFromHandle(hwnd)
        if not win or not switchable(win) or (win.ProcessId, win.Name) != (pid, title):
            raise Problem("The selected window changed. Please retry.")
        if not self.driver.focus(hwnd):
            raise Problem("Could not switch to the selected window.")
        self.handle, self.pid = hwnd, pid

    async def execute(self, action, observed):
        worker = asyncio.create_task(asyncio.to_thread(self._apply, action))
        try:
            await asyncio.shield(worker)
        except asyncio.CancelledError:
            # Keep the desktop lock until Pilot's input thread has actually stopped.
            self.stopped.set()
            await asyncio.gather(worker, return_exceptions=True)
            raise

    def _apply(self, action):
        import uiautomation as auto

        d = self.driver
        with auto.UIAutomationInitializerInThread():
            if (
                isinstance(action, Click)
                and not self.visual
                and (index := int(action.target.ref[2:])) in self.menu
            ):
                self._switch(auto, self.menu[index])
                return
            if self.handle is None:
                raise Problem("Select a window before sending input.")
            win = self._window()
            if self.stopped.is_set() or not d.focus(self.handle):
                raise Problem("Pilot could not focus the requested window.")
            d.HALT = lambda: (
                self.stopped.is_set()
                or d._user32.GetForegroundWindow() != self.handle
                or bool(d._user32.GetAsyncKeyState(0x1B) & 0x8000)
            )
            if isinstance(action, Click):
                if self.visual:
                    point = action.target.point
                    if (
                        not point
                        or self._rect(win) != self.bounds
                        or d.HALT()
                        or any(e.password for e in d._snapshot(win, fresh=True))
                    ):
                        raise NotDispatched("The selected window changed.")
                    import ctypes
                    from ctypes import wintypes

                    x = self.bounds[0] + int(point.x * self.pixels[0] / self.size[0])
                    y = self.bounds[1] + int(point.y * self.pixels[1] / self.size[1])
                    user = d._user32
                    hwnd = user.WindowFromPoint(wintypes.POINT(x, y))
                    if user.GetAncestor(ctypes.c_void_p(hwnd), 2) != self.handle:
                        raise NotDispatched("The selected point is covered.")
                    d.click_at(x, y, double=action.count == 2, right=action.button == "right")
                    return
                ctrl, _ = d._numbered(win, int(action.target.ref[2:]))
                if not ctrl or ctrl.password or d.HALT():
                    raise NotDispatched("The control moved or is protected.")
                d.click_at(ctrl.x, ctrl.y, double=action.count == 2, right=action.button == "right")
            else:
                focused = auto.GetFocusedControl()
                if (
                    not focused
                    or focused.ProcessId != self.pid
                    or focused.IsPassword
                    or any(e.password for e in d._snapshot(win, fresh=True))
                ):
                    raise Problem("Pilot could not verify a safe input target.")
                if isinstance(action, Hotkey):
                    d.press("+".join(action.keys))
                elif isinstance(action, KeyPress):
                    d.press(action.key)
                elif focused.ControlTypeName in {
                    "EditControl",
                    "DocumentControl",
                    "ComboBoxControl",
                }:
                    d.type_text(action.text)
                else:
                    raise Problem("Focus a text field before typing.")
            if d.HALT():
                raise Problem("Input stopped. Check the window before continuing.")

    async def close(self, status):
        self.stopped.set()
