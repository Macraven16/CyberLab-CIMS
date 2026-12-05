"""Two (or more) officers on one case: team panel, exhibit task board, team thread and presence.

* Tasks split the work ("E01 extraction → Ama, E02 wallet analysis → Kwame"). The lead or Lab Manager
  creates and reassigns them; the assignee moves them along. The database only lets a task go to an
  officer who is currently on the case team.
* The team thread is append-only (notes, handovers, questions, @BADGE mentions), so a handover between
  examiners is itself part of the record.
* Presence is a short-lived, in-memory heartbeat so officers can see who else has the case open.
"""
import re
import threading
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..security import audit, forbid, has, log_block, require
from .common import bad, ensure_case_visible, not_found

router = APIRouter(prefix="/api", tags=["team"])

READ_TEAM = ("worklog.read",)
PRESENCE_TTL = 25  # seconds
_presence: dict[str, dict[str, dict]] = {}
_lock = threading.Lock()


def _membership(cur, case_id, user) -> dict | None:
    cur.execute("SELECT assignment FROM case_assignments WHERE case_id = %s AND user_id = %s AND ended_at IS NULL",
                (case_id, user["id"]))
    return cur.fetchone()


def _is_lead(cur, case_id, user) -> bool:
    m = _membership(cur, case_id, user)
    return bool(m and m["assignment"] == "lead")


def _can_manage(cur, case_id, user) -> bool:
    return has(user, "cases.assign") or _is_lead(cur, case_id, user)


def _present(case_id: str, exclude: str | None = None) -> list[dict]:
    now = time.time()
    with _lock:
        people = _presence.get(case_id, {})
        for uid in [u for u, p in people.items() if now - p["at"] > PRESENCE_TTL]:
            people.pop(uid, None)
        return [{k: v for k, v in p.items() if k != "at"} | {"seconds_ago": int(now - p["at"])}
                for uid, p in people.items() if uid != exclude]


# ----------------------------------------------------------------------------------------- team panel
@router.get("/cases/{case_id}/team")
def team(case_id: str, user: dict = Depends(require(*READ_TEAM))):
    with db.tx() as cur:
        case = ensure_case_visible(cur, user, case_id)
        cur.execute("""SELECT a.user_id, a.assignment, a.assigned_at, u.full_name, u.badge_number, u.role::text AS role,
                              coalesce((SELECT sum(w.hours) FROM officer_work_logs w WHERE w.case_id = a.case_id AND w.user_id = a.user_id), 0)::float AS hours,
                              (SELECT max(w.created_at) FROM officer_work_logs w WHERE w.case_id = a.case_id AND w.user_id = a.user_id) AS last_log_at,
                              (SELECT count(*) FROM exhibit_tasks t WHERE t.case_id = a.case_id AND t.assigned_to = a.user_id AND t.status <> 'done')::int AS open_tasks,
                              (SELECT count(*) FROM exhibit_tasks t WHERE t.case_id = a.case_id AND t.assigned_to = a.user_id AND t.status = 'done')::int AS done_tasks,
                              EXISTS (SELECT 1 FROM certifications c WHERE c.user_id = a.user_id AND c.discipline = %s
                                      AND c.expires_on >= current_date) AS certified
                       FROM case_assignments a JOIN users u ON u.id = a.user_id
                       WHERE a.case_id = %s AND a.ended_at IS NULL
                       ORDER BY a.assignment, a.assigned_at""", (case["discipline"], case_id))
        members = cur.fetchall()
        cur.execute("""SELECT t.id, t.title, t.status, t.note, t.created_at, t.updated_at, t.completed_at,
                              t.exhibit_id, e.exhibit_number, e.make, e.model,
                              t.assigned_to, au.full_name AS assigned_name, au.badge_number AS assigned_badge,
                              cu.full_name AS created_by_name
                       FROM exhibit_tasks t JOIN users au ON au.id = t.assigned_to JOIN users cu ON cu.id = t.created_by
                       LEFT JOIN exhibits e ON e.id = t.exhibit_id
                       WHERE t.case_id = %s ORDER BY t.created_at""", (case_id,))
        tasks = cur.fetchall()
        cur.execute("""SELECT m.id, m.user_id, m.kind, m.body, m.created_at, m.badge_number, m.mentions, u.full_name, u.role::text AS role,
                              e.exhibit_number
                       FROM case_messages m JOIN users u ON u.id = m.user_id LEFT JOIN exhibits e ON e.id = m.exhibit_id
                       WHERE m.case_id = %s ORDER BY m.id""", (case_id,))
        messages = cur.fetchall()
        on_team = _membership(cur, case_id, user) is not None
        can_manage = _can_manage(cur, case_id, user)
    locked = case["status"] in ("Completed", "Released")
    for m in messages:
        m["mentions_me"] = str(user["id"]) in [str(x) for x in (m["mentions"] or [])]
    return {"case_number": case["case_number"], "status": case["status"], "discipline": case["discipline"], "locked": locked,
            "members": members, "tasks": tasks, "messages": messages, "present": _present(case_id, str(user["id"])),
            "can": {"manage": can_manage and not locked, "post": (on_team or has(user, "cases.assign")) and not locked,
                    "add_member": can_manage and not locked, "on_team": on_team}}


