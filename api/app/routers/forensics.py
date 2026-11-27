"""Module 5 (Forensic Modules) and Module 6 (Quality Management — ISO/IEC 17025 gates)."""
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import db
from ..security import audit, forbid, has, log_block, require
from ..storage import open_stored, store_upload
from .common import bad, ensure_case_visible, not_found, visibility_clause

router = APIRouter(prefix="/api", tags=["forensics", "quality"])


# ======================================================================= Forensic files
@router.get("/forensics/files")
def list_files(case_id: str | None = None, user: dict = Depends(require("forensics.read"))):
    clause, params = visibility_clause(user, "c")
    sql = f"""SELECT f.id, f.filename, f.size_bytes, f.sha256, f.md5, f.storage_backend, f.storage_uri, f.notes, f.uploaded_at,
                     c.id AS case_id, c.case_number, e.exhibit_number, u.full_name AS uploaded_by_name, u.badge_number AS uploaded_by_badge
              FROM evidence_files f JOIN cases c ON c.id = f.case_id JOIN users u ON u.id = f.uploaded_by
              LEFT JOIN exhibits e ON e.id = f.exhibit_id WHERE {clause}"""
    if case_id:
        sql += " AND f.case_id = %s"
        params.append(case_id)
    with db.tx() as cur:
        cur.execute(sql + " ORDER BY f.uploaded_at DESC", params)
        return cur.fetchall()


@router.post("/forensics/files", status_code=201)
def upload_file(case_id: str = Form(...), exhibit_id: str | None = Form(default=None), notes: str = Form(default=""),
                file: UploadFile = File(...), user: dict = Depends(require("forensics.write"))):
    with db.tx() as cur:
        case = ensure_case_visible(cur, user, case_id)
        if case["status"] in ("Peer Review", "Completed", "Released"):
            bad(f"{case['case_number']} is locked ({case['status']})", "CASE_LOCKED")
    stored = store_upload(file, f"cases/{case_id}")
    with db.tx() as cur:
        cur.execute("""INSERT INTO evidence_files (case_id, exhibit_id, filename, size_bytes, sha256, md5, storage_backend,
                                                   storage_uri, notes, uploaded_by)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, uploaded_at""",
                    (case_id, exhibit_id or None, stored["filename"], stored["size_bytes"], stored["sha256"], stored["md5"],
                     stored["storage_backend"], stored["storage_uri"], notes, user["id"]))
        row = cur.fetchone()
        audit(cur, user, "forensics.file_upload", "case", case_id, file_id=row["id"], sha256=stored["sha256"],
              md5=stored["md5"], size=stored["size_bytes"])
    return {**row, **stored}


@router.get("/forensics/files/{file_id}/download")
def download_file(file_id: str, user: dict = Depends(require("forensics.read"))):
    with db.tx() as cur:
        cur.execute("SELECT * FROM evidence_files WHERE id = %s", (file_id,))
        f = cur.fetchone() or not_found("File")
        ensure_case_visible(cur, user, f["case_id"])
        audit(cur, user, "forensics.file_download", "case", f["case_id"], file_id=file_id, sha256=f["sha256"])
    return StreamingResponse(open_stored(f["storage_uri"]), media_type="application/octet-stream",
                             headers={"Content-Disposition": f'attachment; filename="{f["filename"]}"',
                                      "X-SHA256": f["sha256"]})


@router.get("/forensics/notes")
def exam_notes(case_id: str | None = None, user: dict = Depends(require("forensics.read"))):
    clause, params = visibility_clause(user, "c")
    sql = f"""SELECT w.id, w.created_at, w.badge_number, u.full_name, w.entry_type, w.hours, w.notes,
                     c.id AS case_id, c.case_number, e.exhibit_number, q.asset_tag AS equipment_tag
              FROM officer_work_logs w JOIN cases c ON c.id = w.case_id JOIN users u ON u.id = w.user_id
              LEFT JOIN exhibits e ON e.id = w.exhibit_id LEFT JOIN lab_equipment q ON q.id = w.equipment_id
              WHERE w.entry_type IN ('acquisition','exam_note') AND {clause}"""
    if case_id:
        sql += " AND w.case_id = %s"
        params.append(case_id)
    with db.tx() as cur:
        cur.execute(sql + " ORDER BY w.created_at DESC LIMIT 200", params)
        return cur.fetchall()


@router.get("/forensics/reprocessing")
def reprocessing_queue(status: str | None = None, user: dict = Depends(require("forensics.read", "command.read"))):
    clause, params = ("TRUE", []) if has(user, "cases.read_all") else visibility_clause(user, "c")
    sql = f"""SELECT e.id, e.exhibit_number, e.category, e.make, e.model, e.serial_imei, e.reprocessing_status,
                     e.status, c.case_number, c.id AS case_id, c.status::text AS case_status
              FROM exhibits e JOIN cases c ON c.id = e.case_id
              WHERE e.reprocessing_status <> 'none' AND {clause}"""
    if status:
        sql += " AND e.reprocessing_status = %s"
        params.append(status)
    with db.tx() as cur:
        cur.execute(sql + " ORDER BY e.exhibit_number", params)
        return cur.fetchall()


