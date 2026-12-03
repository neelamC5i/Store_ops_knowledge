"""Shared fixtures. Heavy/online dependencies (embedding model, LLM) are replaced with deterministic fakes
so the API suite runs offline and fast."""
import hashlib
import math
import sys
import types
from datetime import date

import pytest

try:  # keep the suite runnable where sentence-transformers is not installed
    import sentence_transformers  # noqa: F401
except Exception:  # noqa: BLE001
    stub = types.ModuleType("sentence_transformers")

    class _Stub:
        def __init__(self, *a, **k): pass

        def encode(self, texts, convert_to_numpy=True):
            import numpy as np
            return np.array(fake_embed(texts))
    stub.SentenceTransformer = _Stub
    sys.modules["sentence_transformers"] = stub


def fake_embed(texts):
    """Bag-of-words hashing embedding: texts sharing words are close in cosine space."""
    out = []
    for t in texts:
        v = [0.0] * 128
        for w in t.lower().split():
            w = w.strip(".,?!:;()")
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 128] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([x / n for x in v])
    return out


class FakeProvider:
    def classify_intent(self, question):
        from app.models.schemas import IntentResult
        return IntentResult(category="Unknown", detected_date=None)

    def extract_metadata(self, text, filename):
        from app.models.schemas import MetadataDraft
        return MetadataDraft(category="Procedures", doc_type="TXT", version="v1", effective_from=date(2024, 1, 1),
                             description="Test doc", extracted_by="llm")

    def generate_answer(self, question, evidence):
        yield "Opened items "
        yield "can be returned."


@pytest.fixture()
def env(tmp_path, monkeypatch):
    from app.core.config import settings
    from app.storage import vector_store
    monkeypatch.setattr(settings, "sqlite_db_path", str(tmp_path / "t.db"))
    monkeypatch.setattr(settings, "vector_index_path", str(tmp_path / "vec"))
    monkeypatch.setattr(settings, "file_storage_path", str(tmp_path / "data" / "originals"))
    monkeypatch.setattr(settings, "secret_key", "test-secret")
    monkeypatch.setattr(settings, "seed_admin_username", "admin")
    monkeypatch.setattr(settings, "seed_admin_password", "Admin@12345")
    monkeypatch.setattr(settings, "seed_employee_username", "emp")
    monkeypatch.setattr(settings, "seed_employee_password", "Employee@123")
    monkeypatch.setattr(settings, "credentials_file", str(tmp_path / "none.json"))
    monkeypatch.setattr(vector_store, "_client", vector_store.chromadb.PersistentClient(path=str(tmp_path / "vec")))
    monkeypatch.setattr("app.ingestion.embedding.embed_texts", fake_embed)
    monkeypatch.setattr("app.retrieval.hybrid_search.embed_query", lambda q: fake_embed([q])[0])
    for mod in ("app.api.chat", "app.api.admin"):
        monkeypatch.setattr(f"{mod}.get_provider", lambda: FakeProvider())
    yield tmp_path


@pytest.fixture()
def client(env):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:  # runs lifespan: init_db + seed users
        yield c


def login(client, username, password):
    r = client.post("/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def admin_h(client):
    return login(client, "admin", "Admin@12345")


@pytest.fixture()
def emp_h(client):
    return login(client, "emp", "Employee@123")
