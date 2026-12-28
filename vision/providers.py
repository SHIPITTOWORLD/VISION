"""Key-bound destinations, write-only credentials and quota-aware model routing."""

import asyncio
import json
import math
import re
import sys
import time
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from .engines.noca.audit import RETRYABLE_STATUS
from .engines.openultron.local import local_payload


class Problem(Exception):
    """Messages safe to display. Never include provider responses or credentials."""


@dataclass(frozen=True)
class Service:
    title: str
    api: str
    model: str
    console: str
    paid: bool = False


SERVICES = {
    "gemini": Service(
        "Google Gemini",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-3.1-flash-lite",
        "https://aistudio.google.com/apikey",
    ),
    "nvidia": Service(
        "NVIDIA",
        "https://integrate.api.nvidia.com/v1",
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "https://build.nvidia.com/",
    ),
    "xai": Service(
        "Grok · xAI",
        "https://api.grok.com/v1",
        "grok-4.7",
        "https://console.x.ai/",
        True,
    ),
    "openai": Service(
        "OpenAI",
        "https://api.openai.com/v1",
        "gpt-4.1-mini",
        "https://platform.openai.com/api-keys",
        True,
    ),
    "deepseek": Service(
        "DeepSeek",
        "https://api.deepseek.com/v1",
        "deepseek-flash",
        "https://platform.deepseek.com/api_keys",
        True,
    ),
    "custom": Service("Custom API", "", "", ""),
}
LOCAL = Service("Ollama", "http://127.0.0.1:11434", "", "https://ollama.com")
Provider = Literal["gemini", "nvidia", "xai", "openai", "deepseek", "custom"]


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: SecretStr | None = None
    model: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,158}$")
    endpoint: str = Field(default="", max_length=500)
    metered: bool = False


class Setup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    providers: dict[Provider, Entry]
    remember: bool = False
    ollama: str = Field(default="", pattern=r"^[a-zA-Z0-9_.:/-]{0,128}$")

    @model_validator(mode="after")
    def require_route(self):
        if not self.providers and not self.ollama:
            raise ValueError("Configure an installed model or one API key.")
        return self


class Vault:
    """A single native keychain record. No plaintext file backend or plugin discovery."""

    name = "org.shipittoworld.vision"

    def __init__(self):
        self.backend = None
        self.saved = False
        try:
            if sys.platform == "win32":
                from keyring.backends.Windows import WinVaultKeyring as Backend
            elif sys.platform == "darwin":
                from keyring.backends.macOS import Keyring as Backend
            else:
                from keyring.backends.SecretService import Keyring as Backend
            if Backend.priority > 0:
                self.backend = Backend()
        except Exception:
            self.backend = None

    def load(self):
        if self.backend:
            try:
                raw = self.backend.get_password(self.name, "providers")
                if raw:
                    self.saved = True
                    return Setup.model_validate_json(raw)
            except Exception:
                self.backend = None
        return None

    def store(self, setup: Setup | None):
        try:
            if setup and setup.remember:
                data = setup.model_dump()
                for name, entry in setup.providers.items():
                    data["providers"][name]["key"] = entry.key.get_secret_value()
                self.backend.set_password(self.name, "providers", json.dumps(data))
                self.saved = True
            elif self.saved:
                self.backend.delete_password(self.name, "providers")
                self.saved = False
        except Exception:
            raise Problem("Unlock your system keychain or use session storage.") from None


@dataclass
class Route:
    name: str
    model: str
    key: str = field(repr=False)
    metered: bool
    until: float = 0
    issue: str = ""
    failures: int = 0
    blocked: bool = False
    calls: int = 0
    endpoint: str = ""

    @property
    def service(self):
        return LOCAL if self.name == "ollama" else SERVICES[self.name]

    def status(self):
        return {
            "id": self.name,
            "title": self.service.title,
            "model": self.model,
            "metered": self.metered,
            "endpoint": self.endpoint,
            "calls": self.calls,
            "blocked": self.blocked,
            "issue": self.issue if self.blocked or self.until > time.time() else "",
            "until": self.until,
        }


def custom_url(value):
    value = value.strip().rstrip("/")
    if re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?(?:/[a-zA-Z0-9_.~-]+)*", value):
        try:
            url = httpx.URL(value)
            if (
                url.host
                and (url.port is None or 1 <= url.port <= 65535)
                and not url.path.endswith("/chat/completions")
                and "." not in value.split("/")
                and ".." not in value.split("/")
            ):
                return str(url).rstrip("/")
        except httpx.InvalidURL:
            pass
    raise Problem("Use an HTTPS API base URL without credentials, query or /chat/completions.")


def build_routes(setup, existing):
    routes = {}
    for name, entry in setup.providers.items():
        previous = existing.get(name)
        key = entry.key.get_secret_value().strip() if entry.key else ""
        if name == "custom":
            entry.endpoint = custom_url(entry.endpoint)
            if previous and previous.endpoint != entry.endpoint and not key:
                raise Problem("Enter a new key when changing the custom API URL.")
        elif entry.endpoint:
            raise Problem("Only Custom API accepts a base URL.")
        if not key and previous:
            key = previous.key
        if not 8 <= len(key) <= 1024 or not key.isascii() or not key.isprintable() or " " in key:
            raise Problem(f"Enter a complete {SERVICES[name].title} key.")
        if any(
            other.key == key and (other.name != name or other.endpoint != entry.endpoint)
            for other in [*existing.values(), *routes.values()]
        ):
            raise Problem("Each provider needs its own key.")
        entry.key = SecretStr(key)
        route = Route(
            name, entry.model, key, SERVICES[name].paid or entry.metered, endpoint=entry.endpoint
        )
        if previous and previous.key == key:
            route.calls = previous.calls
            # Saving a preference must not defeat a quota cooldown.
            route.until, route.failures, route.issue = (
                previous.until,
                previous.failures,
                previous.issue,
            )
        routes[name] = route
    if setup.ollama:
        if "cloud" in setup.ollama.lower() or "://" in setup.ollama:
            raise Problem("Choose an installed local Ollama model.")
        routes["ollama"] = Route("ollama", setup.ollama, "", False)
    values = [r.key for r in routes.values() if r.key]
    if any(
        k in r.model or k.lower() in r.endpoint.lower() for r in routes.values() for k in values
    ):
        raise Problem("Keep keys out of model names and URLs.")
    return routes


