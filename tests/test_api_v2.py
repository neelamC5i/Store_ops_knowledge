"""End-to-end API tests: auth, RBAC, document lifecycle, document-level access, chat, users, audit."""
import io

from tests.conftest import login

POLICY = b"Return Policy\n\nGeneral Returns\nCustomers may return opened items within 30 days of purchase with a valid receipt for a full refund.\n"
SECRET = b"Executive Compensation\n\nBonus Rules\nSenior bonus payouts are confidential and approved by the board each quarter.\n"


def upload_and_approve(client, h, title, content, access="all", fname=None):
    r = client.post("/admin/upload", headers=h, data={"title": title},
                    files={"file": (fname or f"{title}.txt", io.BytesIO(content), "text/plain")})
    assert r.status_code == 200, r.text
    pid = r.json()["pending_id"]
    r = client.post(f"/admin/documents/{pid}/approve", headers=h, json={
        "category": "Procedures", "doc_type": "TXT", "version": "v1", "effective_from": "2024-01-01",
        "description": "d", "access_level": access})
    assert r.status_code == 200, r.text
    return r.json()["version_id"]


# ------------------------------------------------------------------ auth
def test_login_and_me(client):
    h = login(client, "admin", "Admin@12345")
    me = client.get("/auth/me", headers=h).json()
    assert me["role"] == "admin" and "password_hash" not in me


def test_bad_login_and_lockout(client):
    for _ in range(5):
        assert client.post("/auth/login", json={"username": "emp", "password": "wrong"}).status_code == 401
    assert client.post("/auth/login", json={"username": "emp", "password": "Employee@123"}).status_code == 429


def test_unauthenticated_and_tampered_token_rejected(client):
    assert client.get("/chat/conversations").status_code == 401
    assert client.get("/admin/users", headers={"Authorization": "Bearer abc.def"}).status_code == 401


def test_legacy_sha256_hash_login_upgrades(env):
    import hashlib
    from app.storage import users_repo
    from app.storage.sqlite_db import init_db
    init_db()
    users_repo.create_user("old", "", "employee", "Old", password_hash=hashlib.sha256(b"legacy-pass").hexdigest())
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        login(c, "old", "legacy-pass")
    assert users_repo.get_by_username("old")["password_hash"].startswith("pbkdf2$")


# ------------------------------------------------------------------ RBAC
def test_employee_cannot_use_admin_endpoints(client, emp_h, admin_h):
    for method, path in [("get", "/admin/users"), ("get", "/admin/dashboard"), ("get", "/admin/documents"),
                         ("get", "/admin/audit"), ("delete", "/admin/documents/1")]:
        assert getattr(client, method)(path, headers=emp_h).status_code == 403, path
    r = client.post("/admin/upload", headers=emp_h, data={"title": "x"}, files={"file": ("x.txt", b"hi", "text/plain")})
    assert r.status_code == 403
    denied = client.get("/admin/audit?result=failed", headers=admin_h).json()["events"]
    assert any(e["action"] == "Denied request" and e["username"] == "emp" for e in denied)


def test_disabled_user_token_stops_working(client, admin_h, emp_h):
    emp_id = next(u["id"] for u in client.get("/admin/users", headers=admin_h).json()["users"] if u["username"] == "emp")
    assert client.patch(f"/admin/users/{emp_id}", headers=admin_h, json={"is_active": False}).status_code == 200
    assert client.get("/auth/me", headers=emp_h).status_code == 401


def test_cannot_remove_last_admin(client, admin_h):
    admin_id = client.get("/auth/me", headers=admin_h).json()["id"]
    assert client.patch(f"/admin/users/{admin_id}", headers=admin_h, json={"role": "employee"}).status_code == 409


# ------------------------------------------------------------------ documents
def test_upload_process_list_and_dashboard(client, admin_h):
    upload_and_approve(client, admin_h, "Return Policy", POLICY)
    docs = client.get("/admin/documents", headers=admin_h).json()
    assert docs["total"] == 1 and docs["documents"][0]["status"] == "Active" and docs["documents"][0]["chunk_count"] > 0
    dash = client.get("/admin/dashboard", headers=admin_h).json()
    assert dash["documents"]["total"] == 1 and dash["documents"]["processed"] == 1 and len(dash["series"]) == 14


