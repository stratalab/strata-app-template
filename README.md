# strata-app-template

The starter shape for a Python app on [StrataDB](https://stratadb.org): a
FastAPI service whose entire memory — records, history, recall, and session
isolation — is one embedded database directory.

| Concern | Primitive | Where |
|---|---|---|
| App records (notes) | JSON documents | `PUT/GET /notes/{id}` |
| Audit trail | Event log | `GET /history` — appended on every mutation |
| Semantic recall | Vectors + `db.ai` | `GET /search?q=…` (needs a provider key; degrades cleanly without) |
| Session isolation | Branches | `POST /sessions/{name}` + `X-Session` header — forks never touch `default` |
| Liveness | Admin | `GET /health` |

## Run it

```bash
pip install -e . --group dev
pytest                       # in-memory database, no setup
uvicorn app.main:app         # durable database at ./appdb
```

Semantic search activates when an embedding key is configured
(`export OPENAI_API_KEY=…`); without one, `/search` answers 503 with the
error code `inference.missing_api_key` — the app recovers by code, never by
message text.

## For agents

The condensed StrataDB playbook is installed for every major coding agent —
Claude Code (`.claude/skills/strata/SKILL.md`), Cursor
(`.cursor/rules/strata.mdc`), and Codex (a marked section in `AGENTS.md`).
Regenerate after upgrading the binary with `strata agents skill --write
--for all` (or `stratadb.agents_skill()` from Python).
