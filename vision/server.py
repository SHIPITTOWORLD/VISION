"""Single-user loopback API. The per-launch bearer travels in a URL fragment."""

import secrets
import sys
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .phone import Pairing
from .providers import SERVICES, Problem, Router, Setup, Vault, build_routes
from .tasks import Queue
from .tasks import Request as Task
from .vm import installed


def create_app(token, home: Path, port, transport=None, vault=None):
    vault = vault or Vault()
    router = Router(httpx.AsyncClient(transport=transport, timeout=90))
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    queue = Queue(router, home / "tasks.sqlite3")
    phone = Pairing(queue)
    initial = vault.load()
    if initial:
        router.routes = build_routes(initial, {})

    @asynccontextmanager
    async def lifespan(_):
        yield
        await phone.stop()
        await queue.shutdown()
        await router.client.aclose()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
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

    @app.get("/api/state")
    async def state():
        return {
            "services": {k: asdict(v) for k, v in SERVICES.items()},
            "providers": [r.status() for r in router.routes.values()],
            "can_save": bool(vault.backend),
            "saved": vault.saved,
            "windows": sys.platform == "win32",
            "phone": phone.enabled,
            "vm": installed(),
            "tasks": queue.history(),
        }

    def idle():
        if queue.active:
            raise Problem("Stop active tasks before changing providers.")

    @app.put("/api/providers")
    async def configure(form: Setup):
        idle()
        routes = build_routes(form, router.routes)
        vault.store(form)
        router.routes = routes
        return {"ok": True}

    @app.delete("/api/providers")
    async def forget():
        idle()
        vault.store(None)
        router.routes = {}
        return {"ok": True}

    @app.post("/api/tasks")
    async def submit(req: Task):
        return {"id": queue.submit(req)}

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
    async def approve(uid: str, ticket: str):
        queue.approve(uid, ticket)
        return {"ok": True}

    app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
    return app