def test_duplicate_and_invalid_uploads_rejected(client, admin_h):
    upload_and_approve(client, admin_h, "Return Policy", POLICY)
    r = client.post("/admin/upload", headers=admin_h, data={"title": "Copy"}, files={"file": ("c.txt", POLICY, "text/plain")})
    assert r.status_code == 409
    r = client.post("/admin/upload", headers=admin_h, data={"title": "Bad"}, files={"file": ("a.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400
    r = client.post("/admin/upload", headers=admin_h, data={"title": "Empty"}, files={"file": ("e.txt", b"", "text/plain")})
    assert r.status_code == 400


def test_oversize_upload_rejected(client, admin_h, monkeypatch):
    monkeypatch.setattr("app.api.admin.settings.max_upload_size_mb", 0)
    r = client.post("/admin/upload", headers=admin_h, data={"title": "Big"}, files={"file": ("b.txt", b"x" * 10, "text/plain")})
    assert r.status_code == 413


def test_failed_processing_visible_and_retry(client, admin_h, monkeypatch):
    calls = {"n": 0}
    real = __import__("app.ingestion.embedding", fromlist=["x"]).embed_texts

    def boom(texts):
        calls["n"] += 1
        raise RuntimeError("embedding service down")
    monkeypatch.setattr("app.ingestion.embedding.embed_texts", boom)
    monkeypatch.setattr("app.api.admin.time.sleep", lambda s: None)
    vid = upload_and_approve(client, admin_h, "Return Policy", POLICY)
    row = client.get("/admin/documents", headers=admin_h).json()["documents"][0]
    assert row["status"] == "Failed" and "embedding service down" in row["error_message"] and calls["n"] == 2  # auto-retried once
    monkeypatch.setattr("app.ingestion.embedding.embed_texts", real)
    monkeypatch.setattr("app.ingestion.embedding.embed_texts", __import__("tests.conftest", fromlist=["x"]).fake_embed)
    assert client.post(f"/admin/versions/{vid}/retry", headers=admin_h).status_code == 200
    assert client.get("/admin/documents", headers=admin_h).json()["documents"][0]["status"] == "Active"


def test_delete_document_removes_everything(client, admin_h):
    upload_and_approve(client, admin_h, "Return Policy", POLICY)
    doc_id = client.get("/admin/documents", headers=admin_h).json()["documents"][0]["document_id"]
    assert client.delete(f"/admin/documents/{doc_id}", headers=admin_h).status_code == 200
    assert client.get("/admin/documents", headers=admin_h).json()["total"] == 0
    assert client.delete(f"/admin/documents/{doc_id}", headers=admin_h).status_code == 404


# ------------------------------------------------------------------ chat + document-level access
def ask(client, h, q, **kw):
    return client.post("/chat/ask", headers=h, json={"question": q, **kw})


def test_admin_and_employee_can_both_query(client, admin_h, emp_h):
    upload_and_approve(client, admin_h, "Return Policy", POLICY)
    for h in (admin_h, emp_h):
        r = ask(client, h, "Can opened items be returned within 30 days with a receipt?")
        assert r.status_code == 200, r.text
        body = r.json()
        assert not body["is_refusal"] and body["citations"][0]["document_title"] == "Return Policy"


def test_restricted_document_hidden_from_unauthorized_employee(client, admin_h, emp_h):
    upload_and_approve(client, admin_h, "Executive Compensation", SECRET, access="restricted")
    q = "Who approves senior bonus payouts?"
    assert ask(client, emp_h, q).json()["is_refusal"] is True           # employee has no grant
    assert ask(client, admin_h, q).json()["is_refusal"] is False        # admin sees everything
    emp_id = next(u["id"] for u in client.get("/admin/users", headers=admin_h).json()["users"] if u["username"] == "emp")
    assert client.put(f"/admin/users/{emp_id}/documents", headers=admin_h, json={"document_ids": [
        client.get("/admin/documents", headers=admin_h).json()["documents"][0]["document_id"]]}).status_code == 200
    assert ask(client, emp_h, q).json()["is_refusal"] is False          # now granted
    assert client.get("/chat/suggestions", headers=emp_h).json()["suggestions"]


def test_conversation_persistence_ownership_feedback(client, admin_h, emp_h):
    upload_and_approve(client, admin_h, "Return Policy", POLICY)
    r = ask(client, emp_h, "Can opened items be returned within 30 days with a receipt?").json()
    cid = r["conversation_id"]
    r2 = ask(client, emp_h, "And what about a receipt?", conversation_id=cid).json()
    assert r2["conversation_id"] == cid
    msgs = client.get(f"/chat/conversations/{cid}/messages", headers=emp_h).json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert client.get("/chat/conversations", headers=emp_h).json()["conversations"][0]["message_count"] == 4
    # other users (even admins) cannot read or write into it
    assert client.get(f"/chat/conversations/{cid}/messages", headers=admin_h).status_code == 404
    assert ask(client, admin_h, "hi", conversation_id=cid).status_code == 404
    assert client.delete(f"/chat/conversations/{cid}", headers=admin_h).status_code == 404
    mid = msgs[1]["id"]
    assert client.post(f"/chat/conversations/{mid}/feedback", headers=admin_h, json={"helpful": True}).status_code == 404
    assert client.post(f"/chat/conversations/{mid}/feedback", headers=emp_h, json={"helpful": False}).status_code == 200
    assert client.get(f"/chat/conversations/{cid}/messages", headers=emp_h).json()["messages"][1]["helpful"] is False
    stats = client.get("/chat/me/stats", headers=emp_h).json()
    assert stats["questions_30d"] == 2 and stats["rated"] == 1
    assert client.delete(f"/chat/conversations/{cid}", headers=emp_h).status_code == 200


def test_stream_endpoint_events(client, admin_h, emp_h):
    import json
    upload_and_approve(client, admin_h, "Return Policy", POLICY)
    r = client.post("/chat/ask-stream", headers=emp_h, json={"question": "Can opened items be returned within 30 days with a receipt?"})
    events = [json.loads(l) for l in r.text.splitlines() if l]
    types = [e["type"] for e in events]
    assert types[0] == "meta" and "token" in types and types[-1] == "done"
    assert "citations" in types and events[-1]["message_id"]


def test_irrelevant_question_refused(client, admin_h, emp_h):
    upload_and_approve(client, admin_h, "Return Policy", POLICY)
    assert ask(client, emp_h, "Who won the cricket world cup in 1983?").json()["is_refusal"] is True


def test_chat_validation(client, emp_h):
    assert client.post("/chat/ask", headers=emp_h, json={"question": ""}).status_code == 422


# ------------------------------------------------------------------ users + audit + health
def test_user_management_and_audit(client, admin_h):
    r = client.post("/admin/users", headers=admin_h, json={"username": "newbie", "password": "Passw0rd!!", "role": "employee"})
    assert r.status_code == 201
    assert client.post("/admin/users", headers=admin_h, json={"username": "newbie", "password": "Passw0rd!!"}).status_code == 409
    assert client.post("/admin/users", headers=admin_h, json={"username": "x", "password": "short"}).status_code == 422
    login(client, "newbie", "Passw0rd!!")
    ev = client.get("/admin/audit?search=newbie", headers=admin_h).json()
    assert ev["total"] >= 2


def test_change_password(client, emp_h):
    assert client.post("/auth/change-password", headers=emp_h, json={"current_password": "nope", "new_password": "NewPassw0rd!"}).status_code == 400
    assert client.post("/auth/change-password", headers=emp_h, json={"current_password": "Employee@123", "new_password": "NewPassw0rd!"}).status_code == 200
    login(client, "emp", "NewPassw0rd!")


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/health/ready").json()["checks"]["database"] == "ok"
