import time

import httpx
from fastapi.testclient import TestClient

from vision.providers import Vault
from vision.server import create_app

KEY = "dummy-secret-never-echo"
ENTRY = {"key": KEY, "model": "custom-model"}
BASE = "http://127.0.0.1:7864"


def app(tmp_path):
    def handler(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": "answer " + KEY}}]})

    vault = Vault.__new__(Vault)
    vault.backend = None
    vault.saved = False
    return create_app("local", tmp_path, 7864, httpx.MockTransport(handler), vault)


def test_launch_link_is_required_and_origin_and_host_are_checked(tmp_path):
    with TestClient(app(tmp_path), base_url=BASE) as c:
        assert c.get("/api/state").status_code == 401
        c.headers.update({"Authorization": "Bearer local"})
        assert c.get("/api/state", headers={"origin": "https://other.invalid"}).status_code == 403
        assert c.get("/api/state", headers={"host": "other.invalid"}).status_code == 403
        assert c.get("/api/state").status_code == 200
        assert c.get("/").headers["cache-control"] == "no-store"


def test_first_run_and_history_never_include_configured_credentials(tmp_path):
    with TestClient(app(tmp_path), base_url=BASE, headers={"Authorization": "Bearer local"}) as c:
        path = "/api/providers"
        assert c.put(path, json={"providers": {}}).status_code == 422
        assert c.post("/api/tasks", json={"mode": "ask", "prompt": "test"}).status_code == 400
        invalid = c.put(path, json={"providers": {"invalid": ENTRY}})
        assert invalid.status_code == 422 and KEY not in invalid.text
        res = c.put(path, json={"providers": {"gemini": ENTRY}})
        assert res.is_success and KEY not in res.text
        assert c.post("/api/tasks", json={"mode": "ask", "prompt": KEY}).status_code == 400
        assert c.post("/api/tasks", json={"mode": "ask", "prompt": "test"}).is_success
        for _ in range(50):
            state = c.get("/api/state")
            job = state.json()["tasks"][0]
            if job["state"] == "done":
                break
            time.sleep(0.02)
        assert job["result"] == "answer [redacted]"
        assert KEY not in state.text
        assert c.put(path, json={"providers": {"gemini": {"model": "new"}}}).is_success
        assert c.delete(path).is_success
        assert c.delete("/api/history").is_success
        assert c.get("/api/state").json()["tasks"] == []
    assert KEY.encode() not in (tmp_path / "tasks.sqlite3").read_bytes()
