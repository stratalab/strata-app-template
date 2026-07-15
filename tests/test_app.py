"""End-to-end tests over the app's real surface (ephemeral database)."""

import os

os.environ["APP_DB_CACHE"] = "1"  # tests run on an in-memory database

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def client() -> TestClient:
    return TestClient(app)


def test_note_round_trip_and_miss():
    with client() as c:
        r = c.put("/notes/n1", json={"title": "Hello", "body": "First note"})
        assert r.status_code == 200
        assert r.json()["branch"] == "default"

        assert c.get("/notes/n1").json()["title"] == "Hello"
        assert c.get("/notes/absent").status_code == 404


def test_sessions_are_isolated_branches():
    with client() as c:
        assert c.post("/sessions/exp").json()["state"] == "created"
        assert c.post("/sessions/exp").json()["state"] == "exists"  # idempotent

        c.put("/notes/draft", json={"title": "WIP", "body": "…"}, headers={"X-Session": "exp"})
        assert c.get("/notes/draft", headers={"X-Session": "exp"}).status_code == 200
        assert c.get("/notes/draft").status_code == 404  # invisible on default


def test_history_records_every_mutation():
    with client() as c:
        c.put("/notes/n2", json={"title": "T", "body": "B"})
        types = [e["type"] for e in c.get("/history").json()]
        assert "note_saved" in types


def test_search_degrades_by_error_code_without_a_key():
    for var in ("OPENAI_API_KEY",):
        os.environ.pop(var, None)
    with client() as c:
        r = c.get("/search", params={"q": "hello"})
        assert r.status_code == 503
        assert r.json()["detail"] == "inference.missing_api_key"


def test_health():
    with client() as c:
        body = c.get("/health").json()
        assert body["status"] == "healthy"
