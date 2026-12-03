"""Document/DocumentVersion read-write helpers used by the Admin ingestion flow."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.storage.sqlite_db import get_connection


@dataclass
class DocumentRow:
    id: int
    title: str
    category: str
    current_version_id: int | None
    access_level: str = "all"


@dataclass
class DocumentVersionRow:
    id: int
    document_id: int
    version: str
    effective_from: str
    effective_to: str | None
    status: str
    file_path: str | None
    description: str | None = None
    extracted_by: str | None = None
    reviewed_by_admin: int = 0
    prompt_injection_flag: int = 0
    created_at: str | None = None
    error_message: str | None = None
    file_hash: str | None = None
    file_size: int | None = None
    uploaded_by: str | None = None


@dataclass
class ChunkRow:
    id: int
    document_version_id: int
    section: str | None
    page: int | None
    chunk_text: str
    embedding_ref: str | None


def get_document(document_id: int) -> DocumentRow | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        return DocumentRow(**dict(row)) if row else None


def get_document_by_title(title: str) -> DocumentRow | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE lower(title) = lower(?)", (title,)
        ).fetchone()
        return DocumentRow(**dict(row)) if row else None


def get_active_version(document_id: int) -> DocumentVersionRow | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM document_versions WHERE document_id = ? AND status = 'active' "
            "ORDER BY effective_from DESC LIMIT 1",
            (document_id,),
        ).fetchone()
        return DocumentVersionRow(**dict(row)) if row else None


def create_document(title: str, category: str) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO documents (title, category) VALUES (?, ?)", (title, category)
        )
        conn.commit()
        return cursor.lastrowid


def create_pending_version(
    document_id: int,
    version: str,
    effective_from: date,
    description: str,
    extracted_by: str,
    prompt_injection_flag: bool,
    uploaded_by: str | None = None,
    file_hash: str | None = None,
    file_size: int | None = None,
) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO document_versions
               (document_id, version, effective_from, status, description,
                extracted_by, reviewed_by_admin, prompt_injection_flag,
                uploaded_by, file_hash, file_size)
               VALUES (?, ?, ?, 'pending', ?, ?, 1, ?, ?, ?, ?)""",
            (
                document_id,
                version,
                effective_from.isoformat(),
                description,
                extracted_by,
                int(prompt_injection_flag),
                uploaded_by,
                file_hash,
                file_size,
            ),
        )
        conn.commit()
        return cursor.lastrowid


def get_version(document_version_id: int) -> DocumentVersionRow | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM document_versions WHERE id = ?", (document_version_id,)
        ).fetchone()
        return DocumentVersionRow(**dict(row)) if row else None


def update_version_status(document_version_id: int, status: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE document_versions SET status = ? WHERE id = ?", (status, document_version_id)
        )
        conn.commit()


def activate_version(document_id: int, new_version_id: int, effective_from: str) -> None:
    """Supersedes any other active version of this document and promotes the new one.
    Runs as a single connection/transaction so the flip is all-or-nothing."""
    new_from_date = datetime.fromisoformat(effective_from).date()
    prior_day = (new_from_date - timedelta(days=1)).isoformat()
    with get_connection() as conn:
        conn.execute(
            """UPDATE document_versions SET status = 'superseded', effective_to = ?
               WHERE document_id = ? AND status = 'active' AND id != ?""",
            (prior_day, document_id, new_version_id),
        )
        conn.execute(
            "UPDATE document_versions SET status = 'active' WHERE id = ?", (new_version_id,)
        )
        conn.execute(
            "UPDATE documents SET current_version_id = ? WHERE id = ?", (new_version_id, document_id)
        )
        conn.commit()


