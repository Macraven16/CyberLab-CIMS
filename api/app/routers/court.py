"""Court-ready expert reports — controlled-document workflow + public verification.

  draft ──submit (author PIN)──▶ in_review ──approve (reviewer PIN)──▶ approved ──issue (Lab Manager PIN)──▶ issued
    ▲                               │ return                              │ return
    └───────────────────────────────┴─────────────────────────────────────┘
  issued ──amend──▶ new version (draft) … on issue the previous version becomes "superseded"
  issued ──withdraw (Lab Manager PIN)──▶ withdrawn

ISO gates (examiner competence 6.2, reviewer impartiality, open NCW 7.10, custody integrity)
are enforced by the `court_gate` database trigger; the API adds role/PIN checks.
"""
import hashlib
import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from .. import court, db
from ..rbac import ROLE_LABELS
from ..security import audit, forbid, has, log_block, require, verify_secret
from ..storage import read_stored, store_bytes
from .common import bad, ensure_case_visible, not_found


def conflict(msg: str, code: str = "COURT_WORKFLOW"):
    """State conflict (wrong lifecycle stage): HTTP 409, consistent with the database gates."""
    raise HTTPException(409, {"code": code, "message": msg})

router = APIRouter(prefix="/api", tags=["court-reports"])

REPORT_SQL = """
SELECT r.*, c.case_number, c.title AS case_title, c.discipline::text AS discipline,
       au.full_name AS author_name, au.badge_number AS author_badge,
       rv.full_name AS reviewer_name, rv.badge_number AS reviewer_badge,
       iu.full_name AS issuer_name, iu.badge_number AS issuer_badge
FROM court_reports r JOIN cases c ON c.id = r.case_id JOIN users au ON au.id = r.author_id
LEFT JOIN users rv ON rv.id = r.reviewer_id LEFT JOIN users iu ON iu.id = r.issued_by
"""


def _pin_ok(cur, user, pin) -> bool:
    cur.execute("SELECT pin_hash FROM users WHERE id = %s", (user["id"],))
    row = cur.fetchone()
    return bool(pin and row and verify_secret(pin, row["pin_hash"]))


def _event(cur, report_id, user, action, comment="", pin=False, sha=None, at=None):
    cur.execute("""INSERT INTO court_report_events (report_id, action, user_id, badge_number, role, pin_verified, comment, pdf_sha256, at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,coalesce(%s, now()))""",
                (report_id, action, user["id"], user["badge_number"], user["role"], pin, comment, sha, at))


def _load(cur, user, report_id) -> dict:
    cur.execute(REPORT_SQL + " WHERE r.id = %s", (report_id,))
    r = cur.fetchone() or not_found("Court report")
    # visible to the author, the assigned reviewer, or anyone who can see the case & its findings
    if str(user["id"]) not in (str(r["author_id"]), str(r["reviewer_id"])):
        ensure_case_visible(cur, user, r["case_id"])
    return r


def _events(cur, report_id):
    cur.execute("""SELECT e.id, e.action, e.at, e.badge_number, e.role, e.pin_verified, e.comment, e.pdf_sha256, u.full_name
                   FROM court_report_events e LEFT JOIN users u ON u.id = e.user_id
                   WHERE e.report_id = %s ORDER BY e.id""", (report_id,))
    return cur.fetchall()


def _readiness(cur, r, facts) -> list[dict]:
    """Pre-flight checklist mirroring the database gates, so the UI can show what still blocks issue."""
    content = r["content"] or {}
    cur.execute("SELECT count(*) AS n FROM nonconforming_work WHERE case_id = %s AND status = 'open'", (r["case_id"],))
    ncw = cur.fetchone()["n"]
    cur.execute("SELECT has_valid_cert(%s, %s::discipline) AS ok, (SELECT role::text FROM users WHERE id = %s) AS role",
                (r["author_id"], r["discipline"], r["author_id"]))
    cert = cur.fetchone()
    missing = [k for k in ("instructions", "methodology", "findings", "opinion", "declaration") if not (content.get(k) or "").strip()]
    return [
        {"key": "content", "label": "Required sections completed (instructions, methodology, findings, opinion, declaration)",
         "ok": not missing, "detail": ("Missing: " + ", ".join(missing)) if missing else ""},
        {"key": "competence", "label": f"Examiner holds a valid {r['discipline']} certification (Clause 6.2)",
         "ok": cert["role"] != "DES" or cert["ok"], "detail": ""},
        {"key": "custody", "label": "All exhibit custody chains verify (SHA-256)", "ok": facts["custody_all_ok"], "detail": ""},
        {"key": "ncw", "label": "No open nonconforming work on the case (Clauses 7.9–7.11)", "ok": ncw == 0,
         "detail": f"{ncw} open" if ncw else ""},
        {"key": "exhibits", "label": "At least one exhibit registered", "ok": bool(facts["exhibits"]), "detail": ""},
    ]


