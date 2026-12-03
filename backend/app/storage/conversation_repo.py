"""Conversation/Message/Feedback persistence for session history and feedback (FR-046–FR-049)."""
from app.storage.sqlite_db import get_connection


def get_or_create_conversation(employee_session_id: str) -> int:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM conversations WHERE employee_session_id = ? ORDER BY id DESC LIMIT 1",
            (employee_session_id,),
        ).fetchone()
        if row:
            return row[0]
        cursor = conn.execute(
            "INSERT INTO conversations (employee_session_id) VALUES (?)", (employee_session_id,)
        )
        conn.commit()
        return cursor.lastrowid


def add_message(
    conversation_id: int,
    role: str,
    text: str,
    citations_json: str | None,
    confidence: float | None,
    is_refusal: bool,
) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO messages (conversation_id, role, text, citations, confidence, is_refusal)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (conversation_id, role, text, citations_json, confidence, int(is_refusal)),
        )
        conn.commit()
        return cursor.lastrowid


def add_feedback(message_id: int, helpful: bool, comment: str | None = None) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO feedback (message_id, helpful, comment) VALUES (?, ?, ?)",
            (message_id, int(helpful), comment),
        )
        conn.commit()


def list_messages(conversation_id: int) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id", (conversation_id,)
        ).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------- v2 additions
def create_conversation(username: str, title: str | None = None) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO conversations (employee_session_id, title, updated_at) VALUES (?, ?, datetime('now'))",
            (username, title))
        conn.commit()
        return cur.lastrowid


def get_conversation_owner(conversation_id: int) -> str | None:
    with get_connection() as conn:
        row = conn.execute("SELECT employee_session_id FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return row[0] if row else None


def get_message_owner(message_id: int) -> str | None:
    with get_connection() as conn:
        row = conn.execute(
            """SELECT c.employee_session_id FROM messages m JOIN conversations c ON c.id = m.conversation_id
               WHERE m.id = ?""", (message_id,)).fetchone()
        return row[0] if row else None


def set_title_if_empty(conversation_id: int, title: str) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE conversations SET title = ? WHERE id = ? AND (title IS NULL OR title = '')",
                     (title[:80], conversation_id))
        conn.commit()


def rename_conversation(conversation_id: int, title: str) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE conversations SET title = ? WHERE id = ?", (title[:80], conversation_id))
        conn.commit()


def touch(conversation_id: int) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE conversations SET updated_at = datetime('now') WHERE id = ?", (conversation_id,))
        conn.commit()


def list_conversations(username: str, search: str | None = None) -> list[dict]:
    q = """SELECT c.id, COALESCE(c.title, 'New conversation') AS title, c.created_at,
                  COALESCE(c.updated_at, c.created_at) AS updated_at,
                  (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
           FROM conversations c WHERE c.employee_session_id = ?
             AND EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id)"""
    args: list = [username]
    if search:
        q += " AND (c.title LIKE ? OR EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND m.text LIKE ?))"
        args += [f"%{search}%", f"%{search}%"]
    q += " ORDER BY updated_at DESC, c.id DESC"
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q, args).fetchall()]


def get_messages(conversation_id: int) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT m.*, (SELECT f.helpful FROM feedback f WHERE f.message_id = m.id ORDER BY f.id DESC LIMIT 1) AS helpful
               FROM messages m WHERE m.conversation_id = ? ORDER BY m.id""", (conversation_id,)).fetchall()
        return [dict(r) for r in rows]


def delete_conversation(conversation_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM feedback WHERE message_id IN (SELECT id FROM messages WHERE conversation_id = ?)", (conversation_id,))
        conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        conn.commit()


def set_feedback(message_id: int, helpful: bool, comment: str | None = None) -> None:
    """One rating per message: re-rating replaces the previous one."""
    with get_connection() as conn:
        conn.execute("DELETE FROM feedback WHERE message_id = ?", (message_id,))
        conn.execute("INSERT INTO feedback (message_id, helpful, comment) VALUES (?, ?, ?)",
                     (message_id, int(helpful), comment))
        conn.commit()


def user_stats(username: str) -> dict:
    with get_connection() as conn:
        q = conn.execute(
            """SELECT COUNT(*) FROM messages m JOIN conversations c ON c.id = m.conversation_id
               WHERE c.employee_session_id = ? AND m.role = 'user' AND m.timestamp >= datetime('now','-30 days')""",
            (username,)).fetchone()[0]
        convs = conn.execute(
            """SELECT COUNT(*) FROM conversations c WHERE c.employee_session_id = ?
               AND EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id)
               AND COALESCE(c.updated_at, c.created_at) >= datetime('now','-30 days')""", (username,)).fetchone()[0]
        fb = conn.execute(
            """SELECT SUM(f.helpful), COUNT(*) FROM feedback f JOIN messages m ON m.id = f.message_id
               JOIN conversations c ON c.id = m.conversation_id WHERE c.employee_session_id = ?""", (username,)).fetchone()
        return {"questions_30d": q, "conversations_30d": convs,
                "rated": fb[1] or 0, "helpful": fb[0] or 0}
