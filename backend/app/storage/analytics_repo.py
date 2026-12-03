"""Real, query-derived metrics for the admin dashboard (nothing here is hardcoded)."""
import json
from datetime import date, timedelta

from app.storage.sqlite_db import get_connection


def dashboard(days: int = 14) -> dict:
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    prev_start = (date.today() - timedelta(days=2 * days - 1)).isoformat()
    with get_connection() as conn:
        status_counts = dict(conn.execute("SELECT status, COUNT(*) FROM document_versions GROUP BY status").fetchall())
        total_docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        docs_month = conn.execute(
            "SELECT COUNT(*) FROM documents d WHERE (SELECT MIN(created_at) FROM document_versions v WHERE v.document_id=d.id) >= datetime('now','-30 days')").fetchone()[0]
        q_now = conn.execute("SELECT COUNT(*) FROM messages WHERE role='user' AND date(timestamp) >= ?", (start,)).fetchone()[0]
        q_prev = conn.execute("SELECT COUNT(*) FROM messages WHERE role='user' AND date(timestamp) >= ? AND date(timestamp) < ?",
                              (prev_start, start)).fetchone()[0]
        daily = dict(conn.execute(
            "SELECT date(timestamp), COUNT(*) FROM messages WHERE role='user' AND date(timestamp) >= ? GROUP BY 1", (start,)).fetchall())
        active_users = conn.execute(
            """SELECT COUNT(DISTINCT c.employee_session_id) FROM messages m JOIN conversations c ON c.id = m.conversation_id
               WHERE m.role='user' AND date(m.timestamp) >= ?""", (start,)).fetchone()[0]
        refusals = conn.execute("SELECT COUNT(*) FROM messages WHERE role='assistant' AND is_refusal=1 AND date(timestamp) >= ?", (start,)).fetchone()[0]
        answered = conn.execute("SELECT COUNT(*) FROM messages WHERE role='assistant' AND date(timestamp) >= ?", (start,)).fetchone()[0]
        fb = conn.execute("SELECT SUM(f.helpful), COUNT(*) FROM feedback f").fetchone()
        uploads = dict(conn.execute(
            "SELECT date(created_at), COUNT(*) FROM document_versions WHERE date(created_at) >= ? GROUP BY 1", (start,)).fetchall())
        cat_by_title = {r[0]: r[1] for r in conn.execute("SELECT title, category FROM documents")}
        cites = conn.execute("SELECT citations FROM messages WHERE role='assistant' AND citations IS NOT NULL AND date(timestamp) >= ?", (start,)).fetchall()
        failed = [dict(r) for r in conn.execute(
            """SELECT v.id AS version_id, d.title, v.version, v.error_message FROM document_versions v
               JOIN documents d ON d.id = v.document_id WHERE v.status='failed' ORDER BY v.id DESC LIMIT 5""")]
        processing = [dict(r) for r in conn.execute(
            """SELECT v.id AS version_id, d.title, v.version FROM document_versions v
               JOIN documents d ON d.id = v.document_id WHERE v.status IN ('processing','pending') ORDER BY v.id DESC LIMIT 5""")]
        top_users = [dict(r) for r in conn.execute(
            """SELECT c.employee_session_id AS username, COUNT(*) AS queries FROM messages m JOIN conversations c ON c.id=m.conversation_id
               WHERE m.role='user' AND date(m.timestamp) >= ? GROUP BY 1 ORDER BY 2 DESC LIMIT 5""", (start,))]
    top_docs: dict[str, int] = {}
    cat_counts: dict[str, int] = {}
    for (raw,) in cites:
        try:
            titles = {c["document_title"] for c in json.loads(raw)}
        except Exception:  # noqa: BLE001
            continue
        for t in titles:
            top_docs[t] = top_docs.get(t, 0) + 1
            cat = cat_by_title.get(t, "Other")
            cat_counts[cat] = cat_counts.get(cat, 0) + 1
    series = []
    for i in range(days):
        d = (date.today() - timedelta(days=days - 1 - i)).isoformat()
        series.append({"date": d, "queries": daily.get(d, 0), "uploads": uploads.get(d, 0)})
    ok = status_counts.get("active", 0) + status_counts.get("superseded", 0)
    total_versions = sum(status_counts.values())
    return {
        "documents": {"total": total_docs, "added_30d": docs_month, "status_counts": status_counts,
                      "processed": ok, "failed": status_counts.get("failed", 0),
                      "success_rate": round(100 * ok / total_versions) if total_versions else None},
        "queries": {"total": q_now, "previous": q_prev,
                    "change_pct": round(100 * (q_now - q_prev) / q_prev, 1) if q_prev else None,
                    "refusal_rate": round(100 * refusals / answered, 1) if answered else None,
                    "helpful_pct": round(100 * (fb[0] or 0) / fb[1]) if fb[1] else None, "rated": fb[1] or 0},
        "active_users": active_users, "series": series,
        "by_category": sorted(({"name": k, "count": v} for k, v in cat_counts.items()), key=lambda x: -x["count"]),
        "top_documents": sorted(({"title": k, "count": v} for k, v in top_docs.items()), key=lambda x: -x["count"])[:5],
        "top_users": top_users, "failed": failed, "processing": processing, "days": days,
    }


def document_query_counts() -> dict[str, int]:
    """How many answers cited each document title (all time)."""
    counts: dict[str, int] = {}
    with get_connection() as conn:
        for (raw,) in conn.execute("SELECT citations FROM messages WHERE role='assistant' AND citations IS NOT NULL"):
            try:
                for t in {c["document_title"] for c in json.loads(raw)}:
                    counts[t] = counts.get(t, 0) + 1
            except Exception:  # noqa: BLE001
                continue
    return counts