# --------------------------------------------------------------------------- list / create
@router.get("/court-reports")
def list_reports(case_id: str | None = None, user: dict = Depends(require("court.read"))):
    with db.tx() as cur:
        sql = REPORT_SQL + " WHERE TRUE"
        params: list = []
        if case_id:
            sql += " AND r.case_id = %s"
            params.append(case_id)
        if not has(user, "cases.read_all"):
            from .common import visibility_clause
            clause, vp = visibility_clause(user, "c")
            sql += f" AND ({clause} OR r.author_id = %s OR r.reviewer_id = %s)"
            params += [*vp, user["id"], user["id"]]
        cur.execute(sql + " ORDER BY r.report_number DESC, r.version DESC", params)
        rows = cur.fetchall()
    for r in rows:
        r.pop("content", None)
        r.pop("snapshot", None)
    return rows


class CreateIn(BaseModel):
    case_id: str
    title: str = ""


@router.post("/court-reports", status_code=201)
def create_report(body: CreateIn, user: dict = Depends(require("court.draft"))):
    try:
        with db.tx() as cur:
            case = ensure_case_visible(cur, user, body.case_id)
            if user["role"] != "LAB_MANAGER":
                cur.execute("SELECT 1 FROM case_assignments WHERE case_id=%s AND user_id=%s AND ended_at IS NULL", (body.case_id, user["id"]))
                if not cur.fetchone():
                    forbid(user, "draft a court report for a case you are not assigned to")
            cur.execute("""SELECT report_number FROM court_reports WHERE case_id = %s AND status IN ('draft','in_review','approved')""",
                        (body.case_id,))
            if cur.fetchone():
                conflict("This case already has a court report in progress — open it instead")
            facts = court.gather_facts(cur, body.case_id, user["id"])
            cur.execute("""INSERT INTO court_reports (report_number, case_id, title, content, author_id)
                           VALUES (next_court_report_number(), %s, %s, %s, %s) RETURNING id, report_number, version""",
                        (body.case_id, body.title or f"Expert forensic examination report — {case['case_number']}",
                         Jsonb(court.default_content(facts)), user["id"]))
            r = cur.fetchone()
            _event(cur, r["id"], user, "created")
            audit(cur, user, "court.create", "court_report", r["id"], report_number=r["report_number"], case_number=case["case_number"])
    except HTTPException as exc:
        log_block(user, "court.create", exc, case_id=body.case_id)
        raise
    return r


# --------------------------------------------------------------------------- detail / edit
@router.get("/court-reports/{report_id}")
def get_report(report_id: str, user: dict = Depends(require("court.read"))):
    with db.tx() as cur:
        r = _load(cur, user, report_id)
        facts = r["snapshot"] if r["snapshot"] else court.gather_facts(cur, r["case_id"], r["author_id"])
        events = _events(cur, report_id)
        readiness = _readiness(cur, r, facts) if r["status"] in ("draft", "in_review", "approved") else []
        cur.execute("""SELECT id, version, status, issued_at, pdf_sha256, amendment_reason FROM court_reports
                       WHERE report_number = %s ORDER BY version""", (r["report_number"],))
        versions = cur.fetchall()
    r["facts"] = facts
    r["events"] = events
    r["readiness"] = readiness
    r["versions"] = versions
    r["sections"] = [{"key": k, "label": lbl, "hint": hint} for k, lbl, hint in court.SECTIONS]
    r["verify_url"] = court.verify_url(r["report_number"], r["version"])
    r["can"] = {
        "edit": r["status"] == "draft" and (str(user["id"]) == str(r["author_id"]) or user["role"] == "LAB_MANAGER"),
        "submit": r["status"] == "draft" and str(user["id"]) == str(r["author_id"]),
        "review": r["status"] == "in_review" and str(user["id"]) == str(r["reviewer_id"]),
        "issue": r["status"] == "approved" and has(user, "court.authorize"),
        "amend": r["status"] == "issued" and (str(user["id"]) == str(r["author_id"]) or has(user, "court.authorize"))
                 and not any(v["status"] in ("draft", "in_review", "approved") for v in versions),
        "withdraw": r["status"] in ("issued", "draft") and has(user, "court.authorize"),
    }
    return r


