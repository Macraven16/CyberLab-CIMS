"""Module 1 (Command Centre) and Module 2 (Case Management & Officer Workspace)."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import db
from ..security import audit, forbid, has, log_block, require
from .common import STATUS_GROUPS, bad, ensure_case_visible, group_of, not_found, visibility_clause

router = APIRouter(prefix="/api", tags=["cases"])

STALE_DAYS = 5

CASE_LIST_SQL = """
SELECT c.id, c.case_number, c.title, c.discipline::text AS discipline, c.priority, c.status::text AS status,
       c.requesting_agency, c.offence, c.created_at, c.created_by, c.updated_at, c.closed_at,
       lead.user_id AS lead_id, lu.full_name AS lead_name, lu.badge_number AS lead_badge,
       (SELECT json_agg(json_build_object('id', su.id, 'name', su.full_name, 'badge', su.badge_number))
          FROM case_assignments s JOIN users su ON su.id = s.user_id
         WHERE s.case_id = c.id AND s.assignment = 'support' AND s.ended_at IS NULL) AS support,
       (SELECT max(w.created_at) FROM officer_work_logs w WHERE w.case_id = c.id) AS last_log_at,
       (SELECT count(*) FROM exhibits e WHERE e.case_id = c.id) AS exhibit_count,
       (SELECT count(*) FROM nonconforming_work n WHERE n.case_id = c.id AND n.status = 'open') AS open_ncw
