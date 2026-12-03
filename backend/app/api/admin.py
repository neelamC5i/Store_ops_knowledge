"""Admin endpoints. Every route requires an authenticated administrator (see deps.require_admin)."""
import hashlib
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import client_ip, require_admin
from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import hash_password
from app.ingestion import pipeline
from app.ingestion.extraction import extract_text
from app.ingestion.metadata_extraction import propose_metadata
from app.ingestion.validation import validate_upload
from app.llm.provider_interface import get_provider
from app.models.api_schemas import (AccessUpdate, ApproveUploadRequest, ApproveUploadResponse, DocumentRow,
                                    DocumentsListResponse, KBStatsResponse, MetadataDraftResponse, UploadResponse,
                                    UserCreate, UserDocumentsUpdate, UserUpdate)
from app.models.schemas import MetadataDraft
from app.storage import analytics_repo, audit_repo, documents_repo, pending_store, users_repo, vector_store
from app.storage.file_storage import save_original

logger = get_logger(__name__)
router = APIRouter(dependencies=[Depends(require_admin)])
_CHUNK = 1024 * 1024


def _fmt(value: str | None) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").strftime("%d %b %Y, %H:%M")
    except (TypeError, ValueError):
        return value or ""


# ------------------------------------------------------------------ upload workflow
@router.post("/upload", response_model=UploadResponse)
async def upload_document(request: Request, file: UploadFile = File(...), title: str = Form(..., min_length=1, max_length=200),
                          admin: dict = Depends(require_admin)):
    """Stage 1: validate, de-duplicate and extract proposed metadata. Nothing is indexed until approval."""
    if not file.filename:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File is required")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in {e.strip() for e in settings.allowed_extensions.split(",")} | {".csv"}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unsupported file type '{suffix}'")

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    sha, size = hashlib.sha256(), 0
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        while chunk := await file.read(_CHUNK):  # streamed: oversized files are rejected without buffering them all
            size += len(chunk)
            if size > max_bytes:
                tmp.close(); Path(tmp.name).unlink(missing_ok=True)
                raise HTTPException(413,
                                    f"File exceeds the {settings.max_upload_size_mb} MB limit")
            sha.update(chunk); tmp.write(chunk)
        temp_path = tmp.name
    file_hash = sha.hexdigest()

    def _fail(code: int, msg: str):
        Path(temp_path).unlink(missing_ok=True)
        audit_repo.log(admin["username"], "Upload rejected", f"{file.filename}: {msg}", "failed", client_ip(request))
        raise HTTPException(code, msg)

    dup = documents_repo.find_version_by_hash(file_hash)
    if dup:
        _fail(status.HTTP_409_CONFLICT, f"Duplicate file: identical to '{dup['title']}' {dup['version']} already in the knowledge base")
    validation = validate_upload(temp_path, file.filename)
    if not validation.ok:
        _fail(status.HTTP_400_BAD_REQUEST, validation.error)
    try:
        extracted = extract_text(temp_path, file.filename)
    except Exception:  # noqa: BLE001
        logger.exception("Text extraction failed")
        _fail(status.HTTP_400_BAD_REQUEST, "The file could not be read")
    if not extracted.full_text.strip():
        _fail(status.HTTP_400_BAD_REQUEST, "No extractable text found (scanned image PDF?). Upload a text-based file.")

    try:
        draft = propose_metadata(extracted.full_text, file.filename, get_provider())
    except Exception:  # noqa: BLE001 — LLM outage must not block uploads; admin fills the form manually
        logger.exception("Metadata proposal failed; falling back to manual metadata")
        draft = MetadataDraft(category="Procedures", doc_type=suffix.lstrip(".").upper(), version="v1",
                              effective_from=date.today(), description="", extracted_by="rule",
                              low_confidence=True)
    category = draft.category if draft.category in ("Procedures", "Promotions", "Safety") else "Procedures"
    existing = documents_repo.get_document_by_title(title)
    pid = pending_store.create(temp_path, {
        "filename": file.filename, "title": title, "file_hash": file_hash, "file_size": size,
        "uploaded_by": admin["username"], "extracted_by": draft.extracted_by,
        "prompt_injection_suspected": draft.prompt_injection_suspected})
    audit_repo.log(admin["username"], "Uploaded file", f"{file.filename} ({size} bytes) awaiting review", "success", client_ip(request))
    return UploadResponse(
        pending_id=pid, filename=file.filename, title=title, file_size=size,
        existing_document={"id": existing.id, "title": existing.title} if existing else None,
        draft=MetadataDraftResponse(
            category=category, doc_type=draft.doc_type, version=draft.version,
            effective_from=draft.effective_from.isoformat(), description=draft.description,
            extracted_by=draft.extracted_by, low_confidence=draft.low_confidence,
            prompt_injection_suspected=draft.prompt_injection_suspected))


def _process_with_retry(version_id: int, attempts: int = 2) -> None:
    """Background ingestion. A failed attempt is retried once (e.g. transient model/disk errors)."""
    for attempt in range(1, attempts + 1):
        ok, message = pipeline.process_pending_version(version_id)
        if ok:
            return
        logger.warning("Ingestion attempt %d/%d failed for version %s: %s", attempt, attempts, version_id, message)
        if attempt < attempts:
            time.sleep(1)
            documents_repo.update_version_status(version_id, "pending")