class ContentIn(BaseModel):
    content: dict
    title: str | None = None


@router.put("/court-reports/{report_id}/content")
def save_content(report_id: str, body: ContentIn, user: dict = Depends(require("court.draft"))):
    allowed = {k for k, _, _ in court.SECTIONS}
    clean = {k: str(v) for k, v in body.content.items() if k in allowed}
    try:
        with db.tx() as cur:
            r = _load(cur, user, report_id)
            if r["status"] != "draft":
                conflict("Report content is locked once submitted for review")
            if str(user["id"]) != str(r["author_id"]) and user["role"] != "LAB_MANAGER":
                forbid(user, "edit another examiner's court report")
            merged = {**(r["content"] or {}), **clean}
            cur.execute("UPDATE court_reports SET content = %s, title = coalesce(%s, title) WHERE id = %s",
                        (Jsonb(merged), body.title, report_id))
            changed = sorted(k for k in clean if (r["content"] or {}).get(k) != clean[k])
            if changed:
                _event(cur, report_id, user, "edited", "Sections: " + ", ".join(changed))
    except HTTPException as exc:
        log_block(user, "court.edit", exc, report_id=report_id)
        raise
    return {"ok": True}


# --------------------------------------------------------------------------- workflow
class SubmitIn(BaseModel):
    reviewer_id: str
    pin: str = Field(min_length=4)
    confirm_declaration: bool


class DecisionIn(BaseModel):
    decision: str           # approve | return
    comments: str = Field(min_length=3)
    pin: str = Field(min_length=4)


class PinIn(BaseModel):
    pin: str = Field(min_length=4)
    reason: str = ""


@router.post("/court-reports/{report_id}/submit")
def submit(report_id: str, body: SubmitIn, user: dict = Depends(require("court.draft"))):
    try:
        with db.tx() as cur:
            r = _load(cur, user, report_id)
            if str(user["id"]) != str(r["author_id"]):
                forbid(user, "sign a court report you did not author")
            if not body.confirm_declaration:
                conflict("You must confirm the examiner's declaration before signing")
            if not _pin_ok(cur, user, body.pin):
                bad("PIN verification failed — signature not applied", "PIN_FAILED")
            facts = court.gather_facts(cur, r["case_id"], r["author_id"])
            failing = [c for c in _readiness(cur, r, facts) if not c["ok"] and c["key"] == "content"]
            if failing:
                conflict(failing[0]["label"] + " — " + failing[0]["detail"])
            cur.execute("SELECT role::text AS role FROM users WHERE id = %s", (body.reviewer_id,))
            rr = cur.fetchone()
            if not rr or rr["role"] not in ("REVIEWER", "DES", "LAB_MANAGER"):
                bad("Technical reviewer must be a Peer Reviewer, examiner or Lab Manager")
            cur.execute("UPDATE court_reports SET reviewer_id = %s, status = 'in_review', submitted_at = now() WHERE id = %s",
                        (body.reviewer_id, report_id))
            _event(cur, report_id, user, "submitted", "Examiner signed the report and declaration", pin=True)
            audit(cur, user, "court.submit", "court_report", report_id, report_number=r["report_number"], reviewer=body.reviewer_id)
    except HTTPException as exc:
        if exc.status_code != 403:
            log_block(user, "court.submit", exc, report_id=report_id)
        raise
    return {"ok": True}


@router.post("/court-reports/{report_id}/review")
def review(report_id: str, body: DecisionIn, user: dict = Depends(require("court.review"))):
    if body.decision not in ("approve", "return"):
        bad("decision must be approve or return")
    try:
        with db.tx() as cur:
            r = _load(cur, user, report_id)
            if str(user["id"]) != str(r["reviewer_id"]):
                forbid(user, "review a court report not assigned to you")
            if r["status"] != "in_review":
                conflict("Report is not awaiting technical review")
            if not _pin_ok(cur, user, body.pin):
                bad("PIN verification failed — signature not applied", "PIN_FAILED")
            new = "approved" if body.decision == "approve" else "draft"
            cur.execute("UPDATE court_reports SET status = %s, reviewed_at = now(), review_comments = %s WHERE id = %s",
                        (new, body.comments, report_id))
            _event(cur, report_id, user, "approved" if new == "approved" else "returned", body.comments, pin=True)
            audit(cur, user, f"court.review_{body.decision}", "court_report", report_id, report_number=r["report_number"])
    except HTTPException as exc:
        if exc.status_code != 403:
            log_block(user, "court.review", exc, report_id=report_id)
        raise
    return {"ok": True}


