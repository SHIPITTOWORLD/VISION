"""Deterministic limits on one task. A model cannot change this policy."""

import re
from urllib.parse import urlsplit

from .actions import Click, Hotkey, KeyPress

RISK = re.compile(
    r"\b(?:send|submit|publish|post|reply|forward|share|apply|invite|upload|attach|"
    r"buy|book|purchase|pay|place order|checkout|transfer|subscribe|confirm|agree|accept|authorize|allow|"
    r"save|update|change|install|download|export|remove|delete|archive|trash|discard|clear|reset|sign|"
    r"log ?in|log ?out|password|credentials?|billing|create|connect|unsubscribe|disable|enable|"
    r"approve|run|execute|admin|security|passwords?|access|grant|finish|join|register)\b",
    re.I,
)
NAV = re.compile(
    r"^(?:open|show|view|expand|collapse|close menu|more|next page|previous page|search|"
    r"filter|sort|read|back|inbox|home|unread|all mail|details|menu|releases?)(?:\s|$)",
    re.I,
)
SCROLL = {"up", "down", "left", "right", "pageup", "pagedown", "tab", "escape"}


def routine(mode, action, obs):
    # Only the built-in isolated guest has neither an external network nor persistent data.
    if mode == "vm":
        return True
    if mode not in ("windows", "browser"):
        return False
    if isinstance(action, KeyPress):
        return action.key in SCROLL
    if isinstance(action, Hotkey):
        return action.keys in (["ctrl", "f"], ["ctrl", "home"], ["ctrl", "end"], ["shift", "tab"])
    if isinstance(action, Click):
        index = int(action.target.ref[2:]) - 1
        label = obs.labels[index]
        if mode == "windows" and label.startswith(("Launch ", "Switch to window: ")):
            return True
        if RISK.search(label):
            return False
        if mode == "browser":
            if index >= len(obs.roles):
                return False
            role, href = obs.roles[index]
            if role == "a":
                a, b = urlsplit(href), urlsplit(obs.url)
                return a.scheme == "https" and a.netloc == b.netloc and not RISK.search(a.path)
            if role in ("text", "email", "url", "tel", "search", "textarea", "textbox"):
                return True
            return role in ("button", "summary") and bool(NAV.match(label.partition(" ")[2]))
        kind, _, name = label.partition(" ")
        return kind == "Edit" or (
            kind in {"ListItem", "TabItem", "Button", "Hyperlink", "TreeItem"}
            and bool(NAV.match(name))
        )
    if mode == "browser":
        return obs.editable and not RISK.search(obs.focus_label)
    # Text is safe to batch in a plain, unsaved editor. Other real apps need context.
    return obs.text.split("\n")[0].lower().endswith(" - notepad")