# ----------------------------------------------------------------------------------------- tasks
class TaskIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    assigned_to: str
    exhibit_id: str | None = None


class TaskPatch(BaseModel):
    status: str | None = None
    note: str | None = Field(default=None, max_length=500)
    assigned_to: str | None = None


@router.post("/cases/{case_id}/tasks", status_code=201)
def create_task(case_id: str, body: TaskIn, user: dict = Depends(require("worklog.create"))):
    try:
        with db.tx() as cur:
            ensure_case_visible(cur, user, case_id)
            if not _can_manage(cur, case_id, user):
                forbid(user, "create tasks — only the lead officer or Lab Manager divides the work")
            cur.execute("""INSERT INTO exhibit_tasks (case_id, exhibit_id, assigned_to, title, created_by)
                           VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                        (case_id, body.exhibit_id or None, body.assigned_to, body.title.strip(), user["id"]))
            tid = cur.fetchone()["id"]
            audit(cur, user, "team.task_create", "case", case_id, task_id=tid, to_user=body.assigned_to, title=body.title)
    except HTTPException as exc:
        log_block(user, "team.task_create", exc, case_id=case_id)
        raise
    return {"id": tid}


@router.patch("/tasks/{task_id}")
def update_task(task_id: str, body: TaskPatch, user: dict = Depends(require("worklog.create"))):
    if body.status and body.status not in ("todo", "in_progress", "blocked", "done"):
        bad("status must be todo, in_progress, blocked or done")
    try:
        with db.tx() as cur:
            cur.execute("SELECT * FROM exhibit_tasks WHERE id = %s", (task_id,))
            t = cur.fetchone() or not_found("Task")
            ensure_case_visible(cur, user, t["case_id"])
            manager = _can_manage(cur, t["case_id"], user)
            if not manager and str(t["assigned_to"]) != str(user["id"]):
                forbid(user, "update a task assigned to another officer")
            if body.assigned_to and not manager:
                forbid(user, "reassign tasks — ask the lead officer")
            cur.execute("""UPDATE exhibit_tasks SET status = coalesce(%s, status), note = coalesce(%s, note),
                                  assigned_to = coalesce(%s, assigned_to) WHERE id = %s""",
                        (body.status, body.note, body.assigned_to, task_id))
            audit(cur, user, "team.task_update", "case", t["case_id"], task_id=task_id, status=body.status,
                  to_user=body.assigned_to)
    except HTTPException as exc:
        log_block(user, "team.task_update", exc, task_id=task_id)
        raise
    return {"ok": True}


# ----------------------------------------------------------------------------------------- thread
class MessageIn(BaseModel):
    body: str = Field(min_length=2, max_length=4000)
    kind: str = "note"
    exhibit_id: str | None = None


@router.post("/cases/{case_id}/messages", status_code=201)
def post_message(case_id: str, body: MessageIn, user: dict = Depends(require(*READ_TEAM))):
    if body.kind not in ("note", "handover", "question"):
        bad("kind must be note, handover or question")
    try:
        with db.tx() as cur:
            case = ensure_case_visible(cur, user, case_id)
            if case["status"] in ("Completed", "Released"):
                bad(f"{case['case_number']} is {case['status']} — the team thread is closed", "CASE_LOCKED")
            if _membership(cur, case_id, user) is None and not has(user, "cases.assign"):
                forbid(user, "post in the team thread of a case you are not on")
            badges = {b.upper() for b in re.findall(r"@([A-Za-z]{3}-\d{3})", body.body)}
            mentions = []
            if badges:
                cur.execute("SELECT id FROM users WHERE upper(badge_number) = ANY(%s)", (list(badges),))
                mentions = [r["id"] for r in cur.fetchall()]
            cur.execute("""INSERT INTO case_messages (case_id, user_id, badge_number, kind, body, mentions, exhibit_id)
                           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id, created_at""",
                        (case_id, user["id"], user["badge_number"], body.kind, body.body.strip(), mentions, body.exhibit_id or None))
            row = cur.fetchone()
            audit(cur, user, f"team.{body.kind}", "case", case_id, message_id=row["id"], mentions=len(mentions))
    except HTTPException as exc:
        log_block(user, "team.message", exc, case_id=case_id)
        raise
    return row


# ----------------------------------------------------------------------------------------- co-examiner
class MemberIn(BaseModel):
    user_id: str
    reason: str = Field(min_length=3)


@router.post("/cases/{case_id}/team")
def add_member(case_id: str, body: MemberIn, user: dict = Depends(require("worklog.create"))):
    """The lead officer can bring a co-examiner onto their own case (the Lab Manager can always do this).
    The Clause 6.2 competence trigger on case_assignments still decides whether that officer qualifies."""
    try:
        with db.tx() as cur:
            ensure_case_visible(cur, user, case_id)
            if not _can_manage(cur, case_id, user):
                forbid(user, "add officers to a case you do not lead")
            cur.execute("SELECT role::text AS role FROM users WHERE id = %s AND active", (body.user_id,))
            target = cur.fetchone() or not_found("Officer")
            if target["role"] not in ("DES", "DEFR"):
                bad("Only examiners (DES) and first responders (DEFR) can join a case team")
            cur.execute("SELECT 1 FROM case_assignments WHERE case_id = %s AND user_id = %s AND ended_at IS NULL", (case_id, body.user_id))
            if cur.fetchone():
                bad("Officer is already on this case")
            cur.execute("INSERT INTO case_assignments (case_id, user_id, assignment, assigned_by, reason) VALUES (%s,%s,'support',%s,%s)",
                        (case_id, body.user_id, user["id"], body.reason))
            audit(cur, user, "case.assign_support", "case", case_id, to_user=body.user_id, reason=body.reason, by_lead=True)
    except HTTPException as exc:
        log_block(user, "case.assign_support", exc, case_id=case_id, to_user=body.user_id)
        raise
    return {"ok": True}


# ----------------------------------------------------------------------------------------- presence
@router.post("/cases/{case_id}/presence")
def presence(case_id: str, user: dict = Depends(require(*READ_TEAM))):
    with db.tx() as cur:
        ensure_case_visible(cur, user, case_id)
    with _lock:
        _presence.setdefault(case_id, {})[str(user["id"])] = {
            "user_id": str(user["id"]), "full_name": user["full_name"], "badge_number": user["badge_number"],
            "role": user["role"], "at": time.time()}
    return {"present": _present(case_id, str(user["id"]))}


@router.get("/me/mentions")
def my_mentions(user: dict = Depends(require(*READ_TEAM))):
    """Recent team-thread messages that @mention the signed-in officer."""
    with db.tx() as cur:
        cur.execute("""SELECT m.id, m.kind, m.body, m.created_at, m.badge_number, u.full_name, c.id AS case_id, c.case_number
                       FROM case_messages m JOIN users u ON u.id = m.user_id JOIN cases c ON c.id = m.case_id
                       WHERE %s = ANY(m.mentions) AND m.created_at > now() - interval '14 days'
                       ORDER BY m.id DESC LIMIT 20""", (user["id"],))
        return cur.fetchall()


@router.get("/me/tasks")
def my_tasks(user: dict = Depends(require("worklog.create"))):
    """Open tasks assigned to the signed-in officer across all their cases."""
    with db.tx() as cur:
        cur.execute("""SELECT t.id, t.title, t.status, t.updated_at, c.id AS case_id, c.case_number, c.title AS case_title,
                              e.exhibit_number, cu.full_name AS created_by_name
                       FROM exhibit_tasks t JOIN cases c ON c.id = t.case_id JOIN users cu ON cu.id = t.created_by
                       LEFT JOIN exhibits e ON e.id = t.exhibit_id
                       WHERE t.assigned_to = %s AND t.status <> 'done' AND c.status NOT IN ('Completed','Released')
                       ORDER BY CASE t.status WHEN 'blocked' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END, t.created_at""",
                    (user["id"],))
        return cur.fetchall()
