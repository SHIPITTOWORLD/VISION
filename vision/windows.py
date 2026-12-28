"""Pilot bound to one explicitly named Windows window, with foreground checks."""

import asyncio
import sys
import threading

from .actions import Click, KeyPress, Observation
from .providers import Problem


class Windows:
    def __init__(self, target):
        self.target = target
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
            self.driver = d

    def _window(self):
        import uiautomation as auto

        win = auto.ControlFromHandle(self.handle)
        if (
            not win
            or win.ProcessId != self.pid
            or self.target.casefold() not in win.Name.casefold()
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
            win = self._window()
            items = d._elements(win)
            if any(e.password for e in items):
                raise Problem("A password control is visible. Pilot stopped.")
            d._SHOWN[self.handle] = items
            return Observation(
                win.Name + "\n" + "\n".join(d._texts(win)),
                [f"{item.type} {item.name[:100]}" for item in items],
            )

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
            win = self._window()
            if self.stopped.is_set() or not d.focus(self.handle):
                raise Problem("Pilot could not focus the requested window.")
            d.HALT = lambda: (
                self.stopped.is_set()
                or d._user32.GetForegroundWindow() != self.handle
                or bool(d._user32.GetAsyncKeyState(0x1B) & 0x8000)
            )
            if isinstance(action, Click):
                ctrl, _ = d._numbered(win, int(action.target.ref[2:]))
                if not ctrl or ctrl.password or d.HALT():
                    raise Problem("Control changed or is protected. Pilot stopped.")
                d.click_at(ctrl.x, ctrl.y)
            else:
                focused = auto.GetFocusedControl()
                if (
                    not focused
                    or focused.ProcessId != self.pid
                    or focused.IsPassword
                    or any(e.password for e in d._snapshot(win, fresh=True))
                ):
                    raise Problem("Pilot could not verify a safe input target.")
                if isinstance(action, KeyPress):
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
