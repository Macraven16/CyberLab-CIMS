"""Agency request portal: external investigating officers submit examination requests,
the lab triages them as an inbox and converts an accepted request into a case.

Requesters (REQUESTER role) only ever see their own requests, and once converted only
the per-exhibit progress and the case status group — never findings, work logs or custody.
"""
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..security import audit, forbid, has, log_block, require
from .common import bad, group_of, not_found

router = APIRouter(prefix="/api/requests", tags=["requests"])

URGENCIES = ("Low", "Normal", "High", "Urgent")
DISCIPLINES = ("mobile", "computer", "network", "cloud")
CATEGORIES = ("smartphone", "laptop", "desktop", "ssd", "hdd", "usb", "tablet", "sim_card", "memory_card", "other")
ENTITY_TYPES = ("suspect", "victim", "witness", "ip_address", "crypto_wallet", "email", "phone", "domain", "other")

READ = ("requests.read_own", "requests.read_all")

LIST_SQL = """
SELECT r.id, r.request_number, r.requesting_agency, r.officer_name, r.offence, r.urgency, r.discipline::text AS discipline,
       r.status::text AS status, r.created_at, r.updated_at, r.case_id, r.submitted_by,
       c.case_number, c.status::text AS case_status,
       (SELECT count(*) FROM request_items i WHERE i.request_id = r.id) AS item_count,
       (SELECT count(*) FROM request_items i WHERE i.request_id = r.id AND i.exhibit_id IS NOT NULL) AS received_count
FROM service_requests r LEFT JOIN cases c ON c.id = r.case_id
"""

# What a requester is told about each declared item. Derived only from exhibit custody state.
ITEM_PROGRESS = {
    "in_vault": "Received — in secure vault",
    "checked_out": "Under examination",
    "released": "Released / returned",
}


def _scope(user: dict) -> tuple[str, list]:
    if has(user, "requests.read_all"):
        return "TRUE", []
    return "r.submitted_by = %s", [user["id"]]


def _load(cur, user: dict, request_id: str, lock: bool = False) -> dict:
    cur.execute("SELECT * , status::text AS status, discipline::text AS discipline FROM service_requests WHERE id = %s"
                + (" FOR UPDATE" if lock else ""), (request_id,))
    row = cur.fetchone()
    if not row:
        not_found("Request")
    if not has(user, "requests.read_all") and row["submitted_by"] != user["id"]:
        forbid(user, "view another officer's request")
    return row


def _comment(user: dict, text: str, internal: bool) -> dict:
    return {"at": datetime.now(timezone.utc).isoformat(), "by_name": user["full_name"], "by_badge": user["badge_number"],
            "role": user["role"], "text": text, "internal": internal}


def _present(row: dict, user: dict) -> dict:
    lab = has(user, "requests.read_all")
    row["status_group"] = group_of(row["case_status"]) if row.get("case_status") else None
    if not lab:
        row.pop("case_status", None)  # requesters see the status group only
    return row


# ------------------------------------------------------------------ submit
class ItemIn(BaseModel):
    category: str
    make: str = ""
    model: str = ""
    serial_imei: str = ""
    seal_no: str = ""
    description: str = ""


class EntityIn(BaseModel):
    entity_type: str
    value: str = Field(min_length=1)
    notes: str = ""


class RequestIn(BaseModel):
    requesting_agency: str = Field(min_length=2)
    officer_name: str = Field(min_length=2)
    officer_contact: str = Field(min_length=3)
    offence: str = Field(min_length=3)
    urgency: str = "Normal"
    discipline: str = "computer"
    requested_examinations: str = Field(min_length=5)
    legal_authority: str = Field(min_length=3, description="Warrant / court order reference")
    summary: str = ""
    items: list[ItemIn] = Field(min_length=1)
    entities: list[EntityIn] = []


