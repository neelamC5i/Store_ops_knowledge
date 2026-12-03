"""Password hashing and signed, expiring access tokens (stdlib only, no extra dependencies)."""
import base64
import hashlib
import hmac
import json
import secrets
import time

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)
_PBKDF2_ITERS = 200_000
_runtime_secret: str | None = None


def _secret() -> bytes:
    """SECRET_KEY from env; if absent, an ephemeral key is used (tokens invalid after restart)."""
    global _runtime_secret
    if settings.secret_key:
        return settings.secret_key.encode()
    if _runtime_secret is None:
        _runtime_secret = secrets.token_urlsafe(48)
        logger.warning("SECRET_KEY is not set; using an ephemeral key. Sessions reset on restart.")
    return _runtime_secret.encode()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _PBKDF2_ITERS).hex()
    return f"pbkdf2${_PBKDF2_ITERS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        if stored.startswith("pbkdf2$"):
            _, iters, salt, digest = stored.split("$")
            calc = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iters)).hex()
            return hmac.compare_digest(calc, digest)
        # Legacy unsalted SHA-256 hashes imported from credentials.json
        return hmac.compare_digest(hashlib.sha256(password.encode()).hexdigest(), stored)
    except Exception:  # noqa: BLE001
        return False


def needs_rehash(stored: str) -> bool:
    return not stored.startswith("pbkdf2$")


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def create_token(user_id: int, username: str, role: str) -> str:
    payload = {"uid": user_id, "sub": username, "role": role,
               "exp": int(time.time()) + settings.token_ttl_hours * 3600}
    body = _b64(json.dumps(payload).encode())
    sig = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def decode_token(token: str) -> dict | None:
    try:
        body, sig = token.split(".")
        expected = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if payload["exp"] < time.time():
            return None
        return payload
    except Exception:  # noqa: BLE001
        return None
