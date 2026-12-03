"""Durable store for uploads awaiting admin review (survives restarts and multiple workers)."""
import json
import shutil
import time
import uuid
from pathlib import Path

from app.core.config import settings

_TTL_SECONDS = 24 * 3600


def _dir() -> Path:
    d = Path(settings.file_storage_path).parent / "pending"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _purge_expired() -> None:
    now = time.time()
    for meta in _dir().glob("*.json"):
        if now - meta.stat().st_mtime > _TTL_SECONDS:
            discard(meta.stem)


def create(temp_path: str, meta: dict) -> str:
    _purge_expired()
    pid = str(uuid.uuid4())
    suffix = Path(meta["filename"]).suffix.lower()
    dest = _dir() / f"{pid}{suffix}"
    shutil.move(temp_path, dest)
    (_dir() / f"{pid}.json").write_text(json.dumps({**meta, "file": str(dest)}), encoding="utf-8")
    return pid


def get(pid: str) -> dict | None:
    try:
        uuid.UUID(pid)  # reject path-traversal style ids
        return json.loads((_dir() / f"{pid}.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def discard(pid: str) -> None:
    meta = get(pid)
    if meta:
        Path(meta["file"]).unlink(missing_ok=True)
    (_dir() / f"{pid}.json").unlink(missing_ok=True)