@router.post("/court-reports/{report_id}/return")
def return_to_draft(report_id: str, body: PinIn, user: dict = Depends(require("court.authorize"))):
    if len(body.reason.strip()) < 5:
        bad("Give a reason for returning the report")
    with db.tx() as cur:
        r = _load(cur, user, report_id)
        if r["status"] != "approved":
            conflict("Only approved reports awaiting issue can be returned by the Lab Manager")
        if not _pin_ok(cur, user, body.pin):
            bad("PIN verification failed", "PIN_FAILED")
        cur.execute("UPDATE court_reports SET status = 'draft' WHERE id = %s", (report_id,))
        _event(cur, report_id, user, "returned", body.reason, pin=True)
        audit(cur, user, "court.return", "court_report", report_id, reason=body.reason)
    return {"ok": True}


def issue_report(cur, user: dict, report_id: str, at=None) -> dict:
    """Freeze facts, render the final PDF, store it and record its SHA-256. Shared with the seed script
    (which passes `at` to back-date historic reports)."""
    cur.execute(REPORT_SQL + " WHERE r.id = %s", (report_id,))
    r = cur.fetchone()
    facts = court.gather_facts(cur, r["case_id"], r["author_id"])
    cur.execute("SELECT coalesce(%s, now()) AS t", (at,))
    issued_at = cur.fetchone()["t"]
    r.update({"issuer_name": user["full_name"], "issuer_badge": user["badge_number"], "issued_at": issued_at,
              "pdf_sha256_prev": bool(r["supersedes_id"])})
    events = _events(cur, report_id)
    events.append({"action": "issued", "full_name": user["full_name"], "badge_number": user["badge_number"],
                   "at": issued_at, "pin_verified": True})
    pdf = court.render_pdf(r, facts, events, final=True)
    stored = store_bytes(pdf, f"court-reports/{r['report_number']}", f"{r['report_number']}_v{r['version']}.pdf")
    cur.execute("""UPDATE court_reports SET status = 'issued', issued_by = %s, issued_at = %s, snapshot = %s,
                          pdf_sha256 = %s, pdf_size = %s, storage_uri = %s WHERE id = %s""",
                (user["id"], issued_at, Jsonb(json.loads(json.dumps(facts, default=str))), stored["sha256"],
                 stored["size_bytes"], stored["storage_uri"], report_id))
    _event(cur, report_id, user, "issued", "Authorised and issued", pin=True, sha=stored["sha256"], at=at)
    if r["supersedes_id"]:
        cur.execute("UPDATE court_reports SET status = 'superseded' WHERE id = %s AND status = 'issued'", (r["supersedes_id"],))
        _event(cur, r["supersedes_id"], user, "superseded", f"Superseded by version {r['version']}: {r['amendment_reason']}")
    return {"report_number": r["report_number"], "version": r["version"], "sha256": stored["sha256"], "size": stored["size_bytes"]}


@router.post("/court-reports/{report_id}/issue")
def issue(report_id: str, body: PinIn, user: dict = Depends(require("court.authorize"))):
    try:
        with db.tx() as cur:
            r = _load(cur, user, report_id)
            if r["status"] != "approved":
                conflict("Only reports approved by the technical reviewer can be issued")
            if str(user["id"]) == str(r["author_id"]):
                bad("The author cannot also authorise their own report", "ISO17025_IMPARTIALITY")
            if not _pin_ok(cur, user, body.pin):
                bad("PIN verification failed — signature not applied", "PIN_FAILED")
            res = issue_report(cur, user, report_id)
            audit(cur, user, "court.issue", "court_report", report_id, **res)
    except HTTPException as exc:
        if exc.status_code != 403:
            log_block(user, "court.issue", exc, report_id=report_id)
        raise
    return res


class AmendIn(BaseModel):
    reason: str = Field(min_length=10)


@router.post("/court-reports/{report_id}/amend", status_code=201)
def amend(report_id: str, body: AmendIn, user: dict = Depends(require("court.draft", "court.authorize"))):
    with db.tx() as cur:
        r = _load(cur, user, report_id)
        if r["status"] != "issued":
            conflict("Only the current issued version can be amended")
        if str(user["id"]) != str(r["author_id"]) and not has(user, "court.authorize"):
            forbid(user, "amend another examiner's report")
        cur.execute("""INSERT INTO court_reports (report_number, version, case_id, title, content, author_id, supersedes_id, amendment_reason)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, version""",
                    (r["report_number"], r["version"] + 1, r["case_id"], r["title"], Jsonb(r["content"]), r["author_id"],
                     report_id, body.reason))
        new = cur.fetchone()
        _event(cur, new["id"], user, "amended", f"Amendment of version {r['version']}: {body.reason}")
        audit(cur, user, "court.amend", "court_report", new["id"], report_number=r["report_number"], version=new["version"])
    return new