def insert_chunk(
    document_version_id: int, section: str | None, page: int | None, chunk_text: str
) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO chunks (document_version_id, section, page, chunk_text)
               VALUES (?, ?, ?, ?)""",
            (document_version_id, section, page, chunk_text),
        )
        conn.commit()
        return cursor.lastrowid


def set_chunk_embedding_ref(chunk_id: int, embedding_ref: str) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE chunks SET embedding_ref = ? WHERE id = ?", (embedding_ref, chunk_id))
        conn.commit()


def list_chunks(document_version_id: int) -> list[ChunkRow]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM chunks WHERE document_version_id = ?", (document_version_id,)
        ).fetchall()
        return [ChunkRow(**dict(r)) for r in rows]


def delete_chunks_for_version(document_version_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM chunks WHERE document_version_id = ?", (document_version_id,))
        conn.commit()


def set_version_file_path(document_version_id: int, file_path: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE document_versions SET file_path = ? WHERE id = ?",
            (file_path, document_version_id),
        )
        conn.commit()


def list_versions(document_id: int) -> list[DocumentVersionRow]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM document_versions WHERE document_id = ? ORDER BY effective_from DESC",
            (document_id,),
        ).fetchall()
        return [DocumentVersionRow(**dict(r)) for r in rows]


def list_eligible_version_ids(categories: list[str], as_of: date | None) -> list[int]:
    """Current-policy questions (as_of=None) resolve only to 'active' versions (FR-031, FR-033).
    Historical questions resolve to whichever version's effective range contains the date (FR-032),
    whether that version is now active or already superseded."""
    if not categories:
        return []
    placeholders = ",".join("?" for _ in categories)
    with get_connection() as conn:
        if as_of is None:
            rows = conn.execute(
                f"""SELECT dv.id FROM document_versions dv
                    JOIN documents d ON dv.document_id = d.id
                    WHERE d.category IN ({placeholders}) AND dv.status = 'active'""",
                categories,
            ).fetchall()
        else:
            as_of_str = as_of.isoformat()
            rows = conn.execute(
                f"""SELECT dv.id FROM document_versions dv
                    JOIN documents d ON dv.document_id = d.id
                    WHERE d.category IN ({placeholders})
                      AND dv.status IN ('active', 'superseded')
                      AND dv.effective_from <= ?
                      AND (dv.effective_to IS NULL OR dv.effective_to >= ?)""",
                [*categories, as_of_str, as_of_str],
            ).fetchall()
        return [r[0] for r in rows]


def get_chunks_by_version_ids(version_ids: list[int]) -> list[dict]:
    if not version_ids:
        return []
    placeholders = ",".join("?" for _ in version_ids)
    with get_connection() as conn:
        rows = conn.execute(
            f"""SELECT c.id as chunk_id, c.document_version_id, c.section, c.page, c.chunk_text,
                       dv.version, dv.effective_from, dv.effective_to, d.title as document_title
                FROM chunks c
                JOIN document_versions dv ON c.document_version_id = dv.id
                JOIN documents d ON dv.document_id = d.id
                WHERE c.document_version_id IN ({placeholders})""",
            version_ids,
        ).fetchall()
        return [dict(r) for r in rows]


def list_all_documents() -> list[DocumentRow]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM documents ORDER BY title").fetchall()
        return [DocumentRow(**dict(r)) for r in rows]


def get_kb_stats() -> dict:
    """Admin dashboard basics: document/version counts by category and status."""
    with get_connection() as conn:
        total_documents = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        status_counts = dict(
            conn.execute(
                "SELECT status, COUNT(*) FROM document_versions GROUP BY status"
            ).fetchall()
        )
        category_counts = dict(
            conn.execute("SELECT category, COUNT(*) FROM documents GROUP BY category").fetchall()
        )
        return {
            "total_documents": total_documents,
            "status_counts": status_counts,
            "category_counts": category_counts,
        }


def delete_document(document_id: int) -> None:
    """Delete a document and all its versions and chunks."""
    with get_connection() as conn:
        # Delete all chunks for all versions of this document
        conn.execute("""
            DELETE FROM chunks WHERE document_version_id IN (
                SELECT id FROM document_versions WHERE document_id = ?
            )
        """, (document_id,))

        # Delete all versions of this document
        conn.execute("DELETE FROM document_versions WHERE document_id = ?", (document_id,))

        # Delete the document itself
        conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))

        conn.commit()


def get_chunks(version_id: int) -> list[ChunkRow]:
    """Alias for list_chunks for consistency."""
    return list_chunks(version_id)


# ---------------------------------------------------------------- v2 additions
def set_version_error(version_id: int, message: str | None) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE document_versions SET error_message = ? WHERE id = ?", (message, version_id))
        conn.commit()


def find_version_by_hash(file_hash: str) -> dict | None:
    """Duplicate detection: an identical file that is already in the knowledge base."""
    with get_connection() as conn:
        row = conn.execute(
            """SELECT dv.id, dv.version, dv.status, d.title FROM document_versions dv
               JOIN documents d ON d.id = dv.document_id
               WHERE dv.file_hash = ? AND dv.status IN ('active','processing','pending','superseded')
               LIMIT 1""", (file_hash,)).fetchone()
        return dict(row) if row else None


def set_access_level(document_id: int, level: str) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE documents SET access_level = ? WHERE id = ?", (level, document_id))
        conn.commit()


def get_access_user_ids(document_id: int) -> list[int]:
    with get_connection() as conn:
        return [r[0] for r in conn.execute(
            "SELECT user_id FROM document_access WHERE document_id = ?", (document_id,))]


def set_document_users(document_id: int, user_ids: list[int]) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM document_access WHERE document_id = ?", (document_id,))
        conn.executemany("INSERT OR IGNORE INTO document_access (document_id, user_id) VALUES (?, ?)",
                         [(document_id, u) for u in user_ids])
        conn.commit()


def get_user_document_ids(user_id: int) -> list[int]:
    with get_connection() as conn:
        return [r[0] for r in conn.execute("SELECT document_id FROM document_access WHERE user_id = ?", (user_id,))]


def set_user_documents(user_id: int, document_ids: list[int]) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM document_access WHERE user_id = ?", (user_id,))
        conn.executemany("INSERT OR IGNORE INTO document_access (document_id, user_id) VALUES (?, ?)",
                         [(d, user_id) for d in document_ids])
        conn.commit()


def allowed_document_ids(user_id: int, role: str) -> set[int] | None:
    """None = unrestricted (admin). Employees: 'all' documents plus 'restricted' documents they were granted."""
    if role == "admin":
        return None
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT id FROM documents WHERE access_level = 'all'
               UNION SELECT document_id FROM document_access WHERE user_id = ?""", (user_id,)).fetchall()
        return {r[0] for r in rows}