# ======================================================================= Quality: competence
@router.get("/quality/certifications")
def certifications(user: dict = Depends(require("quality.read"))):
    with db.tx() as cur:
        cur.execute("""SELECT c.id, c.discipline::text AS discipline, c.name, c.issuer, c.issued_on, c.expires_on,
                              c.expires_on >= current_date AS valid, (c.expires_on - current_date) AS days_left,
                              u.id AS user_id, u.full_name, u.badge_number, u.role::text AS role
                       FROM certifications c JOIN users u ON u.id = c.user_id ORDER BY u.badge_number, c.discipline""")
        return cur.fetchall()


class CertIn(BaseModel):
    user_id: str
    discipline: str
    name: str
    issuer: str
    issued_on: date
    expires_on: date


@router.post("/quality/certifications", status_code=201)
def add_cert(body: CertIn, user: dict = Depends(require("quality.manage"))):
    with db.tx() as cur:
        cur.execute("""INSERT INTO certifications (user_id, discipline, name, issuer, issued_on, expires_on)
                       VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (body.user_id, body.discipline, body.name, body.issuer, body.issued_on, body.expires_on))
        cid = cur.fetchone()["id"]
        audit(cur, user, "quality.cert_add", "user", body.user_id, cert_id=cid, discipline=body.discipline,
              expires_on=body.expires_on)
    return {"id": cid}


# ======================================================================= Quality: equipment
@router.get("/quality/equipment")
def equipment(user: dict = Depends(require("quality.read", "forensics.write"))):
    with db.tx() as cur:
        cur.execute("""SELECT *, calibration_due >= current_date AND status = 'in_service' AS usable,
                              (calibration_due - current_date) AS days_left FROM lab_equipment ORDER BY asset_tag""")
        return cur.fetchall()


class CalibrateIn(BaseModel):
    last_calibrated: date
    calibration_due: date
    notes: str = ""


@router.post("/quality/equipment/{equipment_id}/calibrate")
def calibrate(equipment_id: str, body: CalibrateIn, user: dict = Depends(require("quality.manage"))):
    if body.calibration_due <= body.last_calibrated:
        bad("Calibration due date must be after the calibration date")
    with db.tx() as cur:
        cur.execute("""UPDATE lab_equipment SET last_calibrated = %s, calibration_due = %s, status = 'in_service',
                              notes = %s WHERE id = %s RETURNING asset_tag""",
                    (body.last_calibrated, body.calibration_due, body.notes, equipment_id))
        row = cur.fetchone() or not_found("Equipment")
        audit(cur, user, "quality.calibrate", "equipment", equipment_id, asset_tag=row["asset_tag"],
              due=body.calibration_due)
    return {"ok": True}


# ======================================================================= Quality: peer review
@router.get("/quality/reviews")
def reviews(user: dict = Depends(require("quality.read", "review.decide"))):
    with db.tx() as cur:
        sql = """SELECT p.id, p.stage, p.decision, p.comments, p.assigned_at, p.decided_at, p.reviewer_id,
                        u.full_name AS reviewer_name, u.badge_number AS reviewer_badge,
                        c.id AS case_id, c.case_number, c.title, c.status::text AS case_status, c.discipline::text AS discipline,
                        (SELECT lu.full_name FROM case_assignments a JOIN users lu ON lu.id = a.user_id
                          WHERE a.case_id = c.id AND a.assignment = 'lead' AND a.ended_at IS NULL) AS examiner_name
                 FROM peer_reviews p JOIN users u ON u.id = p.reviewer_id JOIN cases c ON c.id = p.case_id"""
        params = []
        if user["role"] == "REVIEWER" or (user["role"] == "DES"):
            sql += " WHERE p.reviewer_id = %s OR EXISTS (SELECT 1 FROM case_assignments a WHERE a.case_id = c.id AND a.user_id = %s)"
            params = [user["id"], user["id"]]
        cur.execute(sql + " ORDER BY (p.decision = 'pending') DESC, p.assigned_at DESC", params)
        return cur.fetchall()


class ReviewerIn(BaseModel):
    stage: str
    reviewer_id: str


@router.post("/cases/{case_id}/reviewers")
def assign_reviewer(case_id: str, body: ReviewerIn, user: dict = Depends(require("review.assign"))):
    if body.stage not in ("technical", "administrative"):
        bad("stage must be technical or administrative")
    try:
        with db.tx() as cur:
            ensure_case_visible(cur, user, case_id)
            cur.execute("SELECT id FROM peer_reviews WHERE case_id = %s AND stage = %s AND decision = 'pending'",
                        (case_id, body.stage))
            existing = cur.fetchone()
            if existing:
                cur.execute("UPDATE peer_reviews SET reviewer_id = %s, assigned_by = %s, assigned_at = now() WHERE id = %s",
                            (body.reviewer_id, user["id"], existing["id"]))
            else:
                cur.execute("INSERT INTO peer_reviews (case_id, stage, reviewer_id, assigned_by) VALUES (%s,%s,%s,%s)",
                            (case_id, body.stage, body.reviewer_id, user["id"]))
            audit(cur, user, "review.assign", "case", case_id, stage=body.stage, reviewer=body.reviewer_id)
    except HTTPException as exc:
        log_block(user, "review.assign", exc, case_id=case_id, stage=body.stage, reviewer=body.reviewer_id)
        raise
    return {"ok": True}


class DecisionIn(BaseModel):
    decision: str
    comments: str = Field(min_length=3)


@router.post("/quality/reviews/{review_id}/decide")
def decide(review_id: str, body: DecisionIn, user: dict = Depends(require("review.decide", "review.assign"))):
    if body.decision not in ("approved", "rejected"):
        bad("decision must be approved or rejected")
    try:
        with db.tx() as cur:
            cur.execute("SELECT p.*, c.case_number, c.status::text AS case_status FROM peer_reviews p "
                        "JOIN cases c ON c.id = p.case_id WHERE p.id = %s", (review_id,))
            rv = cur.fetchone() or not_found("Review")
            if str(rv["reviewer_id"]) != str(user["id"]):
                forbid(user, "decide a review assigned to another reviewer")
            if rv["decision"] != "pending":
                bad("This review has already been decided")
            if rv["case_status"] != "Peer Review":
                bad("Case is not in Peer Review")
            if rv["stage"] == "administrative":
                cur.execute("SELECT 1 FROM peer_reviews WHERE case_id = %s AND stage = 'technical' AND decision = 'approved'",
                            (rv["case_id"],))
                if not cur.fetchone():
                    bad("Administrative review is locked until the Technical review is approved", "REVIEW_LOCKED")
            cur.execute("UPDATE peer_reviews SET decision = %s, comments = %s, decided_at = now() WHERE id = %s",
                        (body.decision, body.comments, review_id))
            if body.decision == "rejected":
                cur.execute("UPDATE peer_reviews SET decision = 'rejected', comments = 'Superseded: other stage rejected', "
                            "decided_at = now() WHERE case_id = %s AND decision = 'pending'", (rv["case_id"],))
                cur.execute("UPDATE cases SET status = 'In Examination' WHERE id = %s", (rv["case_id"],))
            audit(cur, user, f"review.{body.decision}", "case", rv["case_id"], stage=rv["stage"], review_id=review_id)
    except HTTPException as exc:
        if exc.status_code != 403:
            log_block(user, "review.decide", exc, review_id=review_id)
        raise
    return {"ok": True}


# ======================================================================= Quality: NCW
@router.get("/quality/ncw")
def list_ncw(user: dict = Depends(require("quality.read", "ncw.create"))):
    with db.tx() as cur:
        cur.execute("""SELECT n.*, c.case_number, e.exhibit_number, r.full_name AS raised_by_name, r.badge_number AS raised_by_badge,
                              s.full_name AS resolved_by_name
                       FROM nonconforming_work n JOIN cases c ON c.id = n.case_id LEFT JOIN exhibits e ON e.id = n.exhibit_id
                       JOIN users r ON r.id = n.raised_by LEFT JOIN users s ON s.id = n.resolved_by
                       ORDER BY (n.status = 'open') DESC, n.raised_at DESC""")
        return cur.fetchall()


class NcwIn(BaseModel):
    case_id: str
    exhibit_id: str | None = None
    title: str = Field(min_length=3)
    description: str = Field(min_length=3)
    clause: str = "7.10"
    severity: str = "Major"


@router.post("/quality/ncw", status_code=201)
def raise_ncw(body: NcwIn, user: dict = Depends(require("ncw.create"))):
    with db.tx() as cur:
        cur.execute("""INSERT INTO nonconforming_work (case_id, exhibit_id, title, description, clause, severity, raised_by)
                       VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (body.case_id, body.exhibit_id, body.title, body.description, body.clause, body.severity, user["id"]))
        nid = cur.fetchone()["id"]
        audit(cur, user, "ncw.raise", "case", body.case_id, ncw_id=nid, title=body.title)
    return {"id": nid}


class ResolveIn(BaseModel):
    resolution: str = Field(min_length=5)


@router.post("/quality/ncw/{ncw_id}/resolve")
def resolve_ncw(ncw_id: str, body: ResolveIn, user: dict = Depends(require("ncw.resolve"))):
    with db.tx() as cur:
        cur.execute("""UPDATE nonconforming_work SET status = 'resolved', resolution = %s, resolved_by = %s, resolved_at = now()
                       WHERE id = %s AND status = 'open' RETURNING case_id""", (body.resolution, user["id"], ncw_id))
        row = cur.fetchone() or not_found("Open NCW record")
        audit(cur, user, "ncw.resolve", "case", row["case_id"], ncw_id=ncw_id, resolution=body.resolution)
    return {"ok": True}
