from fastapi import HTTPException

from ..security import forbid, has

STATUS_GROUPS = {
    "Pending": ("Intake", "Queued", "Pending Reprocessing"),
    "Ongoing": ("In Examination", "Peer Review"),
    "Finished": ("Completed", "Released"),
}


def group_of(status: str) -> str:
    for g, sts in STATUS_GROUPS.items():
        if status in sts:
            return g
    return "Unknown"


def visibility_clause(user: dict, alias: str = "c") -> tuple[str, list]:
    """SQL predicate restricting which cases a user may see."""
    if has(user, "cases.read_all", "cases.read_basic"):
        return "TRUE", []
    parts, params = [], []
    if has(user, "cases.read_assigned"):
        parts.append(f"EXISTS (SELECT 1 FROM case_assignments a WHERE a.case_id = {alias}.id "
                     f"AND a.user_id = %s AND a.ended_at IS NULL)")
        params.append(user["id"])
        # Officers can always see cases they registered themselves
        parts.append(f"{alias}.created_by = %s")
        params.append(user["id"])
    if has(user, "cases.read_review"):
        parts.append(f"({alias}.status = 'Peer Review' OR EXISTS (SELECT 1 FROM peer_reviews p "
                     f"WHERE p.case_id = {alias}.id AND p.reviewer_id = %s))")
        params.append(user["id"])
    return ("(" + " OR ".join(parts) + ")") if parts else "FALSE", params


def ensure_case_visible(cur, user: dict, case_id) -> dict:
    clause, params = visibility_clause(user)
    cur.execute(f"SELECT c.* , c.status::text AS status, c.discipline::text AS discipline FROM cases c "
                f"WHERE c.id = %s AND {clause}", [case_id, *params])
    row = cur.fetchone()
    if not row:
        cur.execute("SELECT 1 FROM cases WHERE id = %s", (case_id,))
        if cur.fetchone():
            forbid(user, "view this case")
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "Case not found"})
    return row


def not_found(what: str):
    raise HTTPException(404, {"code": "NOT_FOUND", "message": f"{what} not found"})


def bad(msg: str, code: str = "VALIDATION"):
    raise HTTPException(422, {"code": code, "message": msg})