def filter_version_ids_by_documents(version_ids: list[int], document_ids: set[int]) -> list[int]:
    if not version_ids or not document_ids:
        return []
    ph = ",".join("?" for _ in version_ids)
    with get_connection() as conn:
        rows = conn.execute(f"SELECT id, document_id FROM document_versions WHERE id IN ({ph})", version_ids).fetchall()
        return [r[0] for r in rows if r[1] in document_ids]


def list_accessible_documents(allowed: set[int] | None) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT d.id, d.title, d.category FROM documents d
               WHERE EXISTS (SELECT 1 FROM document_versions v WHERE v.document_id = d.id AND v.status = 'active')
               ORDER BY d.title""").fetchall()
        return [dict(r) for r in rows if allowed is None or r["id"] in allowed]


def list_version_rows() -> list[dict]:
    """Flat, query-friendly listing for the admin Documents table (single query, no N+1)."""
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT dv.id AS version_id, d.id AS document_id, d.title, d.category, d.access_level,
                      dv.version, dv.status, dv.effective_from, dv.effective_to, dv.description,
                      dv.file_path, dv.file_size, dv.uploaded_by, dv.error_message, dv.created_at,
                      dv.prompt_injection_flag,
                      (SELECT COUNT(*) FROM chunks c WHERE c.document_version_id = dv.id) AS chunk_count,
                      (SELECT COUNT(*) FROM document_access a WHERE a.document_id = d.id) AS granted_users
               FROM document_versions dv JOIN documents d ON d.id = dv.document_id
               ORDER BY dv.created_at DESC, dv.id DESC""").fetchall()
        return [dict(r) for r in rows]


def get_version_with_document(version_id: int) -> dict | None:
    for r in list_version_rows():
        if r["version_id"] == version_id:
            return r
    return None


def delete_version(version_id: int) -> int:
    """Delete one version; returns its document_id. Removes the document if it was the last version."""
    with get_connection() as conn:
        row = conn.execute("SELECT document_id FROM document_versions WHERE id = ?", (version_id,)).fetchone()
        if not row:
            return 0
        doc_id = row[0]
        conn.execute("DELETE FROM chunks WHERE document_version_id = ?", (version_id,))
        conn.execute("DELETE FROM document_versions WHERE id = ?", (version_id,))
        remaining = conn.execute("SELECT COUNT(*) FROM document_versions WHERE document_id = ?", (doc_id,)).fetchone()[0]
        if remaining == 0:
            conn.execute("DELETE FROM document_access WHERE document_id = ?", (doc_id,))
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        else:
            conn.execute("""UPDATE documents SET current_version_id =
                (SELECT id FROM document_versions WHERE document_id = ? AND status = 'active'
                 ORDER BY effective_from DESC LIMIT 1) WHERE id = ?""", (doc_id, doc_id))
        conn.commit()
        return doc_id