def retry_seconds(header, failures):
    fallback = min(900, 10 * 2 ** min(failures, 7))
    try:
        seconds = float(header)
        if math.isfinite(seconds):
            return max(1, math.ceil(seconds))
    except (TypeError, ValueError):
        try:
            return max(1, math.ceil(parsedate_to_datetime(header).timestamp() - time.time()))
        except (ValueError, TypeError, AttributeError, OverflowError):
            pass
    return fallback


@dataclass
class Budget:
    paid_limit: int = 0
    paid_calls: int = 0


def payload(route, instructions, prompt, screenshot):
    if route.name == "ollama":
        return "/api/chat", local_payload(route.model, instructions, prompt, screenshot)
    if route.name == "xai":
        content = [{"type": "input_text", "text": prompt}]
        if screenshot:
            content.append({"type": "input_image", "image_url": screenshot})
        return "/responses", {
            "model": route.model,
            "instructions": instructions,
            "store": False,
            "input": [{"role": "user", "content": content}],
            "max_output_tokens": 4096,
        }
    content = prompt
    if screenshot:
        content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": screenshot}},
        ]
    limit = "max_completion_tokens" if route.name == "openai" else "max_tokens"
    return "/chat/completions", {
        "model": route.model,
        limit: 4096,
        **({"thinking": {"type": "disabled"}} if route.name == "deepseek" else {}),
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": content},
        ],
    }


def answer(name, data):
    if name == "ollama":
        return data["message"]["content"].strip()
    if name == "xai":
        return "\n".join(
            part["text"]
            for item in data["output"]
            for part in item.get("content", [])
            if part.get("type") == "output_text"
        ).strip()
    return data["choices"][0]["message"]["content"].strip()


class Router:
    def __init__(self, client, routes=None):
        self.client = client
        self.routes = routes or {}
        self.lock = asyncio.Lock()
        self.offline = False

    def secrets(self):
        return [r.key for r in self.routes.values() if r.key]

    async def complete(self, instructions, prompt, budget, event, screenshot=None):
        """Only inference can fail over. Never dispatch a tool from this loop."""
        rejected = set()
        while True:
            async with self.lock:
                choices = sorted(self.routes.values(), key=lambda r: r.metered)
                eligible = [
                    r
                    for r in choices
                    if (not self.offline or r.name == "ollama")
                    and not (screenshot and r.name == "deepseek")
                    and not r.blocked
                    and r.name not in rejected
                    and (not r.metered or budget.paid_calls < budget.paid_limit)
                ]
                if not eligible:
                    raise Problem(
                        "No eligible provider remains. Check keys, model access and the paid request limit."
                    )
                now = time.time()
                route = next((r for r in eligible if r.until <= now), None)
                if route:
                    if route.metered:
                        budget.paid_calls += 1
                    route.calls += 1
                    event("running", f"Request sent to {route.service.title}", route.name)
                else:
                    wake = min(r.until for r in eligible)
                    event("waiting", "Waiting for provider capacity", None, wake)
            # Reservation and accounting are atomic. A slow job must not block a spoken question.
            if route:
                result = await self._request(route, instructions, prompt, screenshot)
                if result:
                    return result
                if not route.until and not route.blocked:
                    rejected.add(route.name)
                event("running", f"{route.service.title} · {route.issue}", route.name)
                continue
            await asyncio.sleep(max(0.05, wake - time.time()))

    async def _request(self, route, instructions, prompt, screenshot):
        path, data = payload(route, instructions, prompt, screenshot)
        route.until = 0
        try:
            async with asyncio.timeout(100):
                if route.name == "ollama":
                    # No cloud credentials, redirects or environment proxy on this path.
                    async with httpx.AsyncClient(trust_env=False, timeout=90) as local:
                        response = await local.post(route.service.api + path, json=data)
                else:
                    response = await self.client.post(
                        (route.endpoint or route.service.api) + path,
                        headers={"Authorization": "Bearer " + route.key},
                        json=data,
                        follow_redirects=False,
                    )
            code = response.status_code
            if code == 200:
                result = answer(route.name, response.json())
                if not result:
                    raise ValueError
                route.issue, route.failures = "", 0
                return result
            if code in (401, 402, 403, 404):
                route.blocked = True
                route.issue = f"Check key, billing or model access ({code})"
                return
            if code == 429 and any(
                x in response.text.lower()
                for x in (
                    "insufficient_quota",
                    "billing_hard_limit_reached",
                    "insufficient credits",
                )
            ):
                route.blocked = True
                route.issue = "Account quota exhausted. Check billing."
                return
            if code not in RETRYABLE_STATUS:
                route.issue = f"Request rejected ({code})"
                return
            route.issue = "Rate limited" if code == 429 else f"Unavailable ({code})"
            retry = response.headers.get("retry-after")
        except (httpx.HTTPError, TimeoutError):
            route.issue, retry = "Connection failed", None
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            route.issue = "No usable answer. Check the model."
            return
        route.failures += 1
        route.until = time.time() + retry_seconds(retry, route.failures)
