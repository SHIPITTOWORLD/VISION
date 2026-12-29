"""Tray integration for the installed Windows application."""

import ctypes
import threading
import webbrowser
from pathlib import Path


def serve(server, sock, link):
    import pystray
    from PIL import Image

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenEventW.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(kernel.OpenEventW(0x00100000, False, r"Local\VisionConsoleShow"))
    if not handle:
        raise ctypes.WinError()

    def show():
        webbrowser.open(link)

    def quit_app():
        server.should_exit = True

    def activate():
        while not server.should_exit:
            if kernel.WaitForSingleObject(handle, 500) == 0:
                show()

    def command(mode):
        def launch():
            server.config.app.state.assistant.schedule(mode)

        return launch

    assistant = server.config.app.state.assistant
    icon = pystray.Icon(
        "VISION",
        Image.open(Path(__file__).parent / "static" / "vision.ico"),
        "VISION",
        menu=pystray.Menu(
            pystray.MenuItem("Quick command", command("palette"), default=True),
            pystray.MenuItem(
                "Listen for Hey Vision", command("toggle"), checked=lambda _: assistant.enabled
            ),
            pystray.MenuItem("Job application", command("application")),
            pystray.MenuItem("Listen once", command("listen")),
            pystray.MenuItem("Stop all tasks", command("stop")),
            pystray.MenuItem("Open workspace", show),
            pystray.MenuItem("Quit VISION", quit_app),
        ),
    )

    def status(mode):
        icon.title = "VISION · " + {
            "off": "Hands-free off",
            "starting": "Starting microphone",
            "ready": "Listening for Hey Vision",
            "muted": "Listening once",
            "active": "Listening for a follow-up",
            "speaking": "Speaking",
        }.get(mode, "Ready")
        icon.update_menu()

    assistant.status_changed = status
    icon.run_detached()
    threading.Thread(target=activate, daemon=True).start()
    threading.Timer(0.75, show).start()
    try:
        server.run(sockets=[sock])
    finally:
        server.should_exit = True
        icon.stop()
        kernel.CloseHandle(handle)


def check():
    import pystray
    import uiautomation
    from PIL import Image

    from .engines.openultron import desktop

    assert desktop._user32 and uiautomation and pystray
    with Image.open(Path(__file__).parent / "static" / "vision.ico") as icon:
        icon.load()
