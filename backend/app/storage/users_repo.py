"""User accounts (replaces the flat credentials.json; the file is still imported once on first start)."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import hash_password
from app.storage.sqlite_db import get_connection

logger = get_logger(__name__)
_PUBLIC = "id, username, full_name, role, is_active, last_login_at, created_at"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_by_username(username: str) -> dict | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return dict(row) if row else None


def get_by_id(user_id: int) -> dict | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def list_users() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            f"""SELECT {_PUBLIC},
                (SELECT COUNT(*) FROM conversations c WHERE c.employee_session_id = users.username) AS conversations
                FROM users ORDER BY role, username""").fetchall()
        return [dict(r) for r in rows]


def create_user(username: str, password: str, role: str = "employee", full_name: str = "",
                password_hash: str | None = None) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO users (username, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
            (username, full_name or username, password_hash or hash_password(password), role))
        conn.commit()
        return cur.lastrowid


def update_user(user_id: int, **fields) -> None:
    allowed = {"full_name", "role", "is_active", "password_hash"}
    sets = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not sets:
        return
    with get_connection() as conn:
        conn.execute(f"UPDATE users SET {', '.join(f'{k} = ?' for k in sets)} WHERE id = ?",
                     [*sets.values(), user_id])
        conn.commit()


def count_active_admins() -> int:
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1").fetchone()[0]


def is_locked(user: dict) -> bool:
    if not user.get("locked_until"):
        return False
    return datetime.strptime(user["locked_until"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc) > datetime.now(timezone.utc)


def record_failed_login(user_id: int) -> None:
    with get_connection() as conn:
        n = conn.execute("SELECT failed_attempts FROM users WHERE id = ?", (user_id,)).fetchone()[0] + 1
        locked = None
        if n >= settings.login_max_attempts:
            locked = (datetime.now(timezone.utc) + timedelta(minutes=settings.login_lockout_minutes)).strftime("%Y-%m-%d %H:%M:%S")
            n = 0
        conn.execute("UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?", (n, locked, user_id))
        conn.commit()


def record_login(user_id: int, new_hash: str | None = None) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL, last_login_at = ? WHERE id = ?",
                     (_now(), user_id))
        if new_hash:
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
        conn.commit()


def seed_users() -> None:
    """First-start bootstrap: import legacy credentials.json, else create users from SEED_* env vars."""
    with get_connection() as conn:
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
            return
    path = Path(settings.credentials_file)
    created = 0
    if path.exists():
        try:
            for u in json.loads(path.read_text(encoding="utf-8")).get("users", []):
                create_user(u["username"], "", u.get("role", "employee"), u.get("username"), password_hash=u["password_sha256"])
                created += 1
        except Exception:  # noqa: BLE001
            logger.exception("Could not import legacy credentials file")
    for uname, pw, role in ((settings.seed_admin_username, settings.seed_admin_password, "admin"),
                            (settings.seed_employee_username, settings.seed_employee_password, "employee")):
        if uname and pw and not get_by_username(uname):
            create_user(uname, pw, role)
            created += 1
    if created:
        logger.info("Seeded %d user(s)", created)
    else:
        logger.warning("No users exist. Set SEED_ADMIN_USERNAME/SEED_ADMIN_PASSWORD or run scripts/create_user.py")
