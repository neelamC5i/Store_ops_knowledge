"""Authentication endpoints: login (with lockout), current user, password change, logout."""
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import client_ip, get_current_user, public_user
from app.core.config import settings
from app.core.security import create_token, hash_password, needs_rehash, verify_password
from app.models.api_schemas import ChangePasswordRequest, LoginRequest, LoginResponse
from app.storage import audit_repo, users_repo

router = APIRouter()


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request):
    ip = client_ip(request)
    user = users_repo.get_by_username(body.username)
    if user and users_repo.is_locked(user):
        audit_repo.log(body.username, "Sign-in blocked", "Account temporarily locked", "failed", ip)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many failed attempts. Try again later.")
    if not user or not user["is_active"] or not verify_password(body.password, user["password_hash"]):
        if user:
            users_repo.record_failed_login(user["id"])
        audit_repo.log(body.username, "Sign-in failed", "Invalid credentials", "failed", ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
    new_hash = hash_password(body.password) if needs_rehash(user["password_hash"]) else None
    users_repo.record_login(user["id"], new_hash)
    audit_repo.log(user["username"], "Signed in", f"role={user['role']}", "success", ip)
    return LoginResponse(
        access_token=create_token(user["id"], user["username"], user["role"]),
        expires_in=settings.token_ttl_hours * 3600, user=public_user(user))


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return public_user(user)


@router.post("/change-password")
def change_password(body: ChangePasswordRequest, request: Request, user: dict = Depends(get_current_user)):
    if not verify_password(body.current_password, user["password_hash"]):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    users_repo.update_user(user["id"], password_hash=hash_password(body.new_password))
    audit_repo.log(user["username"], "Changed password", "", "success", client_ip(request))
    return {"success": True}


@router.post("/logout")
def logout(request: Request, user: dict = Depends(get_current_user)):
    # Tokens are stateless and short-lived; the client discards it. The event is audited.
    audit_repo.log(user["username"], "Signed out", "", "success", client_ip(request))
    return {"success": True, "message": "Logged out successfully"}
