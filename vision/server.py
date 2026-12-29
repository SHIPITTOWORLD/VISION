"""Single-user loopback API. The per-launch bearer travels in a URL fragment."""

import secrets
import sys
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .assistant import Assistant
from .chrome import resumes
from .phone import Pairing
from .providers import SERVICES, Problem, Router, Setup, Vault, build_routes
from .quick import profiles
from .tasks import Queue
from .tasks import Request as Task
from .vm import installed


class Control(BaseModel):
    session: str = Field(min_length=1, max_length=24)
    frame: str = Field(default="", max_length=24)
    command: str = Field(default="", max_length=550)


class Preferences(BaseModel):
    profile: str = Field(default="", max_length=64)
    mailbox: Literal["gmail", "outlook"] = "gmail"
    speak: bool = True
    handsfree: bool = False
    device: str = Field(default="", max_length=512)
    continuous: bool = False
    show_status: bool = True
    offline: bool = False


def create_app(token, home: Path, port, transport=None, vault=None, desktop=False):
    vault = vault or Vault()
    router = Router(httpx.AsyncClient(transport=transport, timeout=90))
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    queue = Queue(router, home / "tasks.sqlite3")
    phone = Pairing(queue)
    assistant = Assistant(queue) if desktop and sys.platform == "win32" else None
    queue.assistant = assistant
    prefs = home / "desktop.json"
    preferences = Preferences()

    def save_preferences(form):
        nonlocal preferences
        temp = prefs.with_suffix(".tmp")
        try:
            temp.write_text(form.model_dump_json(), encoding="utf8")
            temp.replace(prefs)
        except OSError:
            raise Problem("Could not save desktop preferences.") from None
        preferences = form

    if assistant:
        try:
            preferences = Preferences.model_validate_json(prefs.read_text(encoding="utf8"))
        except (OSError, ValueError):
            pass
        assistant.audio_settings(preferences.device, preferences.continuous)
        assistant.show_status = preferences.show_status
        assistant.profile = preferences.profile
        assistant.mailbox = preferences.mailbox
        assistant.speak = preferences.speak
        assistant.enabled = preferences.handsfree
        assistant.save_voice = lambda enabled: save_preferences(
            preferences.model_copy(update={"handsfree": enabled})
        )
        router.offline = preferences.offline
    initial = vault.load()
    if initial:
        router.routes = build_routes(initial, {})

    @asynccontextmanager
    async def lifespan(_):
        if assistant:
            assistant.start()
        yield
        if assistant:
            await assistant.close()
        await phone.stop()
        await queue.shutdown()
        await router.client.aclose()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.assistant = assistant
    host = f"127.0.0.1:{port}"

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if (
            request.headers.get("host") != host
            or request.headers.get("origin", "http://" + host) != "http://" + host
        ):
            return JSONResponse({"error": "Local access only."}, 403)
        if request.url.path.startswith("/api/"):
            supplied = request.headers.get("authorization", "").encode()
            if not secrets.compare_digest(supplied, ("Bearer " + token).encode()):
                return JSONResponse(
                    {"error": "Open the launch link from your VISION terminal."}, 401
                )
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Permissions-Policy": "camera=(), geolocation=()",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'",
            }
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        # Never echo form contents, including keys, in validation errors.
        return JSONResponse({"error": "Check your inputs and model names."}, 422)

    @app.exception_handler(Problem)
    async def problem(_, exc):
        return JSONResponse({"error": str(exc)}, 400)

    @app.get("/api/desktop")
    def options():
        return {"profiles": profiles(), "resumes": resumes(), **preferences.model_dump()}

    @app.put("/api/preferences")
    async def update_preferences(form: Preferences):
        if not assistant or form.profile and form.profile not in profiles():
            raise Problem("The selected desktop profile is unavailable.")
        if router.offline != form.offline:
            idle()
            assistant.sleep()
        form = form.model_copy(update={"handsfree": assistant.enabled})
        save_preferences(form)
        router.offline = form.offline
        assistant.audio_settings(form.device, form.continuous)
        assistant.show_status = form.show_status
        assistant.profile = form.profile
        assistant.mailbox = form.mailbox
        assistant.speak = form.speak
        return {"ok": True}

    @app.get("/api/audio")
    def audio(devices: bool = False):
        from .listener import devices as enumerate_devices

        mic = assistant.mic if assistant and assistant.enabled else None
        return {
            "devices": enumerate_devices() if assistant and devices else [],
            "level": mic.level if mic else 0,
            "check": assistant.check_state if assistant else None,
            "heard": mic.heard if mic else "",
        }

    @app.post("/api/application")
    async def application():
        if not assistant:
            raise Problem("Use the Windows tray app to apply in Chrome.")
        assistant.trigger("application")
        return {"ok": True}

    @app.post("/api/audio/check")
    async def microphone_test(stop: bool = False):
        if not assistant:
            raise Problem("Use the Windows tray app for this check.")
        if stop:
            assistant.cancel_test()
        else:
            assistant.microphone_test()
        return {"ok": True}

    @app.post("/api/audio/test")
    async def test_audio():
        if assistant:
            assistant.say("Vision online. You can hear me.")
        return {"ok": True}

    @app.post("/api/handsfree")
    async def handsfree(enabled: bool):
        if not assistant:
            raise Problem("Install the Windows tray app for hands-free commands.")
        assistant.configure(enabled)
        return {"ok": True}

    @app.post("/api/playback")
    async def playback(action: Literal["pause", "resume", "next email"]):
        if assistant:
            assistant.playback(action)
        return {"ok": True}

    @app.get("/api/tasks/{uid}/mail/{index}")
    async def email(uid: str, index: int):
        items = queue.mail.get(uid, [])
        if not 0 <= index < len(items):
            raise Problem("This conversation is no longer in memory.")
        title, body = items[index]
        return {"title": title, "body": body}

    @app.post("/api/listen")
    async def hear():
        if not assistant:
            raise Problem("Start the installed Windows tray app to use native speech.")
        try:
            return {"text": await assistant.hear()}
        except OSError:
            raise Problem(
                "Windows speech did not start. Check the microphone and speech settings."
            ) from None

    @app.post("/api/silence")
    async def silence():
        if assistant:
            assistant.silence()
            queue.quiet.update(queue.active)
        return {"ok": True}

    @app.post("/api/phone")
    async def pair():
        return await phone.start()

    @app.delete("/api/phone")
    async def unpair():
        await phone.stop()
        return {"ok": True}

    @app.post("/api/noca/setup")
    def setup_noca():
        from .noca_setup import launch_setup

        launch_setup(new_window=True)
        return {"ok": True}

    @app.post("/api/vm/start")
    async def start_vm():
        queue.live.launch()
        return queue.live.status()

    @app.post("/api/vm/stop")
    async def stop_vm(form: Control):
        if form.session != queue.live.session:
            raise Problem("The selected session has closed.")
        if queue.live.lock.locked() and queue.live.phase != "starting":
            raise Problem("Stop the running task before closing the desktop.")
        await queue.live.shutdown()
        return queue.live.status()

    @app.get("/api/vm/view")
    async def view_vm():
        return {**queue.live.status(), "image": queue.live.view.image if queue.live.view else None}

    @app.post("/api/vm/input")
    async def control_vm(form: Control):
        await queue.live.manual(form.session, form.frame, form.command)
        return await view_vm()

    @app.get("/api/state")
    async def state():
        return {
            "services": {k: asdict(v) for k, v in SERVICES.items()},
            "providers": [r.status() for r in router.routes.values()],
            "can_save": bool(vault.backend),
            "saved": vault.saved,
            "windows": sys.platform == "win32",
            "phone": phone.enabled,
            "desktop": bool(assistant),
            "hotkeys": assistant.keys if assistant else [],
            "handsfree": assistant.status if assistant else "off",
            "paused": bool(assistant and assistant.paused),
            "offline": router.offline,
            "voice_error": assistant.error if assistant else "",
            "listening": assistant.listening if assistant else False,
            "speaking": bool(assistant and assistant.speech and not assistant.speech.done()),
            "vm": installed(),
            "live": queue.live.status(),
            "tasks": queue.history(),
        }

    def idle():
        if queue.active:
            raise Problem("Stop active tasks before changing providers.")

    @app.put("/api/providers")
    async def configure(form: Setup):
        idle()
        routes = build_routes(form, router.routes)
        if assistant:
            assistant.sleep()
        vault.store(form)
        router.routes = routes
        return {"ok": True}

    @app.delete("/api/providers")
    async def forget():
        idle()
        if assistant:
            assistant.sleep()
        vault.store(None)
        router.routes = {}
        return {"ok": True}

    @app.post("/api/tasks")
    async def submit(req: Task):
        uid = queue.submit(req)
        return {"id": uid}

    @app.delete("/api/history")
    async def clear():
        queue.clear()
        return {"ok": True}

    @app.post("/api/tasks/{uid}/stop")
    async def stop(uid: str):
        queue.stop(uid)
        return {"ok": True}

    @app.get("/api/tasks/{uid}/view")
    async def view(uid: str):
        return {"image": queue.pictures.get(uid) or queue.final_views.get(uid)}

    @app.post("/api/tasks/{uid}/approve/{ticket}")
    async def approve(uid: str, ticket: str, scope: Literal["once", "task"] = "once"):
        queue.approve(uid, ticket, scope)
        return {"ok": True}

    app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
    return app