@router.post("/documents/{pending_id}/approve", response_model=ApproveUploadResponse)
def approve_upload(pending_id: str, body: ApproveUploadRequest, background: BackgroundTasks, request: Request,
                   admin: dict = Depends(require_admin)):
    pending = pending_store.get(pending_id)
    if not pending:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending upload not found or expired")
    title = body.title or pending["title"]
    try:
        existing = documents_repo.get_document_by_title(title)
        document_id = existing.id if existing else documents_repo.create_document(title, body.category)
        if not existing:
            documents_repo.set_access_level(document_id, body.access_level)
        version_id = documents_repo.create_pending_version(
            document_id=document_id, version=body.version, effective_from=body.effective_from,
            description=body.description, extracted_by=pending["extracted_by"],
            prompt_injection_flag=pending["prompt_injection_suspected"], uploaded_by=admin["username"],
            file_hash=pending["file_hash"], file_size=pending["file_size"])
        documents_repo.set_version_file_path(version_id, save_original(pending["file"], version_id, pending["filename"]))
        pending_store.discard(pending_id)
    except Exception as exc:
        logger.exception("Approval failed")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Could not register the document") from exc
    background.add_task(_process_with_retry, version_id)  # long-running work happens after the response
    audit_repo.log(admin["username"], "Approved document", f"{title} {body.version}", "success", client_ip(request))
    return ApproveUploadResponse(success=True, version_id=version_id, status="processing",
                                 message=f"'{title}' {body.version} accepted and is being processed")


@router.post("/documents/{pending_id}/reject")
def reject_upload(pending_id: str, request: Request, admin: dict = Depends(require_admin)):
    if not pending_store.get(pending_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending upload not found")
    pending_store.discard(pending_id)
    audit_repo.log(admin["username"], "Rejected upload", pending_id, "success", client_ip(request))
    return {"success": True, "message": "Upload rejected and discarded"}


@router.post("/versions/{version_id}/retry")
def retry_version(version_id: int, background: BackgroundTasks, request: Request, admin: dict = Depends(require_admin)):
    version = documents_repo.get_version(version_id)
    if not version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    if version.status != "failed":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Only failed versions can be retried (status is '{version.status}')")
    documents_repo.update_version_status(version_id, "pending")
    documents_repo.set_version_error(version_id, None)
    background.add_task(_process_with_retry, version_id)
    audit_repo.log(admin["username"], "Retried processing", f"version {version_id}", "success", client_ip(request))
    return {"success": True, "message": "Processing restarted"}


# ------------------------------------------------------------------ documents
@router.get("/kb-stats", response_model=KBStatsResponse)
def get_kb_stats():
    return KBStatsResponse(**documents_repo.get_kb_stats())


@router.get("/dashboard")
def dashboard(days: int = Query(14, ge=7, le=90)):
    return analytics_repo.dashboard(days)


_SORTABLE = {"title", "category", "version", "status", "effective_from", "created_at", "query_count"}


@router.get("/documents", response_model=DocumentsListResponse)
def list_documents(status_: str | None = Query(None, alias="status"), category: str | None = None,
                   search: str | None = None, sort: str = "created_at", order: str = "desc",
                   page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100)):
    counts = analytics_repo.document_query_counts()
    rows = documents_repo.list_version_rows()
    if status_:
        rows = [r for r in rows if r["status"].lower() == status_.lower()]
    if category:
        rows = [r for r in rows if r["category"].lower() == category.lower()]
    if search:
        rows = [r for r in rows if search.lower() in r["title"].lower()]
    for r in rows:
        r["query_count"] = counts.get(r["title"], 0)
    key = sort if sort in _SORTABLE else "created_at"
    rows.sort(key=lambda r: (r.get(key) is None, str(r.get(key)).lower() if isinstance(r.get(key), str) else r.get(key) or 0),
              reverse=(order == "desc"))
    page_rows = rows[(page - 1) * limit: page * limit]
    return DocumentsListResponse(total=len(rows), page=page, limit=limit, documents=[
        DocumentRow(id=r["version_id"], document_id=r["document_id"], title=r["title"], category=r["category"],
                    type=Path(r["file_path"]).suffix.lstrip(".").upper() if r["file_path"] else "",
                    version=r["version"], status=r["status"].capitalize(), uploaded_on=_fmt(r["created_at"]),
                    uploaded_by=r["uploaded_by"], effective_from=r["effective_from"], effective_to=r["effective_to"],
                    description=r["description"], access_level=r["access_level"], granted_users=r["granted_users"],
                    file_size=r["file_size"], chunk_count=r["chunk_count"], error_message=r["error_message"],
                    prompt_injection_flag=bool(r["prompt_injection_flag"]), query_count=r["query_count"])
        for r in page_rows])


