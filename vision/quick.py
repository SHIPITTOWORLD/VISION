"""Local, deterministic actions. Only trust commands submitted by this desktop."""

import ctypes
import json
import os
import re
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, urlsplit

from .providers import Problem
from .windows import PROGRAMS, launch_registered, start_menu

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
JOBS = {
    "jobs.lever.co",
    "jobs.eu.lever.co",
    "jobs.ashbyhq.com",
    "job-boards.greenhouse.io",
    "boards.greenhouse.io",
    "job-boards.eu.greenhouse.io",
}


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
    matches = set()
    # A name in this command overrides
    # the saved default but does not change it for the next command.
    for key, name in known.items():
        for value in (name, key):
            if not value.strip():
                continue
            escaped = re.escape(value.strip())
            if re.search(
                rf"""(?ix)(?:\b{escaped}(?:'s|’s)?\s+(?:chrome|profile)\b|
                 \b(?:chrome(?:\s+profile)?|profile)\s+(?:named\s+)?["']?{escaped}\b)""",
                text,
            ):
                matches.add(key)
    if len(matches) > 1:
        raise Problem("More than one profile matches. Select a single Chrome profile.")
    if matches:
        return matches.pop()
    if (
        re.search(r"\b(?:chrome profile|profile (?:named )?\w+)", text, re.I)
        or re.search(
            r"\b(?:in|on|using|from|with) (?:my )?(?!(?:google|the|my)\b)[\w'-]+(?: [\w'-]+){0,3} chrome\b",
            text,
            re.I,
        )
        or re.search(r"\bchrome (?!browser\b|and\b|to\b|for\b)\w+\s*$", text, re.I)
    ):
        raise Problem("I couldn't match that Chrome profile. Choose it in the profile menu.")
    if selected and selected not in known:
        raise Problem("That Chrome profile is no longer available. Choose it again.")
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
    lower = re.sub(r"\bg mail\b", "gmail", lower)
    lower = re.sub(r"\bun read\b", "unread", lower)
    link = URL.search(text)
    url = target.strip() if mode == "browser" else (link.group().rstrip(".,;)") if link else "")
    if not url and mode == "auto":
        site = re.fullmatch(
            r"(?:open |go to |visit )?((?:[\w-]+\.)+[a-z]{2,}(?:/\S*)?)", clean, re.I
        )
        if site:
            url = "https://" + site[1]
    if mode == "browser" and not url and not re.match(OPEN, lower):
        return None
    if not url and mode != "browser":
        if re.fullmatch(
            r"(?:what(?: is|'s) (?:the )?(?:time|date)(?: today| now)?|what time is it|tell me the time|what day is it)",
            lower,
        ):
            return Quick("clock", "clock")
        if lower in (
            "volume up",
            "volume down",
            "mute volume",
            "toggle mute",
            "play or pause",
            "next track",
            "previous track",
        ):
            return Quick("media", lower)
        if lower in ("open chrome", "launch chrome", "start chrome", "open google chrome") or (
            re.fullmatch(r"(?:open|start|launch) [\w .'-]+ chrome(?: profile)?", lower)
            and not MAIL.search(lower)
            and not re.search(r"\b(?:in|on|from|with|using)\b", lower)
        ):
            resolved = resolve_profile(clean, selected, known if known is not None else profiles())
            if lower not in (
                "open chrome",
                "launch chrome",
                "start chrome",
                "open google chrome",
            ) and not resolve_profile(clean, "", known if known is not None else profiles()):
                raise Problem("I couldn't match that Chrome profile.")
            return Quick(
                "chrome",
                "Chrome",
                profile=resolved,
            )
        search = re.fullmatch(
            r"(?:search (?:google|the web|online|youtube) for|google|look up) (.+)", clean, re.I
        )
        if search and not re.search(
            r"\b(?:and then|and (?:open|find|click|read|pick|compare)|then)\b", lower
        ):
            site = (
                "https://www.youtube.com/results?search_query="
                if "youtube" in lower[:16]
                else "https://www.google.com/search?q="
            )
            return Quick("link", "search", site + quote_plus(search[1]), selected, bool(selected))
        for app in [*PROGRAMS, *FOLDERS]:
            if re.fullmatch(
                rf"{OPEN} (?:my |the )?{re.escape(app.lower())}(?: folder| app)?(?: please)?", lower
            ):
                return Quick("folder" if app in FOLDERS else "app", app)
        simple = re.fullmatch(r"(?:open|start|launch) (?:the )?([\w .+()&'-]{1,90})", lower)
        if (
            simple
            and not MAIL.search(lower)
            and not any(s in lower for s in [*SITES, "chrome", "profile", " and "])
        ):
            choices = [name for name in start_menu() if name.casefold() == simple[1].casefold()]
            if len(choices) == 1:
                return Quick("installed", choices[0])
    if (
        url
        and mode == "browser"
        and not selected
        and not re.search(r"\bchrome\b", lower)
        and not re.search(r"\b(?:apply|application)\b", lower)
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
        if MAIL.search(lower) or re.search(r"\bunread (?:messages|threads)\b", lower):
            name = "outlook" if "outlook" in lower else "gmail" if "gmail" in lower else mailbox
            url = SITES[name]
            if name == "gmail" and re.search(r"\bunread\b", lower):
                url = "https://mail.google.com/mail/u/0/#search/is%3Aunread"
            if re.search(r"\b(?:read|summari[sz]e|brief)\b", lower):
                kind = "inbox"
                if name == "gmail" and not re.search(
                    r"\b(?:previews?|subjects?|headlines?)\b", lower
                ):
                    kind = "unread"
                    url = "https://mail.google.com/mail/u/0/#search/is%3Aunread"
        else:
            name = next((s for s in SITES if re.search(rf"\b{s}\b", lower)), "")
            if not name:
                return None
            url = SITES[name]
    elif is_application(url, lower):
        parsed = urlsplit(url)
        query = parse_qs(parsed.query)
        if (
            parsed.hostname
            and parsed.hostname.endswith(".greenhouse.io")
            and parsed.path.rstrip("/").endswith("/embed/job_app")
            and not (query.get("token") and query.get("for"))
        ):
            raise Problem(
                "Paste the complete Greenhouse job link including the company (for) and job ID (token). The shortened /embed/job_app link cannot identify a job."
            )
        name, kind = "job application", "application"
    profile = resolve_profile(clean, selected, known if known is not None else profiles())
    # Opening a link is only the terminal step for a navigation-only request.
    intent = URL.sub(" ", lower).strip(" .,")
    if (
        kind == "link"
        and intent
        and (
            re.search(
                r"\b(?:and|then|find|look for|summari[sz]e|read|extract|fill|click|compare|apply|write|check|complete|draft|submit|download|search|select|tell|list|what|how|when|why|review|prepare|order|add|buy|book|choose)\b",
                intent,
            )
            or not re.match(
                r"^(?:open|go to|navigate to|visit|show|launch|take me to|bring up|pull up|(?:www\.)?[\w-]+\.)",
                intent,
            )
        )
    ):
        if not (
            profile
            or re.search(r"\bchrome\b", lower)
            or mode == "windows"
            or (sys.platform == "win32" and re.search(r"\b(?:apply|application)\b", intent))
        ):
            return None
        kind = "work"
    return Quick(
        kind,
        name,
        url,
        profile,
        bool(
            profile
            or kind in ("inbox", "application", "unread", "work")
            or re.search(r"\bchrome\b", lower)
        ),
    )


def is_application(url, text):
    try:
        return urlsplit(url).hostname in JOBS and bool(
            re.search(r"\b(apply|application|resume|résumé|fill)\b", text, re.I)
        )
    except ValueError:
        return False


def launch(action):
    if action.kind == "clock":
        return datetime.now().strftime("It’s %I:%M %p on %A, %B %d.")
    if action.kind == "media":
        if sys.platform != "win32":
            raise Problem("Media commands require Windows.")
        key = {
            "volume up": 175,
            "volume down": 174,
            "mute volume": 173,
            "toggle mute": 173,
            "play or pause": 179,
            "next track": 176,
            "previous track": 177,
        }[action.name]
        user = ctypes.WinDLL("user32")
        user.keybd_event(key, 0, 0, 0)
        user.keybd_event(key, 0, 2, 0)
        return action.name.capitalize() + "."
    if action.kind == "installed":
        app = start_menu().get(action.name)
        if not app:
            raise Problem("That app is no longer registered in Start.")
        launch_registered(app)
        return f"Asked Windows to open {action.name}."
    if action.kind == "chrome":
        args = [chrome(), "--new-window"]
        if action.profile:
            if action.profile not in profiles():
                raise Problem("The selected profile is unavailable.")
            args.append("--profile-directory=" + action.profile)
        subprocess.Popen([*args, "about:blank"])
        return "Opened Chrome."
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
