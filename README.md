# Store Operations Knowledge Assistant (C5i)

Enterprise RAG platform for store-operations knowledge (Procedures / Promotions / Safety) with a versioned,
date-aware knowledge base, role-based access, citation-or-refusal answers, analytics and audit logging.

**Stack:** FastAPI + SQLite + Chroma + Sentence-Transformers + Groq/Ollama · React 18 + Vite.

## Quick start
Prerequisites: Python 3.10+, Node 18+, a Groq API key (or a local Ollama).

```bash
cp .env.example .env            # set GROQ_API_KEY, SECRET_KEY, SEED_ADMIN_PASSWORD
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt

# terminal 1 – API (from project root)
PYTHONPATH=backend uvicorn app.main:app --reload       # Windows PowerShell: $env:PYTHONPATH="backend"; uvicorn app.main:app --reload
# terminal 2 – UI
cd frontend && npm install && npm run dev               # http://localhost:3000
```
API: http://localhost:8000 · Swagger: http://localhost:8000/docs

**Users.** On first start the `users` table is filled from `credentials.json` (existing logins keep working; their
passwords are upgraded to salted PBKDF2 on first sign-in), then from `SEED_*` variables. Manage users in the UI
(Users & Access) or run `PYTHONPATH=backend python scripts/create_user.py <username> <admin|employee>`.

**Sample data.** `PYTHONPATH=backend python scripts/seed_sample_documents.py` loads the documents in `sample_documents/`.

## What changed in this version
* New React UI (C5i theme): login, admin dashboard, documents, users & access, audit log, assistant chat, employee home.
* **Admin can now query** the knowledge base (all documents) as well as manage it.
* RBAC enforced on the server: signed expiring tokens, per-request user lookup, `require_admin` on every admin route,
  403s are audited. Employees cannot reach admin APIs even with a crafted request.
* Document-level access (`all` / `restricted` + per-user grants) enforced inside retrieval.
* Documents: bulk drag-and-drop upload, SHA-256 duplicate detection, size/type validation, new versions, category and
  metadata review, background processing with one automatic retry, visible failure reasons, manual retry, download, delete.
* Chat: streaming, persisted per-user history, follow-ups with conversation context, citations with section/page, confidence,
  helpful/not-helpful, copy, regenerate, suggested questions (from the user's accessible documents), "answer as of" date.
* Dashboard metrics come from real data (documents, queries, refusals, ratings, most-cited documents, active users).
* Platform: salted PBKDF2, login lockout, security headers, restricted CORS, request IDs + access logs, central error handling,
  idempotent DB migrations, `/health` and `/health/ready`, durable pending-upload store.

## Project layout
```
backend/app/{api,core,generation,ingestion,llm,models,retrieval,storage}   FastAPI service (existing RAG logic unchanged)
frontend/src/{pages,components,services,context}                          React SPA
tests/  scripts/  evaluation/  sample_documents/  docs/API.md  .env.example
```

## Tests
```bash
pip install pytest httpx
python -m pytest                # from project root (pytest.ini adds backend/ to the path)
```
53 tests: the original phase tests plus API tests for auth/lockout, RBAC (403 + audit), document lifecycle, duplicate/oversize
rejection, failed-processing + retry, document-level access, chat persistence/ownership/feedback, streaming, users, health.
The API tests use deterministic fake embeddings and a fake LLM so they run offline; `tests/conftest.py` stubs
`sentence-transformers` only when it is not installed.

## Database migrations
No manual step: `init_db()` runs on startup and adds new tables/columns idempotently, so existing databases upgrade in place.
Back up `data/sqlite/store_ops.db` before upgrading production data.

## Production notes
Set a strong `SECRET_KEY`, restrict `CORS_ORIGINS`, serve behind HTTPS, build the UI with `npm run build` and serve `frontend/dist`
from a reverse proxy that forwards `/api` to the backend (or set `VITE_API_BASE`), and remove `SEED_*` values after first start.

## Known limitations
* **Not verified here:** real Groq/Ollama answers and the real embedding model (the sandbox this was built in could not download
  models or reach Groq). The full flow was verified with fake embeddings/LLM and against a live server over HTTP; run it once
  with your own key and sample documents before the demo. The UI was compiled and served but not clicked through in a browser.
* SQLite + local Chroma = single-node. For multi-instance deployment move to Postgres and a hosted vector store.
* Tokens are stateless (no server-side revoke list); disabling a user takes effect immediately, but sign-out only discards the token client-side.
* Page numbers in citations appear only for formats where the extractor records pages (e.g. PDF).
* "Regenerate" re-asks the last question, so the history keeps both attempts.
* The obsolete root-level `app/` copy (an older duplicate of `backend/app` with no API layer) was removed.
* No email/SSO; notifications are limited to failed-document alerts for admins.