@router.post("/court-reports/{report_id}/withdraw")
def withdraw(report_id: str, body: PinIn, user: dict = Depends(require("court.authorize"))):
    if len(body.reason.strip()) < 10:
        bad("A withdrawal reason of at least 10 characters is required")
    with db.tx() as cur:
        r = _load(cur, user, report_id)
        if r["status"] not in ("issued", "draft"):
            conflict("Only issued or draft reports can be withdrawn")
        if not _pin_ok(cur, user, body.pin):
            bad("PIN verification failed", "PIN_FAILED")
        cur.execute("UPDATE court_reports SET status = 'withdrawn', withdrawn_reason = %s WHERE id = %s", (body.reason, report_id))
        _event(cur, report_id, user, "withdrawn", body.reason, pin=True)
        audit(cur, user, "court.withdraw", "court_report", report_id, reason=body.reason)
    return {"ok": True}


# --------------------------------------------------------------------------- PDFs
@router.get("/court-reports/{report_id}/pdf")
def pdf(report_id: str, user: dict = Depends(require("court.read"))):
    with db.tx() as cur:
        r = _load(cur, user, report_id)
        if r["status"] in ("issued", "superseded") or (r["status"] == "withdrawn" and r["storage_uri"]):
            data = read_stored(r["storage_uri"])
            if hashlib.sha256(data).hexdigest() != r["pdf_sha256"].strip():
                raise HTTPException(500, {"code": "INTEGRITY", "message": "Stored PDF no longer matches its registered SHA-256"})
            kind = "issued"
        else:
            facts = court.gather_facts(cur, r["case_id"], r["author_id"])
            data = court.render_pdf(r, facts, _events(cur, report_id), final=False)
            kind = "draft"
        audit(cur, user, f"court.download_{kind}", "court_report", report_id, report_number=r["report_number"], version=r["version"])
    suffix = "" if kind == "issued" else "_DRAFT"
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{r["report_number"]}_v{r["version"]}{suffix}.pdf"'})


# --------------------------------------------------------------------------- public verification (no login)
def _public(r) -> dict:
    return {"report_number": r["report_number"], "version": r["version"], "status": r["status"],
            "case_number": r["case_number"], "issued_at": r["issued_at"], "examiner": f"{r['author_name']} ({r['author_badge']})",
            "issued_by": f"{r['issuer_name']} ({r['issuer_badge']})" if r["issuer_name"] else None,
            "sha256": r["pdf_sha256"], "size": r["pdf_size"], "withdrawn_reason": r["withdrawn_reason"],
            "amendment_reason": r["amendment_reason"]}


@router.get("/verify/{report_number}")
def verify_lookup(report_number: str):
    with db.tx() as cur:
        cur.execute(REPORT_SQL + " WHERE r.report_number = %s AND r.status IN ('issued','superseded','withdrawn') "
                                 "AND r.pdf_sha256 IS NOT NULL ORDER BY r.version", (report_number.strip().upper(),))
        rows = cur.fetchall()
        audit(cur, None, "court.verify_lookup", "court_report", report_number, found=len(rows))
    if not rows:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "No issued report with that number is registered"})
    return {"report_number": report_number, "versions": [_public(r) for r in rows]}


@router.post("/verify")
async def verify_file(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > 50 * 1024 * 1024:
        bad("File too large")
    sha = hashlib.sha256(data).hexdigest()
    with db.tx() as cur:
        cur.execute(REPORT_SQL + " WHERE r.pdf_sha256 = %s", (sha,))
        r = cur.fetchone()
        audit(cur, None, "court.verify_file", "court_report", r and r["report_number"], sha256=sha, matched=bool(r))
    if not r:
        return {"match": False, "sha256": sha,
                "message": "This file does not match any issued report. It may have been altered, or it is not an official issued copy."}
    current = r["status"] == "issued"
    return {"match": True, "sha256": sha, "current": current, "report": _public(r),
            "message": ("Authentic and current: this file is byte-for-byte identical to the issued report."
                        if current else f"Authentic, but this version is {r['status'].upper()} — "
                        + ("a newer version exists." if r["status"] == "superseded" else "it has been withdrawn."))}
