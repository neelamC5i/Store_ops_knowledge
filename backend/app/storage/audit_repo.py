"""Append-only audit trail for security-relevant and administrative events."""
from app.core.logging import get_logger
from app.storage.sqlite_db import get_connection

logger = get_logger(__name__)


def log(username: str | None, action: str, detail: str = "", result: str = "success", ip: str | None = None) -> None:
    try:
        with get_connection() as conn:
            conn.execute("INSERT INTO audit_log (username, action, detail, result, ip) VALUES (?, ?, ?, ?, ?)",
                         (username, action, detail[:500], result, ip))
            conn.commit()
    except Exception:  # noqa: BLE001 — auditing must never break the request
        logger.exception("Failed to write audit log")


def list_events(search: str | None = None, result: str | None = None, action_prefix: str | None = None,
                page: int = 1, limit: int = 20) -> tuple[list[dict], int]:
    where, args = [], []
    if search:
        where.append("(username LIKE ? OR action LIKE ? OR detail LIKE ?)")
        args += [f"%{search}%"] * 3
    if result:
        where.append("result = ?"); args.append(result)
    if action_prefix:
        where.append("action LIKE ?"); args.append(f"{action_prefix}%")
    w = ("WHERE " + " AND ".join(where)) if where else ""
    with get_connection() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM audit_log {w}", args).fetchone()[0]
        rows = conn.execute(f"SELECT * FROM audit_log {w} ORDER BY id DESC LIMIT ? OFFSET ?",
                            [*args, limit, (page - 1) * limit]).fetchall()
        return [dict(r) for r in rows], total
