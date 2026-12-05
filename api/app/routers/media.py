"""Case imagery (exhibit photographs, extraction-tool screenshots, scene photos) and the live-update signal.

Images are evidence: they are hashed server-side (SHA-256 + MD5) on upload, stored once, and the
`evidence_files` table is append-only, so an image can be added but never altered or removed.
"""
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import StreamingResponse

from .. import db
from ..security import audit, current_user, require
from ..storage import open_stored, store_upload
from .common import bad, ensure_case_visible, not_found

router = APIRouter(prefix="/api", tags=["media", "live"])

READ_CASE = ("cases.read_all", "cases.read_basic", "cases.read_assigned", "cases.read_review")
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
SOURCES = ["Cellebrite UFED", "Cellebrite Physical Analyzer", "Magnet AXIOM", "MSAB XRY", "Oxygen Forensic Detective",
           "Exterro FTK Imager", "Autopsy", "Wireshark", "Scene photograph", "Exhibit photograph",
           "Screenshot (decoded chat)", "Other"]
LOCKED = ("Completed", "Released")


@router.get("/media/sources")
def sources(user: dict = Depends(current_user)):
    return SOURCES


@router.get("/cases/{case_id}/images")
def case_images(case_id: str, user: dict = Depends(require(*READ_CASE))):
    with db.tx() as cur:
        case = ensure_case_visible(cur, user, case_id)
        cur.execute("""SELECT e.id, e.exhibit_number, e.category, e.make, e.model, e.serial_imei, e.tamper_seal_no, e.status,
                              e.intake_photo_uri IS NOT NULL AS has_photo, e.created_at
                       FROM exhibits e WHERE e.case_id = %s ORDER BY e.exhibit_number""", (case_id,))
        exhibits = cur.fetchall()
        cur.execute("""SELECT f.id, f.filename, f.size_bytes, f.sha256, f.md5, f.content_type, f.source, f.notes AS caption,
                              f.uploaded_at, u.full_name AS uploaded_by_name, u.badge_number AS uploaded_by_badge,
                              e.id AS exhibit_id, e.exhibit_number
                       FROM evidence_files f JOIN users u ON u.id = f.uploaded_by
                       LEFT JOIN exhibits e ON e.id = f.exhibit_id
                       WHERE f.case_id = %s AND f.content_type LIKE 'image/%%'
                       ORDER BY f.uploaded_at DESC""", (case_id,))
        images = cur.fetchall()
    return {"case_number": case["case_number"], "locked": case["status"] in LOCKED, "exhibits": exhibits, "images": images,
            "sources": SOURCES}


@router.post("/cases/{case_id}/images", status_code=201)
def add_images(case_id: str, files: list[UploadFile] = File(...), source: str = Form(default="Other"),
               caption: str = Form(default=""), exhibit_id: str | None = Form(default=None),
               user: dict = Depends(require("worklog.create", "forensics.write", "exhibits.write"))):
    with db.tx() as cur:
        case = ensure_case_visible(cur, user, case_id)
        if case["status"] in LOCKED:
            bad(f"{case['case_number']} is {case['status']} — its record is closed to new images", "CASE_LOCKED")
        if exhibit_id:
            cur.execute("SELECT 1 FROM exhibits WHERE id = %s AND case_id = %s", (exhibit_id, case_id))
            if not cur.fetchone():
                bad("That exhibit does not belong to this case")
    if not files:
        bad("Choose at least one image")
    for f in files:
        if (f.content_type or "").lower() not in IMAGE_TYPES:
            bad(f"{f.filename}: only JPEG, PNG, WebP or GIF images can be added here (use Forensic Modules for other files)")
    out = []
    for f in files:
        stored = store_upload(f, f"cases/{case_id}/images")
        with db.tx() as cur:
            cur.execute("""INSERT INTO evidence_files (case_id, exhibit_id, filename, size_bytes, sha256, md5, storage_backend,
                                                       storage_uri, notes, content_type, source, uploaded_by)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, uploaded_at""",
                        (case_id, exhibit_id or None, stored["filename"], stored["size_bytes"], stored["sha256"], stored["md5"],
                         stored["storage_backend"], stored["storage_uri"], caption.strip(), f.content_type.lower(),
                         source.strip()[:80] or "Other", user["id"]))
            row = cur.fetchone()
            audit(cur, user, "case.image_add", "case", case_id, file_id=row["id"], file=stored["filename"],
                  sha256=stored["sha256"], source=source, exhibit_id=exhibit_id)
        out.append({**row, "filename": stored["filename"], "sha256": stored["sha256"], "size_bytes": stored["size_bytes"]})
    return out


@router.get("/images/{file_id}")
def view_image(file_id: str, user: dict = Depends(require(*READ_CASE))):
    with db.tx() as cur:
        cur.execute("SELECT case_id, storage_uri, content_type, sha256 FROM evidence_files WHERE id = %s", (file_id,))
        f = cur.fetchone() or not_found("Image")
        if not f["content_type"].startswith("image/"):
            not_found("Image")
        ensure_case_visible(cur, user, f["case_id"])
    return StreamingResponse(open_stored(f["storage_uri"]), media_type=f["content_type"],
                             headers={"Cache-Control": "private, max-age=86400", "X-SHA256": f["sha256"]})


# ---------------------------------------------------------------------------------------------- live
@router.get("/live")
def live(user: dict = Depends(current_user)):
    """Cheap change fingerprint across every table the screens display. The web app polls this every few
    seconds and refreshes open pages when it changes, so a handoff or work log entered on one desk shows up
    on every other desk without a page reload."""
    with db.tx() as cur:
        cur.execute("""SELECT concat_ws(':',
                          (SELECT coalesce(max(id), 0) FROM audit_log),
                          (SELECT count(*) FROM chain_of_custody),
                          (SELECT count(*) FROM officer_work_logs),
                          (SELECT count(*) FROM evidence_files),
                          (SELECT count(*) FROM court_report_events),
                          (SELECT extract(epoch FROM max(updated_at))::bigint FROM cases),
                          (SELECT extract(epoch FROM max(updated_at))::bigint FROM service_requests),
                          (SELECT count(*) FILTER (WHERE decision <> 'pending') FROM peer_reviews),
                          (SELECT count(*) FILTER (WHERE status = 'open') FROM nonconforming_work),
                          (SELECT count(*) FROM case_messages),
                          (SELECT extract(epoch FROM max(updated_at))::bigint FROM exhibit_tasks)) AS v,
                          now() AS at""")
        row = cur.fetchone()
        cur.execute("""SELECT a.id, a.at, a.action, a.badge_number, u.full_name, a.entity_type, a.detail
                       FROM audit_log a LEFT JOIN users u ON u.id = a.user_id
                       WHERE a.outcome = 'success' AND a.user_id IS NOT NULL AND a.action NOT LIKE 'auth.%%' AND a.action NOT LIKE 'test.%%'
                         AND a.action NOT LIKE 'system.%%'
                       ORDER BY a.id DESC LIMIT 1""")
        latest = cur.fetchone()
    return {"version": row["v"], "server_time": row["at"], "latest": latest}
