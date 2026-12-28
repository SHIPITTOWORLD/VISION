# Derived from OpenUltron by Nitish. Apache-2.0. See LICENSE and NOTICE.
# Modified by VISION to isolate a subset of Pilot for individually approved actions.
"""Pilot's command grammar. The VISION adapter checks verbs and targets separately."""

import re
from typing import Any

_CMD = re.compile(
    r"^(?P<cmd>open|click|point|type|press|scroll|wait|say|done)\b\s*(?P<rest>.*)$",
    re.IGNORECASE | re.DOTALL,
)

_QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')
_NUM = re.compile(r"#(\d+)")


def parse(line: str) -> tuple[str, dict[str, Any]] | None:
    """One command line -> (verb, args), or None for anything else (ignored)."""
    m = _CMD.match(line.strip().strip("`").strip())
    if not m:
        return None
    cmd, rest = m["cmd"].lower(), m["rest"].strip()
    q = _QUOTED.search(rest)
    text = q[1].replace('\\"', '"') if q else ""
    num = _NUM.search(rest[: q.start()] if q else rest)
    n = int(num[1]) if num else None
    if cmd == "click":
        if n is None and not text:
            return None
        return cmd, {
            "id": n,
            "name": re.sub(r"\s*\(\w+\)$", "", text),  # "Clear (Button)" -> "Clear"
            "double": "double" in rest.lower(),
            "right": "right" in rest.lower(),
        }
    if cmd in ("open", "point", "say", "done"):
        return (cmd, {"text": text or rest}) if (text or rest) else None
    if cmd == "type":
        return (cmd, {"text": text, "id": n}) if text else None
    if cmd == "press":
        keys = rest.strip('"').strip().lower().replace(" ", "")
        return (cmd, {"keys": keys}) if keys else None
    if cmd == "scroll":
        return cmd, {"keys": "pageup" if "up" in rest.lower() else "pagedown"}
    if cmd == "wait":
        ms = re.search(r"\d+", rest)
        return cmd, {"ms": min(int(ms[0]) if ms else 500, 3000)}
    return None