@router.get("/versions/{version_id}/file")
def download_version(version_id: int, request: Request, admin: dict = Depends(require_admin)):
    row = documents_repo.get_version_with_document(version_id)
    if not row or not row["file_path"] or not Path(row["file_path"]).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Original file not available")
    audit_repo.log(admin["username"], "Downloaded file", f"{row['title']} {row['version']}", "success", client_ip(request))
    return FileResponse(row["file_path"], filename=f"{row['title']}_{row['version']}{Path(row['file_path']).suffix}")


def _remove_version_artifacts(version_id: int) -> None:
    version = documents_repo.get_version(version_id)
    if not version:
        return
    ids = [f"chunk-{c.id}" for c in documents_repo.get_chunks(version_id)]
    if ids:
        vector_store.delete_chunks(ids)
    if version.file_path:
        Path(version.file_path).unlink(missing_ok=True)


@router.delete("/versions/{version_id}")
def delete_version(version_id: int, request: Request, admin: dict = Depends(require_admin)):
    row = documents_repo.get_version_with_document(version_id)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    _remove_version_artifacts(version_id)
    documents_repo.delete_version(version_id)
    audit_repo.log(admin["username"], "Deleted document version", f"{row['title']} {row['version']}", "success", client_ip(request))
    return {"success": True, "message": f"{row['title']} {row['version']} deleted"}


@router.delete("/documents/{document_id}")
def delete_document(document_id: int, request: Request, admin: dict = Depends(require_admin)):
    doc = documents_repo.get_document(document_id)
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    for v in documents_repo.list_versions(document_id):
        _remove_version_artifacts(v.id)
        documents_repo.delete_chunks_for_version(v.id)
    documents_repo.delete_document(document_id)
    audit_repo.log(admin["username"], "Deleted document", doc.title, "success", client_ip(request))
    return {"success": True, "message": f"Document '{doc.title}' and all its versions deleted"}


@router.get("/documents/{document_id}/access")
def get_access(document_id: int):
    doc = documents_repo.get_document(document_id)
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return {"document_id": document_id, "title": doc.title, "access_level": doc.access_level,
            "user_ids": documents_repo.get_access_user_ids(document_id)}


@router.put("/documents/{document_id}/access")
def set_access(document_id: int, body: AccessUpdate, request: Request, admin: dict = Depends(require_admin)):
    doc = documents_repo.get_document(document_id)
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    documents_repo.set_access_level(document_id, body.access_level)
    documents_repo.set_document_users(document_id, body.user_ids if body.access_level == "restricted" else [])
    audit_repo.log(admin["username"], "Changed access", f"{doc.title} -> {body.access_level} ({len(body.user_ids)} users)", "success", client_ip(request))
    return {"success": True}


# ------------------------------------------------------------------ users
def _user_out(u: dict) -> dict:
    return {k: u[k] for k in ("id", "username", "full_name", "role", "is_active", "last_login_at", "created_at", "conversations") if k in u}


@router.get("/users")
def list_users():
    return {"users": [_user_out(u) for u in users_repo.list_users()]}


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, request: Request, admin: dict = Depends(require_admin)):
    if users_repo.get_by_username(body.username):
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already exists")
    uid = users_repo.create_user(body.username, body.password, body.role, body.full_name)
    audit_repo.log(admin["username"], "Created user", f"{body.username} ({body.role})", "success", client_ip(request))
    return _user_out(users_repo.get_by_id(uid))


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, request: Request, admin: dict = Depends(require_admin)):
    target = users_repo.get_by_id(user_id)
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    demoting = target["role"] == "admin" and (body.role == "employee" or body.is_active is False)
    if demoting and users_repo.count_active_admins() <= 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "At least one active administrator is required")
    users_repo.update_user(user_id, full_name=body.full_name, role=body.role, is_active=body.is_active,
                           password_hash=hash_password(body.password) if body.password else None)
    changes = ", ".join(f"{k}" for k, v in body.model_dump().items() if v is not None and k != "password")
    audit_repo.log(admin["username"], "Updated user", f"{target['username']}: {changes or 'password reset'}", "success", client_ip(request))
    return _user_out(users_repo.get_by_id(user_id))


@router.get("/users/{user_id}/documents")
def user_documents(user_id: int):
    if not users_repo.get_by_id(user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    docs = [{"id": d.id, "title": d.title, "category": d.category, "access_level": d.access_level}
            for d in documents_repo.list_all_documents()]
    return {"documents": docs, "granted_ids": documents_repo.get_user_document_ids(user_id)}


@router.put("/users/{user_id}/documents")
def set_user_documents(user_id: int, body: UserDocumentsUpdate, request: Request, admin: dict = Depends(require_admin)):
    target = users_repo.get_by_id(user_id)
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    documents_repo.set_user_documents(user_id, body.document_ids)
    audit_repo.log(admin["username"], "Changed access", f"{target['username']}: {len(body.document_ids)} restricted documents", "success", client_ip(request))
    return {"success": True}


# ------------------------------------------------------------------ audit
@router.get("/audit")
def audit(search: str | None = None, result: str | None = None, action: str | None = None,
          page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100)):
    events, total = audit_repo.list_events(search, result, action, page, limit)
    return {"events": events, "total": total, "page": page, "limit": limit}
