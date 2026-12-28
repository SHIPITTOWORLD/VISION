"""Local, deterministic actions. Only trust commands submitted by this desktop."""

import json
import os
import re
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .providers import Problem
from .windows import PROGRAMS

SITES = {
    "gmail": "https://mail.google.com/mail/u/0/#inbox",
    "outlook": "https://outlook.live.com/mail/0/inbox",
    "youtube": "https://www.youtube.com/",
    "google": "https://www.google.com/",
    "calendar": "https://calendar.google.com/",
    "drive": "https://drive.google.com/",
    "github": "https://github.com/",
}
FOLDERS = {
    "downloads": "Downloads",
    "documents": "Documents",
    "pictures": "Pictures",
    "desktop": "Desktop",
}
MAIL = re.compile(r"\b(?:inbox|gmail|outlook|e[- ]?mails?|mail)\b", re.I)
OPEN = r"(?:open|start|launch|go to|show(?: me)?|bring up|take me to|pull up|check|read(?: out)?|summari[sz]e)"
URL = re.compile(r'https://[^\s<>"\x00-\x1f]+', re.I)
JOBS = {"job-boards.greenhouse.io", "boards.greenhouse.io", "job-boards.eu.greenhouse.io"}


def profiles():
    if sys.platform != "win32" or not os.getenv("LOCALAPPDATA"):
        return {}
    root = Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data"
    try:
        data = json.loads((root / "Local State").read_text(encoding="utf-8"))
        return {
            key: str(value.get("name") or key)[:80]
            for key, value in data["profile"]["info_cache"].items()
            if re.fullmatch(r"Default|Profile [0-9]+", key) and (root / key).is_dir()
        }
    except (ValueError, OSError, KeyError, AttributeError, TypeError):
        return {}


def chrome():
    for folder in ["PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"]:
        if os.getenv(folder):
            path = Path(os.environ[folder]) / "Google/Chrome/Application/chrome.exe"
            if path.is_file():
                return str(path)
    raise Problem("Install Chrome or choose the system browser.")


def resolve_profile(text, selected, known):
    if selected and selected not in known:
        raise Problem("That Chrome profile is no longer available. Choose it again.")
    names = []
    for key, name in known.items():
        for value in [name, key]:
            name_re = re.escape(value)
            if re.search(
                rf"(?i)(?:\b{name_re}(?:'s|’s)? (?:chrome|profile)\b|\b(?:profile|chrome) [\"']?{name_re}\b)",
                text,
            ):
                names.append(key)
                break
    if len(names) > 1 or (names and selected and names[0] != selected):
        raise Problem(
            "More than one profile matches. Select a single Chrome profile and remove the conflicting name."
        )
    if names:
        return names[0]
    if not selected and (
        re.search(r"\b(?:chrome profile|profile (?:named )?\w+)", text, re.I)
        or re.search(r"\b(?:in|on|using) (?:my )?(?!(?:google|the|my)\b)\w+ chrome\b", text, re.I)
    ):
        raise Problem("I couldn't match that Chrome profile. Choose it in the profile menu.")
    return selected


@dataclass(frozen=True)
class Quick:
    kind: str
    name: str
    url: str = ""
    profile: str = ""
    use_chrome: bool = False


def plan(mode, text, target="", selected="", known=None, mailbox="gmail"):
    if mode not in ("auto", "windows", "browser"):
        return None
    if mode == "windows" and target and target.lower() != "desktop":
        return None
    clean = re.sub(
        r"^(?:(?:ok(?:ay)?|hey|hello|vision|please|can you|could you|would you)[,.! ]+)+",
        "",
        text.strip(),
        flags=re.I,
    ).strip(" .!?")
    lower = clean.lower()
    link = URL.search(text)
    url = target.strip() if mode == "browser" else (link.group().rstrip(".,;)") if link else "")
    if mode == "browser" and not url and not re.match(OPEN, lower):
        return None
    if not url and mode != "browser":
        for app in [*PROGRAMS, *FOLDERS]:
            if re.fullmatch(
                rf"{OPEN} (?:my |the )?{re.escape(app.lower())}(?: folder| app)?(?: please)?", lower
            ):
                return Quick("folder" if app in FOLDERS else "app", app)
    if (
        url
        and mode == "browser"
        and not selected
        and not re.search(r"\bchrome\b", lower)
        and not is_application(url, lower)
    ):
        return None
    if url and not URL.fullmatch(url):
        raise Problem("Paste a complete HTTPS link without spaces.")
    name = "link"
    kind = "link"
    if not url:
        if not re.match(rf"^{OPEN}\b", lower) or re.search(
            r"\b(?:send|reply|delete|forward|write|compose|draft|archive|buy|unsubscribe)\b", lower
        ):
            return None
        if MAIL.search(clean):
            name = "outlook" if "outlook" in lower else "gmail" if "gmail" in lower else mailbox
            url = SITES[name]
            if name == "gmail" and re.search(r"\bunread\b", lower):
                url = "https://mail.google.com/mail/u/0/#search/is%3Aunread"
            if re.search(r"\b(?:read|summari[sz]e|brief)\b", lower):
                kind = "inbox"
        else:
            name = next((s for s in SITES if re.search(rf"\b{s}\b", lower)), "")
            if not name:
                return None
            url = SITES[name]
    elif is_application(url, lower):
        parsed = urlsplit(url)
        query = parse_qs(parsed.query)
        if parsed.path.rstrip("/").endswith("/embed/job_app") and not (
            query.get("token") and query.get("for")
        ):
            raise Problem(
                "Paste the complete Greenhouse job link including the company (for) and job ID (token). The shortened /embed/job_app link cannot identify a job."
            )
        name, kind = "Greenhouse application", "application"
    elif (
        mode == "auto"
        and not selected
        and not re.search(r"\bchrome\b", lower)
        and (
            not re.match(rf"^{OPEN}\b", lower)
            or re.search(r"\b(?:find|summari[sz]e|read|extract|fill|click|compare|apply)\b", lower)
        )
    ):
        return None
    profile = resolve_profile(clean, selected, known if known is not None else profiles())
    return Quick(
        kind,
        name,
        url,
        profile,
        bool(profile or kind in ("inbox", "application") or re.search(r"\bchrome\b", lower)),
    )


def is_application(url, text):
    try:
        return urlsplit(url).hostname in JOBS and bool(
            re.search(r"\b(apply|application|resume|résumé|fill)\b", text, re.I)
        )
    except ValueError:
        return False


def launch(action):
    if action.kind in {"app", "folder"}:
        if sys.platform != "win32":
            raise Problem("Local app commands require the Windows desktop build.")
        if action.kind == "folder":
            folder = Path.home() / FOLDERS[action.name]
            if not folder.is_dir():
                raise Problem("That Windows folder is unavailable.")
            os.startfile(folder)
        else:
            program = Path(os.environ["SystemRoot"]) / PROGRAMS[action.name]
            subprocess.Popen([str(program)], cwd=program.parent)
        return f"Opened {action.name.title()}."
    if action.use_chrome:
        args = [chrome()]
        if action.profile:
            if action.profile not in profiles():
                raise Problem("The selected Chrome profile is unavailable.")
            args.append("--profile-directory=" + action.profile)
        subprocess.Popen([*args, "--new-window", action.url])
    elif not webbrowser.open_new_tab(action.url):
        raise Problem("The default browser did not accept the link.")
    label = {"gmail": "Gmail", "github": "GitHub", "youtube": "YouTube", "link": "the link"}.get(
        action.name, action.name
    )
    return f"Opened {label}" + (" in Chrome." if action.use_chrome else ".")
