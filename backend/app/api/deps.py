"""Authentication and role-based authorization dependencies (enforced server-side on every route)."""
from fastapi import Depends, HTTPException, Request, status

from app.core.security import decode_token
from app.storage import audit_repo, users_repo


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_current_user(request: Request) -> dict:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated",
                            headers={"WWW-Authenticate": "Bearer"})
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token",
                            headers={"WWW-Authenticate": "Bearer"})
    # Re-read the account every request so role changes / deactivation take effect immediately.
    user = users_repo.get_by_id(payload["uid"])
    if not user or not user["is_active"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is disabled or no longer exists")
    return user


def require_admin(request: Request, user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "admin":
        audit_repo.log(user["username"], "Denied request", f"{request.method} {request.url.path} (403)",
                       "failed", client_ip(request))
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")
    return user


def public_user(user: dict) -> dict:
    return {"id": user["id"], "username": user["username"], "full_name": user["full_name"] or user["username"],
            "role": user["role"]}
