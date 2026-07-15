"""A FastAPI app with StrataDB as its memory.

The canonical shape for building a Python app on StrataDB:

- JSON documents hold the app's records (notes), addressed by path.
- The event log records every mutation — an audit trail for free.
- Vectors give semantic recall when an embedding model is available,
  and the app degrades cleanly (by error code, not message text) when not.
- Branches isolate sessions: each session works on a fork; the main
  branch never sees a session's writes unless you promote them.

One process owns one database directory (embedded, like SQLite) — the
handle opens at startup and closes at shutdown.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

import stratadb
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from stratadb import errors

DB_PATH = os.environ.get("APP_DB", "./appdb")
EMBED_MODEL = os.environ.get("APP_EMBED_MODEL", "openai:text-embedding-3-small")
NOTES = "notes"  # vector collection name
EMBED_DIM = 1536  # matches text-embedding-3-small


@asynccontextmanager
async def lifespan(app: FastAPI):
    # cache=True gives tests and demos an ephemeral database; a path gives
    # the real app a durable one. Never rely on the current directory.
    if os.environ.get("APP_DB_CACHE"):
        app.state.db = stratadb.open(cache=True)
    else:
        app.state.db = stratadb.open(DB_PATH)
    try:
        app.state.db.vectors.create_collection(NOTES, dimension=EMBED_DIM)
    except errors.AlreadyExistsError:
        pass  # idempotent startup — recover by code, never by message
    yield
    app.state.db.close()


app = FastAPI(title="strata-app-template", lifespan=lifespan)


class Note(BaseModel):
    title: str
    body: str


def scoped(db: stratadb.Strata, session: str | None) -> stratadb.Strata:
    """Route a request to its session's branch (a cheap scoped view)."""
    return db.at(branch=session) if session else db


@app.post("/sessions/{name}")
def create_session(name: str):
    """Fork an isolated branch for a session. Idempotent."""
    db = app.state.db
    try:
        db.branches.fork("default", name)
        state = "created"
    except errors.AlreadyExistsError:
        state = "exists"
    db.events.append("session", {"name": name, "state": state})
    return {"session": name, "state": state}


@app.put("/notes/{note_id}")
def put_note(note_id: str, note: Note, x_session: str | None = Header(default=None)):
    db = scoped(app.state.db, x_session)
    db.json.set(f"note:{note_id}", "$", note.model_dump())
    db.events.append("note_saved", {"id": note_id, "session": x_session})
    embedded = try_embed(db, note_id, f"{note.title}\n{note.body}")
    return {"id": note_id, "embedded": embedded, "branch": x_session or "default"}


@app.get("/notes/{note_id}")
def get_note(note_id: str, x_session: str | None = Header(default=None)):
    doc = scoped(app.state.db, x_session).json.get(f"note:{note_id}", "$")
    if doc is None:  # a miss is None, never an exception
        raise HTTPException(status_code=404, detail=f"note {note_id} not found")
    return doc


@app.get("/search")
def search(q: str, k: int = 5, x_session: str | None = Header(default=None)):
    """Semantic search over notes — requires an embedding provider key."""
    db = scoped(app.state.db, x_session)
    try:
        vec = db.ai.embed(q, model=EMBED_MODEL).vector
    except errors.FailedPreconditionError as e:
        # inference.missing_api_key: the app works without a key; search
        # explains itself instead of crashing.
        raise HTTPException(status_code=503, detail=e.code) from e
    hits = db.vectors.query(NOTES, vec, k=k)
    return [{"id": h.key.removeprefix("note:"), "score": h.score} for h in hits]


@app.get("/history")
def history(limit: int = 50):
    page = app.state.db.events.list(limit=limit)  # a Page of versioned rows
    return [
        {"seq": row.event.sequence, "type": row.event.event_type, "payload": row.event.payload}
        for row in page
    ]


@app.get("/health")
def health():
    report = app.state.db.admin.health()
    return {"status": report.status.value, "branches": report.branch_count}


def try_embed(db: stratadb.Strata, note_id: str, text: str) -> bool:
    """Embed-and-upsert when a provider key is configured; skip cleanly when not."""
    try:
        vec = db.ai.embed(text, model=EMBED_MODEL).vector
    except errors.FailedPreconditionError:
        return False  # no key configured — notes still work, search reports 503
    db.vectors.upsert(NOTES, f"note:{note_id}", vec)
    return True
