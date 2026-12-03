"""Chat endpoints. Available to both Admin and Employee; retrieval is restricted to documents the caller may access."""
import json
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from app.api.deps import client_ip, get_current_user
from app.core.logging import get_logger
from app.generation.response_generator import generate
from app.llm.provider_interface import get_provider
from app.models.api_schemas import ChatRequest, ChatResponse, FeedbackRequest, RenameRequest
from app.storage import audit_repo, conversation_repo, documents_repo

logger = get_logger(__name__)
router = APIRouter(dependencies=[Depends(get_current_user)])


def _cite(c) -> dict:
    d = asdict(c)
    d["effective_from"] = c.effective_from.isoformat() if c.effective_from else None
    d["effective_to"] = c.effective_to.isoformat() if c.effective_to else None
    return d


def _own_conversation(conversation_id: int, user: dict) -> None:
    """Users may only touch their own conversations (admins included: chats are private)."""
    owner = conversation_repo.get_conversation_owner(conversation_id)
    if owner is None or owner != user["username"]:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")


def _prepare(body: ChatRequest, user: dict) -> tuple[int, "object"]:
    if body.conversation_id:
        _own_conversation(body.conversation_id, user)
        cid = body.conversation_id
    else:
        cid = conversation_repo.create_conversation(user["username"])
    conversation_repo.add_message(cid, "user", body.question, None, None, False)
    conversation_repo.set_title_if_empty(cid, body.question)
    allowed = documents_repo.allowed_document_ids(user["id"], user["role"])
    try:
        result = generate(body.question, get_provider(), override_date=body.as_of_date, allowed_document_ids=allowed)
    except Exception as exc:
        logger.exception("Answer generation failed")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The answer service is unavailable. Please try again.") from exc
    return cid, result


def _persist(cid: int, result, text: str) -> int:
    mid = conversation_repo.add_message(
        cid, "assistant", text, None if result.is_refusal else json.dumps([_cite(c) for c in result.citations]),
        None if result.is_refusal else result.confidence, result.is_refusal)
    conversation_repo.touch(cid)
    return mid


@router.post("/ask", response_model=ChatResponse)
def ask_question(body: ChatRequest, request: Request, user: dict = Depends(get_current_user)):
    cid, result = _prepare(body, user)
    text = result.refusal_reason if result.is_refusal else "".join(result.text_stream)
    mid = _persist(cid, result, text)
    audit_repo.log(user["username"], "Asked question", body.question[:200], "success", client_ip(request))
    return ChatResponse(is_refusal=result.is_refusal, text=None if result.is_refusal else text,
                        citations=None if result.is_refusal else [_cite(c) for c in result.citations],
                        confidence=None if result.is_refusal else result.confidence,
                        refusal_reason=result.refusal_reason if result.is_refusal else None,
                        message_id=mid, conversation_id=cid)


@router.post("/ask-stream")
def ask_question_stream(body: ChatRequest, request: Request, user: dict = Depends(get_current_user)):
    """NDJSON stream: meta -> token* -> citations -> confidence -> done (or refusal -> done / error)."""
    cid, result = _prepare(body, user)
    audit_repo.log(user["username"], "Asked question", body.question[:200], "success", client_ip(request))

    def events():
        line = lambda t, d=None, **kw: json.dumps({"type": t, "data": d, **kw}) + "\n"  # noqa: E731
        yield line("meta", conversation_id=cid)
        if result.is_refusal:
            mid = _persist(cid, result, result.refusal_reason)
            yield line("refusal", result.refusal_reason)
            yield line("done", message_id=mid, conversation_id=cid)
            return
        parts: list[str] = []
        try:
            for token in result.text_stream:
                parts.append(token)
                yield line("token", token)
        except Exception:  # noqa: BLE001
            logger.exception("Streaming failed mid-answer")
            yield line("error", "The answer was interrupted. Please try again.")
            return
        mid = _persist(cid, result, "".join(parts))
        yield line("citations", [_cite(c) for c in result.citations])
        yield line("confidence", result.confidence)
        yield line("done", message_id=mid, conversation_id=cid)

    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache"})


@router.get("/conversations")
def list_conversations(search: str | None = Query(None, max_length=100), user: dict = Depends(get_current_user)):
    return {"conversations": conversation_repo.list_conversations(user["username"], search)}


@router.get("/conversations/{conversation_id}/messages")
def get_conversation(conversation_id: int, user: dict = Depends(get_current_user)):
    _own_conversation(conversation_id, user)
    return {"conversation_id": conversation_id, "messages": [
        {"id": m["id"], "role": m["role"], "text": m["text"],
         "citations": json.loads(m["citations"]) if m.get("citations") else None,
         "confidence": m.get("confidence"), "is_refusal": bool(m.get("is_refusal")),
         "timestamp": m.get("timestamp"),
         "helpful": None if m.get("helpful") is None else bool(m["helpful"])}
        for m in conversation_repo.get_messages(conversation_id)]}


@router.patch("/conversations/{conversation_id}")
def rename_conversation(conversation_id: int, body: RenameRequest, user: dict = Depends(get_current_user)):
    _own_conversation(conversation_id, user)
    conversation_repo.rename_conversation(conversation_id, body.title)
    return {"success": True}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, user: dict = Depends(get_current_user)):
    _own_conversation(conversation_id, user)
    conversation_repo.delete_conversation(conversation_id)
    return {"success": True}


@router.post("/conversations/{message_id}/feedback")
def submit_feedback(message_id: int, body: FeedbackRequest, user: dict = Depends(get_current_user)):
    if conversation_repo.get_message_owner(message_id) != user["username"]:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message not found")
    conversation_repo.set_feedback(message_id, body.helpful, body.comment)
    return {"success": True, "message": "Feedback recorded"}


@router.get("/suggestions")
def suggestions(user: dict = Depends(get_current_user)):
    """Suggested questions built from the documents this user can actually query."""
    docs = documents_repo.list_accessible_documents(documents_repo.allowed_document_ids(user["id"], user["role"]))
    return {"suggestions": [f"What are the key points in {d['title']}?" for d in docs[:4]]}


@router.get("/me/stats")
def my_stats(user: dict = Depends(get_current_user)):
    s = conversation_repo.user_stats(user["username"])
    docs = documents_repo.list_accessible_documents(documents_repo.allowed_document_ids(user["id"], user["role"]))
    s["helpful_pct"] = round(100 * s["helpful"] / s["rated"]) if s["rated"] else None
    s["documents_available"] = len(docs)
    return s
