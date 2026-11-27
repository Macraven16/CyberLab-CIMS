"""Password/PIN hashing, JWT sessions, and permission dependencies."""
import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException, Request

from . import db
from .config import settings
from .rbac import perms_for

_ITER = 120_000


def hash_secret(secret: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", secret.encode(), salt, _ITER)
    return f"pbkdf2_sha256${_ITER}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_secret(secret: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", secret.encode(), base64.b64decode(salt), int(it))
        return hmac.compare_digest(calc, base64.b64decode(dk))
    except Exception:
        return False


def issue_token(user: dict) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user["id"]), "role": user["role"], "iat": now, "exp": now + timedelta(hours=settings.JWT_HOURS)}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def audit(cur, user: dict | None, action: str, entity_type: str | None = None, entity_id=None,
          outcome: str = "success", **detail) -> None:
    cur.execute(
        "INSERT INTO audit_log (user_id, badge_number, role, action, entity_type, entity_id, outcome, detail) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (user and user["id"], user and user["badge_number"], user and user["role"], action, entity_type,
         entity_id and str(entity_id), outcome, json.dumps(detail, default=str)),
    )


def current_user(request: Request, authorization: str | None = Header(default=None)) -> dict:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    token = token or request.query_params.get("token")  # allows direct PDF/file download links
    if not token:
        raise HTTPException(401, {"code": "UNAUTHENTICATED", "message": "Login required"})
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, {"code": "UNAUTHENTICATED", "message": "Session expired or invalid"})
    with db.tx() as cur:
        cur.execute("SELECT id, email, full_name, role::text AS role, badge_number, active FROM users WHERE id = %s",
                    (payload["sub"],))
        user = cur.fetchone()
    if not user or not user["active"]:
        raise HTTPException(401, {"code": "UNAUTHENTICATED", "message": "Account disabled"})
    user["perms"] = perms_for(user["role"])
    return user


def forbid(user: dict, what: str, request: Request | None = None):
    with db.tx() as cur:
        audit(cur, user, "access.denied", outcome="denied", target=what,
              path=request and str(request.url.path))
    raise HTTPException(403, {"code": "FORBIDDEN", "message": f"Your role ({user['role']}) is not permitted to {what}"})


def log_block(user: dict, action: str, exc: HTTPException, **detail) -> None:
    """Record a compliance-gate rejection in its own transaction (the failed one rolled back)."""
    d = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
    with db.tx() as cur:
        audit(cur, user, action, outcome="blocked", code=d.get("code"), message=d.get("message"), **detail)


def require(*needed: str):
    """Dependency: user must hold at least one of the listed permissions; otherwise HTTP 403 (audited)."""
    def dep(request: Request, user: dict = Depends(current_user)) -> dict:
        if not (user["perms"] & set(needed)):
            forbid(user, f"access {request.url.path}", request)
        return user
    return dep


def has(user: dict, *perms: str) -> bool:
    return bool(user["perms"] & set(perms))