@router.post("", status_code=201)
def submit_request(body: RequestIn, user: dict = Depends(require("requests.submit"))):
    if body.urgency not in URGENCIES:
        bad("Unknown urgency")
    if body.discipline not in DISCIPLINES:
        bad("Unknown discipline")
    for it in body.items:
        if it.category not in CATEGORIES:
            bad(f"Unknown item category '{it.category}'")
    for e in body.entities:
        if e.entity_type not in ENTITY_TYPES:
            bad(f"Unknown entity type '{e.entity_type}'")
    with db.tx() as cur:
        cur.execute("""INSERT INTO service_requests (request_number, submitted_by, requesting_agency, officer_name, officer_contact,
                              offence, urgency, discipline, requested_examinations, legal_authority, summary, entities)
                       VALUES (next_request_number(), %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, request_number, status::text AS status""",
                    (user["id"], body.requesting_agency, body.officer_name, body.officer_contact, body.offence, body.urgency,
                     body.discipline, body.requested_examinations, body.legal_authority, body.summary,
                     json.dumps([e.model_dump() for e in body.entities])))
        req = cur.fetchone()
        for n, it in enumerate(body.items, 1):
            cur.execute("""INSERT INTO request_items (request_id, item_no, category, make, model, serial_imei, seal_no, description)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (req["id"], n, it.category, it.make, it.model, it.serial_imei, it.seal_no, it.description))
        audit(cur, user, "request.submit", "service_request", req["id"], request_number=req["request_number"],
              agency=body.requesting_agency, items=len(body.items), urgency=body.urgency)
    return req


# ------------------------------------------------------------------ read
@router.get("")
def list_requests(status: str | None = None, user: dict = Depends(require(*READ))):
    clause, params = _scope(user)
    sql = f"{LIST_SQL} WHERE {clause}"
    if status:
        sql += " AND r.status::text = %s"
        params.append(status)
    sql += """ ORDER BY CASE r.status WHEN 'submitted' THEN 0 WHEN 'triaged' THEN 1 WHEN 'accepted' THEN 2 ELSE 3 END,
                        CASE r.urgency WHEN 'Urgent' THEN 0 WHEN 'High' THEN 1 WHEN 'Normal' THEN 2 ELSE 3 END, r.created_at DESC"""
    with db.tx() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return [_present(r, user) for r in rows]


@router.get("/intake-items")
def intake_items(case_id: str, user: dict = Depends(require("requests.items", "requests.read_all"))):
    """Declared items of a converted request that have not yet been received as exhibits (for lab intake)."""
    with db.tx() as cur:
        cur.execute("""SELECT i.id, i.item_no, i.category, i.make, i.model, i.serial_imei, i.seal_no, i.description,
                              r.request_number, r.officer_name, r.requesting_agency
                       FROM request_items i JOIN service_requests r ON r.id = i.request_id
                       WHERE r.case_id = %s AND i.exhibit_id IS NULL ORDER BY i.item_no""", (case_id,))
        return cur.fetchall()


@router.get("/{request_id}")
def get_request(request_id: str, user: dict = Depends(require(*READ))):
    lab = has(user, "requests.read_all")
    with db.tx() as cur:
        req = _load(cur, user, request_id)
        cur.execute(f"{LIST_SQL} WHERE r.id = %s", (request_id,))
        summary = cur.fetchone()
        req.update(case_number=summary["case_number"], case_status=summary["case_status"],
                   item_count=summary["item_count"], received_count=summary["received_count"])
        cur.execute("""SELECT i.id, i.item_no, i.category, i.make, i.model, i.serial_imei, i.seal_no, i.description,
                              e.exhibit_number, e.status AS exhibit_status, e.created_at AS received_at
                       FROM request_items i LEFT JOIN exhibits e ON e.id = i.exhibit_id
                       WHERE i.request_id = %s ORDER BY i.item_no""", (request_id,))
        items = cur.fetchall()
        for it in items:
            if it["exhibit_status"]:
                it["progress"] = ITEM_PROGRESS.get(it["exhibit_status"], it["exhibit_status"])
            else:
                it["progress"] = "Awaiting delivery to lab" if req["case_id"] else "Declared"
        req["items"] = items
        names = {}
        for col in ("submitted_by", "decided_by", "converted_by"):
            if req.get(col):
                cur.execute("SELECT full_name, badge_number FROM users WHERE id = %s", (req[col],))
                u = cur.fetchone()
                names[col] = f"{u['full_name']} ({u['badge_number']})"
        req["people"] = names
    if not lab:
        req["comments"] = [c for c in req["comments"] if not c.get("internal")]
    return _present(req, user)


# ------------------------------------------------------------------ triage thread
class CommentIn(BaseModel):
    text: str = Field(min_length=2)
    internal: bool = False


@router.post("/{request_id}/comments", status_code=201)
def add_comment(request_id: str, body: CommentIn, user: dict = Depends(require("requests.triage", "requests.read_own"))):
    lab = has(user, "requests.triage")
    internal = body.internal and lab  # requesters can never post (or see) internal notes
    try:
        with db.tx() as cur:
            req = _load(cur, user, request_id, lock=True)
            if req["status"] in ("rejected", "converted") and not lab:
                bad(f"{req['request_number']} is closed — contact the lab directly")
            new_status = "triaged" if lab and req["status"] == "submitted" else req["status"]
            cur.execute("UPDATE service_requests SET comments = comments || %s::jsonb, status = %s WHERE id = %s",
                        (json.dumps([_comment(user, body.text, internal)]), new_status, request_id))
            audit(cur, user, "request.comment", "service_request", request_id, request_number=req["request_number"],
                  internal=internal, status_change=new_status if new_status != req["status"] else None)
    except HTTPException as exc:
        if exc.status_code != 403:
            log_block(user, "request.comment", exc, request_id=request_id)
        raise
    return {"ok": True, "status": new_status}


# ------------------------------------------------------------------ accept / reject
class DecisionIn(BaseModel):
    decision: str
    reason: str = ""


@router.post("/{request_id}/decision")
def decide(request_id: str, body: DecisionIn, user: dict = Depends(require("requests.decide"))):
    if body.decision not in ("accept", "reject"):
        bad("decision must be accept or reject")
    if body.decision == "reject" and len(body.reason.strip()) < 5:
        bad("A reason (at least 5 characters) is required to reject a request")
    status = "accepted" if body.decision == "accept" else "rejected"
    try:
        with db.tx() as cur:
            req = _load(cur, user, request_id, lock=True)
            note = f"{'Accepted' if status == 'accepted' else 'Rejected'}: {body.reason.strip()}" if body.reason.strip() else "Accepted"
            cur.execute("""UPDATE service_requests SET status = %s, decision_reason = %s, decided_by = %s, decided_at = now(),
                                  comments = comments || %s::jsonb WHERE id = %s""",
                        (status, body.reason.strip() or None, user["id"], json.dumps([_comment(user, note, False)]), request_id))
            audit(cur, user, f"request.{body.decision}", "service_request", request_id,
                  request_number=req["request_number"], reason=body.reason)
    except HTTPException as exc:
        log_block(user, f"request.{body.decision}", exc, request_id=request_id)
        raise
    return {"ok": True, "status": status}


# ------------------------------------------------------------------ convert to case
class ConvertIn(BaseModel):
    title: str | None = None
    discipline: str | None = None
    priority: str | None = None
    lead_officer_id: str | None = None


@router.post("/{request_id}/convert", status_code=201)
def convert(request_id: str, body: ConvertIn, user: dict = Depends(require("requests.convert"))):
    """Accept (if needed) and convert a request into a case in one transaction."""
    try:
        with db.tx() as cur:
            req = _load(cur, user, request_id, lock=True)
            if req["status"] in ("rejected", "converted"):
                raise HTTPException(409, {"code": "REQUEST_CLOSED", "message": f"{req['request_number']} is already {req['status']}"})
            discipline = body.discipline or req["discipline"]
            priority = body.priority or req["urgency"]
            if discipline not in DISCIPLINES:
                bad("Unknown discipline")
            if priority not in URGENCIES:
                bad("Unknown priority")
            title = (body.title or f"{req['offence']} — {req['requesting_agency']}").strip()
            description = (f"Converted from agency request {req['request_number']}.\n"
                           f"Requesting officer: {req['officer_name']} ({req['officer_contact']}).\n"
                           f"Legal authority: {req['legal_authority']}.\n"
                           f"Examinations requested: {req['requested_examinations']}\n{req['summary']}").strip()
            cur.execute("""INSERT INTO cases (case_number, title, description, discipline, priority, requesting_agency, offence,
                                              created_by, status)
                           VALUES (next_case_number(), %s,%s,%s,%s,%s,%s,%s,'Intake') RETURNING id, case_number""",
                        (title, description, discipline, priority, req["requesting_agency"], req["offence"], user["id"]))
            case = cur.fetchone()
            if body.lead_officer_id:
                cur.execute("INSERT INTO case_assignments (case_id, user_id, assignment, assigned_by, reason) "
                            "VALUES (%s,%s,'lead',%s,%s)", (case["id"], body.lead_officer_id, user["id"],
                                                             f"Assigned on conversion of {req['request_number']}"))
            for e in req["entities"] or []:
                if e.get("entity_type") in ENTITY_TYPES and e.get("value"):
                    cur.execute("INSERT INTO case_entities (case_id, entity_type, value, notes, created_by) VALUES (%s,%s,%s,%s,%s)",
                                (case["id"], e["entity_type"], e["value"], e.get("notes") or f"From {req['request_number']}", user["id"]))
            cur.execute("SELECT count(*) AS n FROM request_items WHERE request_id = %s", (request_id,))
            n_items = cur.fetchone()["n"]
            note = f"Accepted and converted to case {case['case_number']}. Declared items will be linked as exhibits when received at intake."
            cur.execute("""UPDATE service_requests SET status = 'converted', case_id = %s, converted_by = %s, converted_at = now(),
                                  decided_by = coalesce(decided_by, %s), decided_at = coalesce(decided_at, now()),
                                  comments = comments || %s::jsonb WHERE id = %s""",
                        (case["id"], user["id"], user["id"], json.dumps([_comment(user, note, False)]), request_id))
            audit(cur, user, "case.create", "case", case["id"], case_number=case["case_number"], lead=body.lead_officer_id,
                  source_request=req["request_number"])
            audit(cur, user, "request.convert", "service_request", request_id, request_number=req["request_number"],
                  case_id=case["id"], case_number=case["case_number"], items=n_items,
                  entities=len(req["entities"] or []))
    except HTTPException as exc:
        if exc.status_code != 403:
            log_block(user, "request.convert", exc, request_id=request_id)
        raise
    return {"ok": True, "case_id": case["id"], "case_number": case["case_number"]}