FROM cases c
LEFT JOIN case_assignments lead ON lead.case_id = c.id AND lead.assignment = 'lead' AND lead.ended_at IS NULL
LEFT JOIN users lu ON lu.id = lead.user_id
"""


# ----------------------------------------------------------------- Command Centre
@router.get("/command/summary")
def command_summary(user: dict = Depends(require("command.read"))):
    with db.tx() as cur:
        cur.execute("SELECT status::text AS status, count(*) AS n FROM cases GROUP BY status")
        by_status = {r["status"]: r["n"] for r in cur.fetchall()}
        kpis = {g: sum(by_status.get(s, 0) for s in sts) for g, sts in STATUS_GROUPS.items()}
        cur.execute("SELECT count(*) AS n FROM peer_reviews WHERE decision = 'pending'")
        kpis["PendingPeerReviews"] = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n FROM lab_equipment WHERE calibration_due < current_date + 30")
        kpis["ExpiringCalibrations"] = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n FROM lab_equipment WHERE calibration_due < current_date")
        kpis["ExpiredCalibrations"] = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n FROM exhibits WHERE reprocessing_status IN ('encrypted','locked','queued','in_progress')")
        kpis["ReprocessingQueue"] = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n FROM nonconforming_work WHERE status = 'open'")
        kpis["OpenNCW"] = cur.fetchone()["n"]

        # Officer Assignment Roster: every officer -> their active cases
        cur.execute("""
            SELECT u.id, u.full_name, u.badge_number, u.role::text AS role,
                   a.assignment, c.id AS case_id, c.case_number, c.title, c.status::text AS status, c.discipline::text AS discipline,
                   (SELECT max(w.created_at) FROM officer_work_logs w WHERE w.case_id = c.id) AS case_last_log,
                   (SELECT max(w.created_at) FROM officer_work_logs w WHERE w.case_id = c.id AND w.user_id = u.id) AS officer_last_log
            FROM users u
            LEFT JOIN case_assignments a ON a.user_id = u.id AND a.ended_at IS NULL
            LEFT JOIN cases c ON c.id = a.case_id
            WHERE u.role IN ('DEFR','DES') AND u.active
            ORDER BY u.badge_number, c.case_number""")
        roster: dict = {}
        for r in cur.fetchall():
            o = roster.setdefault(r["id"], {"id": r["id"], "full_name": r["full_name"], "badge_number": r["badge_number"],
                                            "role": r["role"], "cases": [], "counts": {"Pending": 0, "Ongoing": 0, "Finished": 0},
                                            "latest_log": None})
            if r["case_id"]:
                g = group_of(r["status"])
                o["counts"][g] += 1
                o["cases"].append({"case_id": r["case_id"], "case_number": r["case_number"], "title": r["title"],
                                   "status": r["status"], "group": g, "assignment": r["assignment"], "discipline": r["discipline"],
                                   "last_log_at": r["case_last_log"]})
            if r["officer_last_log"] and (o["latest_log"] is None or r["officer_last_log"] > o["latest_log"]):
                o["latest_log"] = r["officer_last_log"]
        cur.execute(f"""SELECT * FROM ({CASE_LIST_SQL}) x
                        WHERE x.status IN ('In Examination','Peer Review')
                          AND (x.last_log_at IS NULL OR x.last_log_at < now() - interval '{STALE_DAYS} days')
                        ORDER BY x.last_log_at NULLS FIRST""")
        stale = cur.fetchall()
        for s in stale:
            s["status_group"] = "Ongoing"
            s["stale"] = True
        stale_ids = {s["id"] for s in stale}
        for o in roster.values():
            for c in o["cases"]:
                c["stale"] = c["case_id"] in stale_ids
        cur.execute("""SELECT w.id, w.created_at, w.badge_number, u.full_name, c.case_number, w.entry_type, w.hours, w.notes
                       FROM officer_work_logs w JOIN users u ON u.id = w.user_id JOIN cases c ON c.id = w.case_id
                       ORDER BY w.created_at DESC LIMIT 8""")
        recent = cur.fetchall()
    return {"kpis": kpis, "by_status": by_status, "roster": list(roster.values()), "stale_cases": stale,
            "recent_logs": recent, "stale_days": STALE_DAYS}


# ----------------------------------------------------------------- Case register
@router.get("/cases")
def list_cases(q: str | None = None, group: str | None = None, mine: bool = False,
               user: dict = Depends(require("cases.read_all", "cases.read_basic", "cases.read_assigned", "cases.read_review"))):
    clause, params = visibility_clause(user, "x")
    sql = f"SELECT * FROM ({CASE_LIST_SQL}) x WHERE {clause}"
    clause_params = list(params)
    if mine:
        sql += " AND EXISTS (SELECT 1 FROM case_assignments a WHERE a.case_id = x.id AND a.user_id = %s AND a.ended_at IS NULL)"
        clause_params.append(user["id"])
    if group in STATUS_GROUPS:
        sql += " AND x.status = ANY(%s)"
        clause_params.append(list(STATUS_GROUPS[group]))
    if q:
        sql += " AND (x.case_number ILIKE %s OR x.title ILIKE %s OR x.requesting_agency ILIKE %s OR x.offence ILIKE %s " \
               " OR EXISTS (SELECT 1 FROM case_entities ce WHERE ce.case_id = x.id AND ce.value ILIKE %s))"
        like = f"%{q}%"
        clause_params += [like] * 5
    sql += " ORDER BY x.case_number DESC"
    with db.tx() as cur:
        cur.execute(sql, clause_params)
        rows = cur.fetchall()
    for r in rows:
        r["status_group"] = group_of(r["status"])
    return rows


class EntityIn(BaseModel):
    entity_type: str
    value: str = Field(min_length=1)
    notes: str = ""


class CaseIn(BaseModel):
    title: str = Field(min_length=3)
    description: str = ""
    discipline: str
    priority: str = "Normal"
    requesting_agency: str = ""
    offence: str = ""
    lead_officer_id: str | None = None
    support_officer_ids: list[str] = []
    entities: list[EntityIn] = []


@router.post("/cases", status_code=201)
def create_case(body: CaseIn, user: dict = Depends(require("cases.create"))):
    if body.lead_officer_id and not has(user, "cases.assign") and body.lead_officer_id != str(user["id"]):
        forbid(user, "assign other officers at intake")
    # Officers without assign rights may only name themselves as lead (or leave it for the Lab Manager)
    lead = body.lead_officer_id or None
    try:
        with db.tx() as cur:
            cur.execute("""INSERT INTO cases (case_number, title, description, discipline, priority, requesting_agency,
                                              offence, created_by, status)
                           VALUES (next_case_number(), %s,%s,%s,%s,%s,%s,%s,'Intake') RETURNING id, case_number""",
                        (body.title, body.description, body.discipline, body.priority, body.requesting_agency,
                         body.offence, user["id"]))
            case = cur.fetchone()
            if lead:
                cur.execute("INSERT INTO case_assignments (case_id, user_id, assignment, assigned_by, reason) "
                            "VALUES (%s,%s,'lead',%s,'Assigned at intake')", (case["id"], lead, user["id"]))
            if has(user, "cases.assign"):
                for sid in body.support_officer_ids:
                    if sid != lead:
                        cur.execute("INSERT INTO case_assignments (case_id, user_id, assignment, assigned_by, reason) "
                                    "VALUES (%s,%s,'support',%s,'Assigned at intake')", (case["id"], sid, user["id"]))
            for e in body.entities:
                cur.execute("INSERT INTO case_entities (case_id, entity_type, value, notes, created_by) VALUES (%s,%s,%s,%s,%s)",
                            (case["id"], e.entity_type, e.value, e.notes, user["id"]))
            audit(cur, user, "case.create", "case", case["id"], case_number=case["case_number"], lead=lead)
    except HTTPException as exc:
        log_block(user, "case.create", exc, title=body.title)
        raise
    return case


@router.get("/cases/{case_id}")
def get_case(case_id: str, user: dict = Depends(require("cases.read_all", "cases.read_basic", "cases.read_assigned", "cases.read_review"))):
    with db.tx() as cur:
        ensure_case_visible(cur, user, case_id)
        cur.execute(f"SELECT * FROM ({CASE_LIST_SQL}) x WHERE x.id = %s", (case_id,))
        case = cur.fetchone()
        case["status_group"] = group_of(case["status"])
        cur.execute("SELECT id, entity_type, value, notes, created_at FROM case_entities WHERE case_id = %s ORDER BY created_at",
                    (case_id,))
        case["entities"] = cur.fetchall()
        cur.execute("""SELECT a.id, a.assignment, a.assigned_at, a.reason, a.ended_at, a.end_reason,
                              u.id AS user_id, u.full_name, u.badge_number, u.role::text AS role,
                              ab.full_name AS assigned_by_name, eb.full_name AS ended_by_name
                       FROM case_assignments a JOIN users u ON u.id = a.user_id
                       JOIN users ab ON ab.id = a.assigned_by LEFT JOIN users eb ON eb.id = a.ended_by
                       WHERE a.case_id = %s ORDER BY a.assigned_at, a.id""", (case_id,))
        case["assignments"] = cur.fetchall()
        cur.execute("""SELECT e.id, e.exhibit_number, e.category, e.make, e.model, e.status, e.reprocessing_status,
                              e.seal_intact, e.requires_faraday, e.intake_photo_uri IS NOT NULL AS has_photo
                       FROM exhibits e WHERE e.case_id = %s ORDER BY e.exhibit_number""", (case_id,))
        case["exhibits"] = cur.fetchall()
        if has(user, "worklog.read"):
            cur.execute("""SELECT p.id, p.stage, p.decision, p.comments, p.assigned_at, p.decided_at,
                                  u.full_name AS reviewer_name, u.badge_number AS reviewer_badge, p.reviewer_id
                           FROM peer_reviews p JOIN users u ON u.id = p.reviewer_id WHERE p.case_id = %s
                           ORDER BY p.assigned_at""", (case_id,))
            case["reviews"] = cur.fetchall()
            cur.execute("""SELECT n.id, n.title, n.status, n.severity, n.clause, n.raised_at FROM nonconforming_work n
                           WHERE n.case_id = %s ORDER BY n.raised_at""", (case_id,))
            case["ncw"] = cur.fetchall()
        case["findings_restricted"] = not has(user, "worklog.read")
    return case


# ----------------------------------------------------------------- Assignments
class AssignIn(BaseModel):
    user_id: str
    assignment: str = "support"
    reason: str = Field(min_length=3)


class ReassignIn(BaseModel):
    new_user_id: str
    reason: str = Field(min_length=5, description="Mandatory reason for reassignment")


@router.post("/cases/{case_id}/reassign")
def reassign_lead(case_id: str, body: ReassignIn, user: dict = Depends(require("cases.assign"))):
    try:
        with db.tx() as cur:
            ensure_case_visible(cur, user, case_id)
            cur.execute("SELECT id, user_id FROM case_assignments WHERE case_id = %s AND assignment = 'lead' AND ended_at IS NULL",
                        (case_id,))
            old = cur.fetchone()
            if old and str(old["user_id"]) == body.new_user_id:
                bad("That officer is already the lead")
            if old:
                cur.execute("UPDATE case_assignments SET ended_at = now(), ended_by = %s, end_reason = %s WHERE id = %s",
                            (user["id"], f"Reassigned: {body.reason}", old["id"]))
            # if new lead was a supporting officer, close that support row
            cur.execute("""UPDATE case_assignments SET ended_at = now(), ended_by = %s, end_reason = 'Promoted to lead'
                           WHERE case_id = %s AND user_id = %s AND assignment = 'support' AND ended_at IS NULL""",
                        (user["id"], case_id, body.new_user_id))
            cur.execute("INSERT INTO case_assignments (case_id, user_id, assignment, assigned_by, reason) "
                        "VALUES (%s,%s,'lead',%s,%s) RETURNING id", (case_id, body.new_user_id, user["id"], body.reason))
            new_id = cur.fetchone()["id"]
            audit(cur, user, "case.reassign_lead", "case", case_id, from_user=old and old["user_id"],
                  to_user=body.new_user_id, reason=body.reason, assignment_id=new_id)
    except HTTPException as exc:
        log_block(user, "case.reassign_lead", exc, case_id=case_id, to_user=body.new_user_id)
        raise
    return {"ok": True}


@router.post("/cases/{case_id}/assign")
def assign(case_id: str, body: AssignIn, user: dict = Depends(require("cases.assign"))):
    if body.assignment not in ("lead", "support"):
        bad("assignment must be lead or support")
    if body.assignment == "lead":
        return reassign_lead(case_id, ReassignIn(new_user_id=body.user_id, reason=body.reason), user)
    try:
        with db.tx() as cur:
            ensure_case_visible(cur, user, case_id)
            cur.execute("SELECT 1 FROM case_assignments WHERE case_id=%s AND user_id=%s AND ended_at IS NULL",
                        (case_id, body.user_id))
            if cur.fetchone():
                bad("Officer is already assigned to this case")
            cur.execute("INSERT INTO case_assignments (case_id, user_id, assignment, assigned_by, reason) "
                        "VALUES (%s,%s,'support',%s,%s)", (case_id, body.user_id, user["id"], body.reason))
            audit(cur, user, "case.assign_support", "case", case_id, to_user=body.user_id, reason=body.reason)
    except HTTPException as exc:
        log_block(user, "case.assign_support", exc, case_id=case_id, to_user=body.user_id)
        raise
    return {"ok": True}


class UnassignIn(BaseModel):
    reason: str = Field(min_length=3)


@router.post("/cases/{case_id}/assignments/{assignment_id}/end")
def end_assignment(case_id: str, assignment_id: int, body: UnassignIn, user: dict = Depends(require("cases.assign"))):
    with db.tx() as cur:
        cur.execute("UPDATE case_assignments SET ended_at = now(), ended_by = %s, end_reason = %s "
                    "WHERE id = %s AND case_id = %s AND ended_at IS NULL AND assignment = 'support' RETURNING id",
                    (user["id"], body.reason, assignment_id, case_id))
        if not cur.fetchone():
            not_found("Active supporting assignment")
        audit(cur, user, "case.unassign_support", "case", case_id, assignment_id=assignment_id, reason=body.reason)
    return {"ok": True}


# ----------------------------------------------------------------- Status
class StatusIn(BaseModel):
    status: str
    note: str = ""


ALLOWED_STATUS = ["Intake", "Queued", "Pending Reprocessing", "In Examination", "Peer Review", "Completed", "Released"]


@router.post("/cases/{case_id}/status")
def set_status(case_id: str, body: StatusIn, user: dict = Depends(require("cases.status", "worklog.create"))):
    if body.status not in ALLOWED_STATUS:
        bad("Unknown status")
    if not has(user, "cases.status") and body.status not in ("In Examination", "Pending Reprocessing", "Queued"):
        forbid(user, f"set case status to {body.status}")
    if body.status == "Peer Review":
        bad("Use 'Submit for peer review' to move a case into Peer Review")
    try:
        with db.tx() as cur:
            case = ensure_case_visible(cur, user, case_id)
            cur.execute("UPDATE cases SET status = %s WHERE id = %s", (body.status, case_id))
            cur.execute("INSERT INTO officer_work_logs (case_id, user_id, badge_number, entry_type, hours, notes) "
                        "VALUES (%s,%s,'',%s,0,%s)",
                        (case_id, user["id"], "status_note",
                         f"Status changed {case['status']} → {body.status}. {body.note}".strip()))
            audit(cur, user, "case.status", "case", case_id, old=case["status"], new=body.status, note=body.note)
    except HTTPException as exc:
        log_block(user, "case.status", exc, case_id=case_id, target_status=body.status)
        raise
    return {"ok": True}


class SubmitReviewIn(BaseModel):
    technical_reviewer_id: str
    administrative_reviewer_id: str
    summary: str = ""


@router.post("/cases/{case_id}/submit-review")
def submit_review(case_id: str, body: SubmitReviewIn, user: dict = Depends(require("review.submit"))):
    try:
        with db.tx() as cur:
            case = ensure_case_visible(cur, user, case_id)
            if case["status"] != "In Examination":
                bad("Only cases In Examination can be submitted for peer review")
            cur.execute("INSERT INTO officer_work_logs (case_id, user_id, badge_number, entry_type, hours, notes) "
                        "VALUES (%s,%s,'','exam_note',0,%s)",
                        (case_id, user["id"], f"Final report submitted for peer review. {body.summary}".strip()))
            cur.execute("UPDATE cases SET status = 'Peer Review' WHERE id = %s", (case_id,))
            for stage, rid in (("technical", body.technical_reviewer_id), ("administrative", body.administrative_reviewer_id)):
                cur.execute("INSERT INTO peer_reviews (case_id, stage, reviewer_id, assigned_by) VALUES (%s,%s,%s,%s)",
                            (case_id, stage, rid, user["id"]))
            audit(cur, user, "case.submit_review", "case", case_id, technical=body.technical_reviewer_id,
                  administrative=body.administrative_reviewer_id)
    except HTTPException as exc:
        log_block(user, "case.submit_review", exc, case_id=case_id)
        raise
    return {"ok": True}


# ----------------------------------------------------------------- Entities
@router.post("/cases/{case_id}/entities", status_code=201)
def add_entity(case_id: str, body: EntityIn, user: dict = Depends(require("entities.write"))):
    with db.tx() as cur:
        ensure_case_visible(cur, user, case_id)
        cur.execute("INSERT INTO case_entities (case_id, entity_type, value, notes, created_by) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                    (case_id, body.entity_type, body.value, body.notes, user["id"]))
        eid = cur.fetchone()["id"]
        audit(cur, user, "case.entity_add", "case", case_id, entity_type=body.entity_type, value=body.value)
    return {"id": eid}


@router.delete("/cases/{case_id}/entities/{entity_id}")
def delete_entity(case_id: str, entity_id: str, user: dict = Depends(require("entities.write"))):
    with db.tx() as cur:
        ensure_case_visible(cur, user, case_id)
        cur.execute("DELETE FROM case_entities WHERE id = %s AND case_id = %s RETURNING entity_type, value", (entity_id, case_id))
        row = cur.fetchone()
        if not row:
            not_found("Entity")
        audit(cur, user, "case.entity_remove", "case", case_id, **row)
    return {"ok": True}


# ----------------------------------------------------------------- Work logs
class WorkLogIn(BaseModel):
    entry_type: str = "work_update"
    hours: float = Field(ge=0, le=24)
    notes: str = Field(min_length=3)
    exhibit_id: str | None = None
    equipment_id: str | None = None


@router.get("/cases/{case_id}/worklogs")
def list_worklogs(case_id: str, user: dict = Depends(require("worklog.read"))):
    with db.tx() as cur:
        ensure_case_visible(cur, user, case_id)
        cur.execute("""SELECT w.id, w.created_at, w.badge_number, u.full_name, w.entry_type, w.hours, w.notes,
                              e.exhibit_number, q.asset_tag AS equipment_tag
                       FROM officer_work_logs w JOIN users u ON u.id = w.user_id
                       LEFT JOIN exhibits e ON e.id = w.exhibit_id LEFT JOIN lab_equipment q ON q.id = w.equipment_id
                       WHERE w.case_id = %s ORDER BY w.created_at DESC""", (case_id,))
        return cur.fetchall()


@router.post("/cases/{case_id}/worklogs", status_code=201)
def add_worklog(case_id: str, body: WorkLogIn, user: dict = Depends(require("worklog.create"))):
    if body.entry_type not in ("work_update", "field_update", "acquisition", "exam_note"):
        bad("Unknown entry type")
    if body.entry_type in ("acquisition", "exam_note") and not has(user, "forensics.write"):
        forbid(user, "log forensic acquisitions or examination notes")
    try:
        with db.tx() as cur:
            ensure_case_visible(cur, user, case_id)
            if not has(user, "cases.read_all"):
                cur.execute("SELECT 1 FROM case_assignments WHERE case_id=%s AND user_id=%s AND ended_at IS NULL",
                            (case_id, user["id"]))
                if not cur.fetchone():
                    forbid(user, "log work on a case you are not assigned to")
            cur.execute("""INSERT INTO officer_work_logs (case_id, user_id, badge_number, entry_type, hours, notes, exhibit_id, equipment_id)
                           VALUES (%s,%s,'',%s,%s,%s,%s,%s) RETURNING id, badge_number, created_at""",
                        (case_id, user["id"], body.entry_type, body.hours, body.notes, body.exhibit_id, body.equipment_id))
            row = cur.fetchone()
            audit(cur, user, f"worklog.{body.entry_type}", "case", case_id, worklog_id=row["id"], hours=body.hours)
    except HTTPException as exc:
        log_block(user, f"worklog.{body.entry_type}", exc, case_id=case_id, equipment_id=body.equipment_id)
        raise
    return row
