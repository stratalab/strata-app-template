# strata-app-template

A FastAPI app with StrataDB as its memory. The Strata playbook is in
`.claude/skills/strata/SKILL.md` (installed by `strata agents skill --write`;
regenerate after upgrading the binary).

- App code: `app/main.py` — JSON notes, event history, vector search with
  clean no-key degradation, branch-per-session isolation.
- Tests: `pytest` (in-memory database via `APP_DB_CACHE=1`).
- Run: `uvicorn app.main:app` (durable database at `./appdb`, or set `APP_DB`).
- Semantic search needs a provider key (`OPENAI_API_KEY` or
  `strata config set openai.api_key <KEY>`); everything else works without one.
