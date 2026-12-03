"""Central config loading — reads .env once; every module reads settings from here."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Resolve BASE_DIR before load_dotenv to ensure proper path resolution
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent  # backend/app/core/config.py -> project root

# Load from project root, not current working directory
load_dotenv(BASE_DIR / ".env")


def _resolve_path(path_str: str) -> str:
    """Convert relative paths to absolute paths from BASE_DIR."""
    p = Path(path_str)
    if p.is_absolute():
        return str(p)
    return str(BASE_DIR / path_str.lstrip("./"))


@dataclass
class Settings:
    llm_provider: str = os.getenv("LLM_PROVIDER", "groq")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3")

    embedding_model_name: str = os.getenv("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2")
    vector_db_backend: str = os.getenv("VECTOR_DB_BACKEND", "chroma")

    sqlite_db_path: str = _resolve_path(os.getenv("SQLITE_DB_PATH", "data/sqlite/store_ops.db"))
    file_storage_path: str = _resolve_path(os.getenv("FILE_STORAGE_PATH", "data/originals"))
    vector_index_path: str = _resolve_path(os.getenv("VECTOR_INDEX_PATH", "data/vector_index"))

    confidence_threshold: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))
    max_upload_size_mb: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "20"))
    top_k: int = int(os.getenv("TOP_K", "5"))

    credentials_file: str = _resolve_path(os.getenv("CREDENTIALS_FILE", "credentials.json"))

    # --- security / platform ---
    secret_key: str = os.getenv("SECRET_KEY", "")
    token_ttl_hours: int = int(os.getenv("TOKEN_TTL_HOURS", "8"))
    cors_origins: str = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    allowed_extensions: str = os.getenv("ALLOWED_EXTENSIONS", ".pdf,.docx,.txt")
    login_max_attempts: int = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
    login_lockout_minutes: int = int(os.getenv("LOGIN_LOCKOUT_MINUTES", "10"))
    seed_admin_username: str = os.getenv("SEED_ADMIN_USERNAME", "")
    seed_admin_password: str = os.getenv("SEED_ADMIN_PASSWORD", "")
    seed_employee_username: str = os.getenv("SEED_EMPLOYEE_USERNAME", "")
    seed_employee_password: str = os.getenv("SEED_EMPLOYEE_PASSWORD", "")


settings = Settings()
