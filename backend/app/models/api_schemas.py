"""API request/response schemas for FastAPI endpoints (validated at the boundary)."""
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=256)


class MetadataDraftResponse(BaseModel):
    category: str
    doc_type: str
    version: str
    effective_from: str
    description: str
    extracted_by: str
    low_confidence: bool
    prompt_injection_suspected: bool


class UploadResponse(BaseModel):
    pending_id: str
    draft: MetadataDraftResponse
    filename: str
    title: str
    file_size: int
    existing_document: Optional[dict] = None  # same title already in KB -> will become a new version


class ApproveUploadRequest(BaseModel):
    category: Literal["Procedures", "Promotions", "Safety"]
    doc_type: str = ""
    version: str = Field(min_length=1, max_length=40)
    effective_from: date
    description: str = Field(default="", max_length=1000)
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    access_level: Literal["all", "restricted"] = "all"


class ApproveUploadResponse(BaseModel):
    success: bool
    message: str
    version_id: Optional[int] = None
    status: Optional[str] = None


class KBStatsResponse(BaseModel):
    total_documents: int
    status_counts: dict
    category_counts: dict


class DocumentRow(BaseModel):
    id: int
    document_id: int
    title: str
    type: str
    category: str
    version: str
    status: str
    uploaded_on: str
    uploaded_by: Optional[str] = None
    effective_from: Optional[str] = None
    effective_to: Optional[str] = None
    description: Optional[str] = None
    access_level: str = "all"
    granted_users: int = 0
    file_size: Optional[int] = None
    chunk_count: int = 0
    error_message: Optional[str] = None
    prompt_injection_flag: bool = False
    query_count: int = 0


class DocumentsListResponse(BaseModel):
    documents: list[DocumentRow]
    total: int
    page: int
    limit: int


class AccessUpdate(BaseModel):
    access_level: Literal["all", "restricted"]
    user_ids: list[int] = []


class UserCreate(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9._-]{3,64}$")
    full_name: str = Field(default="", max_length=120)
    password: str = Field(min_length=8, max_length=256)
    role: Literal["admin", "employee"] = "employee"


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=120)
    role: Optional[Literal["admin", "employee"]] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=256)


class UserDocumentsUpdate(BaseModel):
    document_ids: list[int]


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: Optional[int] = None
    as_of_date: Optional[date] = None


class CitationResponse(BaseModel):
    document_title: str
    section: Optional[str] = None
    page: Optional[int] = None
    version: str
    effective_from: Optional[str] = None
    effective_to: Optional[str] = None
    confidence: float


class ChatResponse(BaseModel):
    is_refusal: bool
    text: Optional[str] = None
    citations: Optional[list[CitationResponse]] = None
    confidence: Optional[float] = None
    refusal_reason: Optional[str] = None
    message_id: int
    conversation_id: int


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class FeedbackRequest(BaseModel):
    helpful: bool
    comment: Optional[str] = Field(default=None, max_length=1000)


class HealthResponse(BaseModel):
    status: str
    message: Optional[str] = None
