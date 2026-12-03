# API reference

Interactive docs: `http://localhost:8000/docs` (Swagger) and `/redoc`. All routes except `/health*` and `/auth/login`
require `Authorization: Bearer <token>`. Errors use `{"detail": "..."}` with proper status codes
(401 unauthenticated, 403 forbidden, 404, 409 conflict, 413 too large, 422 validation, 429 lockout, 502 LLM unavailable).

| Area | Method & path | Role | Purpose |
|---|---|---|---|
| Auth | `POST /auth/login` | public | Sign in; returns token + user. 5 failures lock the account for 10 min |
| | `GET /auth/me` | any | Current user |
| | `POST /auth/change-password` | any | Change own password |
| | `POST /auth/logout` | any | Audited sign-out |
| Chat | `POST /chat/ask-stream` | any | NDJSON stream: `meta`, `token`*, `citations`, `confidence`, `done` (or `refusal`/`error`) |
| | `POST /chat/ask` | any | Non-streaming answer |
| | `GET /chat/conversations?search=` | any | Own conversations |
| | `GET/PATCH/DELETE /chat/conversations/{id}` (`/messages`) | owner | Read, rename, delete |
| | `POST /chat/conversations/{message_id}/feedback` | owner | Helpful / not helpful |
| | `GET /chat/suggestions`, `GET /chat/me/stats` | any | Suggested questions (from accessible docs), personal stats |
| Documents | `POST /admin/upload` | admin | Validate, de-duplicate (SHA-256), propose metadata |
| | `POST /admin/documents/{pending_id}/approve` / `reject` | admin | Approve starts background ingestion |
| | `GET /admin/documents` | admin | Filter/sort/paginate (`status, category, search, sort, order, page, limit`) |
| | `POST /admin/versions/{id}/retry` | admin | Re-run a failed ingestion |
| | `GET /admin/versions/{id}/file` | admin | Download original |
| | `DELETE /admin/versions/{id}` / `DELETE /admin/documents/{id}` | admin | Delete one version / whole document |
| | `GET/PUT /admin/documents/{id}/access` | admin | `access_level` all/restricted + user grants |
| Users | `GET/POST /admin/users`, `PATCH /admin/users/{id}` | admin | Manage users, roles, activation, password reset |
| | `GET/PUT /admin/users/{id}/documents` | admin | Per-user restricted-document grants |
| Insight | `GET /admin/dashboard?days=` | admin | Real KPIs, trends, top documents/users, failures |
| | `GET /admin/audit` | admin | Searchable audit log |
| Ops | `GET /health`, `GET /health/ready` | public | Liveness / readiness (DB, vector store, LLM config) |

## Access model
* **Admin**: manages everything and can query **all** documents.
* **Employee**: can query documents with `access_level = all` plus restricted documents explicitly granted to them.
  Enforced in the retrieval layer (before any chunk is fetched), so a restricted document can never reach the LLM or
  appear in citations for an unauthorized user.
* Conversations are private to their owner (even admins cannot read others' chats).
