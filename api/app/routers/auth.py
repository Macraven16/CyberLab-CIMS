from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from .. import db
from ..config import settings
from ..rbac import ROLE_LABELS, modules_for
from ..security import audit, current_user, issue_token, require, verify_secret

router = APIRouter(prefix="/api", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


def _session(user: dict) -> dict:
    return {
        "token": issue_token(user),
        "user": _public(user),
    }


def _public(user: dict) -> dict:
    from ..rbac import perms_for
    return {
        "id": str(user["id"]), "email": user["email"], "full_name": user["full_name"],
        "role": user["role"], "role_label": ROLE_LABELS[user["role"]], "badge_number": user["badge_number"],
        "perms": sorted(perms_for(user["role"])), "modules": modules_for(user["role"]),
    }


@router.get("/config")
def config():
    return {"test_mode": settings.TEST_MODE, "storage_backend": settings.STORAGE_BACKEND,
            "max_upload_mb": settings.MAX_UPLOAD_MB}


@router.post("/auth/login")
def login(body: LoginIn):
    with db.tx() as cur:
        cur.execute("SELECT id, email, full_name, role::text AS role, badge_number, password_hash, active "
                    "FROM users WHERE lower(email) = lower(%s)", (body.email.strip(),))
        user = cur.fetchone()
        if not user or not user["active"] or not verify_secret(body.password, user["password_hash"]):
            audit(cur, None, "auth.login", outcome="denied", email=body.email)
        else:
            audit(cur, user, "auth.login")
    if not user or not user["active"] or not verify_secret(body.password, user["password_hash"]):
        raise HTTPException(401, {"code": "BAD_CREDENTIALS", "message": "Invalid email or password"})
    return _session(user)


@router.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return _public(user)


@router.get("/users")
def users(role: str | None = Query(default=None), user: dict = Depends(require("users.read"))):
    with db.tx() as cur:
        cur.execute(
            """SELECT u.id, u.full_name, u.email, u.role::text AS role, u.badge_number,
                      COALESCE(json_agg(json_build_object('discipline', c.discipline, 'name', c.name,
                               'expires_on', c.expires_on, 'valid', c.expires_on >= current_date))
                               FILTER (WHERE c.id IS NOT NULL), '[]') AS certifications
               FROM users u LEFT JOIN certifications c ON c.user_id = u.id
               WHERE u.active AND (%s::text IS NULL OR u.role::text = %s)
               GROUP BY u.id ORDER BY u.badge_number""", (role, role))
        return cur.fetchall()


# ---------------------------------------------------------------------------
# TEST MODE ONLY — role switcher. Router is mounted only when TEST_MODE=true.
# ---------------------------------------------------------------------------
test_router = APIRouter(prefix="/api/test", tags=["test-mode"])


class SwitchIn(BaseModel):
    email: str


@test_router.get("/accounts")
def test_accounts():
    with db.tx() as cur:
        cur.execute("SELECT email, full_name, role::text AS role, badge_number FROM users WHERE active ORDER BY badge_number")
        rows = cur.fetchall()
    for r in rows:
        r["role_label"] = ROLE_LABELS[r["role"]]
    return rows


@test_router.post("/switch")
def switch_role(body: SwitchIn):
    with db.tx() as cur:
        cur.execute("SELECT id, email, full_name, role::text AS role, badge_number FROM users WHERE email = %s AND active",
                    (body.email,))
        user = cur.fetchone()
        if not user:
            raise HTTPException(404, {"code": "NOT_FOUND", "message": "Unknown test account"})
        audit(cur, user, "auth.test_role_switch")
    return _session(user)
