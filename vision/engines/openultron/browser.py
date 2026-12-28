# Derived from OpenUltron by Nitish. Apache-2.0. See LICENSE and NOTICE.
# Modified by VISION to isolate a subset of Pilot for individually approved actions.
"""Installed browser discovery."""

import os
import shutil
import sys
from pathlib import Path

# Commands of the Chromium-family browsers on Linux, the first installed one is used.
LINUX_BROWSERS = (
    "microsoft-edge-stable",
    "microsoft-edge",
    "chromium",
    "chromium-browser",
    "google-chrome-stable",
    "google-chrome",
    "brave-browser",
    "brave",
)
# Playwright's name for a regular Firefox, not its own patched build.
_FIREFOX = "moz-firefox"


def _browser_binary() -> dict[str, str]:
    """Edge if installed, else another browser with its engine, else Firefox on Linux.

    Ultron keeps its own profile.
    """
    if sys.platform.startswith("linux"):
        exe = next(filter(None, map(shutil.which, LINUX_BROWSERS)), None)
        if exe:
            return {"executable_path": exe}
        if exe := shutil.which("firefox") or shutil.which("firefox-esr"):
            return {"channel": _FIREFOX, "executable_path": exe}
        return {"channel": "msedge"}
    roots = [
        root
        for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
        if (root := os.environ.get(key))
    ]
    if any(Path(r, "Microsoft/Edge/Application/msedge.exe").exists() for r in roots):
        return {"channel": "msedge"}
    for root in roots:
        exe = Path(root, "BraveSoftware/Brave-Browser/Application/brave.exe")
        if exe.exists():
            return {"executable_path": str(exe)}
    return {"channel": "msedge"}
