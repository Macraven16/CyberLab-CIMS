"""Module 3 (Evidence Inventory & Virtual Vault) and Module 4 (Chain of Custody & Hash Verification)."""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from .. import db
from ..config import settings
from ..pdf import coc_pdf
from ..security import audit, forbid, has, log_block, require, verify_secret
from ..storage import open_stored, store_upload
from .common import bad, ensure_case_visible, not_found, visibility_clause

router = APIRouter(prefix="/api", tags=["evidence"])

VAULT_LAYOUT = {
    "Vault A": {
        "Rack 1": {"Shelf A": ["Locker 01", "Locker 02", "Locker 03", "Faraday F1"],
                   "Shelf B": ["Locker 04", "Locker 05", "Locker 06", "Faraday F2"],
                   "Shelf C": ["Locker 07", "Locker 08", "Locker 09"]},
        "Rack 2": {"Shelf A": ["Locker 10", "Locker 11", "Faraday F3"],
                   "Shelf B": ["Locker 12", "Locker 13", "Faraday F4"],
                   "Shelf C": ["Locker 14", "Locker 15", "Locker 16"]},
    },
    "Vault B (Overflow)": {
        "Rack 1": {"Shelf A": ["Locker 01", "Locker 02"], "Shelf B": ["Faraday F1"]},
    },
}

EXHIBIT_SQL = """
SELECT e.*, c.case_number, c.title AS case_title, c.status::text AS case_status,
       h.full_name AS holder_name, h.badge_number AS holder_badge, h.role::text AS holder_role,
       (SELECT count(*) FROM chain_of_custody x WHERE x.exhibit_id = e.id) AS custody_events
FROM exhibits e JOIN cases c ON c.id = e.case_id LEFT JOIN users h ON h.id = e.current_holder_id
"""


def _exhibit_visible(cur, user, exhibit_id: str | None = None, number: str | None = None) -> dict:
    clause, params = visibility_clause(user, "c")
    if has(user, "exhibits.write", "custody.verify"):
        clause, params = "TRUE", []
    key, val = ("e.id", exhibit_id) if exhibit_id else ("upper(e.exhibit_number)", (number or "").upper().strip())
    cur.execute(f"{EXHIBIT_SQL} WHERE {key} = %s AND {clause}", [val, *params])
    row = cur.fetchone()
    if not row:
        cur.execute(f"SELECT 1 FROM exhibits e WHERE {key} = %s", (val,))
        if cur.fetchone():
            forbid(user, "view this exhibit")
        not_found("Exhibit")
    row.pop("intake_photo_uri_internal", None)
    row["has_photo"] = bool(row.get("intake_photo_uri"))
    return row


@router.get("/vault/layout")
def vault_layout(user: dict = Depends(require("exhibits.read"))):
    with db.tx() as cur:
        cur.execute("SELECT vault, rack, shelf, locker, exhibit_number, category FROM exhibits WHERE status <> 'released'")
        occupied = cur.fetchall()
    return {"layout": VAULT_LAYOUT, "occupied": occupied}


@router.get("/exhibits")
def list_exhibits(case_id: str | None = None, q: str | None = None, reprocessing: bool = False,
                  user: dict = Depends(require("exhibits.read"))):
    clause, params = ("TRUE", []) if has(user, "exhibits.write", "custody.verify") else visibility_clause(user, "c")
    sql = f"{EXHIBIT_SQL} WHERE {clause}"
    if case_id:
        sql += " AND e.case_id = %s"
        params.append(case_id)
    if reprocessing:
        sql += " AND e.reprocessing_status <> 'none'"
    if q:
        sql += " AND (e.exhibit_number ILIKE %s OR e.serial_imei ILIKE %s OR e.make ILIKE %s OR e.model ILIKE %s OR c.case_number ILIKE %s)"
        params += [f"%{q}%"] * 5
    sql += " ORDER BY e.exhibit_number"
    with db.tx() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    for r in rows:
        r["has_photo"] = bool(r.pop("intake_photo_uri", None))
    return rows


class ExhibitIn(BaseModel):
    case_id: str
    category: str
    make: str = ""
    model: str = ""
    serial_imei: str = ""
    description: str = ""
    tamper_seal_no: str = ""
    seal_intact: bool = True
    requires_faraday: bool = False
    vault: str = "Vault A"
    rack: str | None = None
    shelf: str | None = None
    locker: str | None = None
    submitted_by_id: str | None = None
    submitting_pin: str | None = None
    custodian_pin: str = Field(min_length=4)
    notes: str = ""
    request_item_id: str | None = None  # declared item from an agency request being received


def _check_pin(cur, user_id, pin: str | None) -> bool:
    if not user_id or not pin:
        return False
    cur.execute("SELECT pin_hash FROM users WHERE id = %s", (user_id,))
    r = cur.fetchone()
    return bool(r and verify_secret(pin, r["pin_hash"]))


@router.post("/exhibits", status_code=201)
def register_exhibit(body: ExhibitIn, user: dict = Depends(require("exhibits.write"))):
    try:
        with db.tx() as cur:
            cur.execute("SELECT id, case_number FROM cases WHERE id = %s", (body.case_id,))
            case = cur.fetchone() or not_found("Case")
            if not _check_pin(cur, user["id"], body.custodian_pin):
                bad("Your custodian PIN is incorrect", "PIN_FAILED")
            submit_ok = _check_pin(cur, body.submitted_by_id, body.submitting_pin) if body.submitted_by_id else False
            if body.submitted_by_id and not submit_ok:
                bad("Submitting officer PIN is incorrect", "PIN_FAILED")
            cur.execute("SELECT count(*) AS n FROM exhibits WHERE case_id = %s", (body.case_id,))
            num = f"{case['case_number']}-E{cur.fetchone()['n'] + 1:02d}"
            cur.execute("""INSERT INTO exhibits (exhibit_number, case_id, category, make, model, serial_imei, description,
                                   tamper_seal_no, seal_intact, requires_faraday, vault, rack, shelf, locker,
                                   status, current_holder_id, registered_by)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'in_vault',%s,%s) RETURNING id, exhibit_number""",
                        (num, body.case_id, body.category, body.make, body.model, body.serial_imei, body.description,
                         body.tamper_seal_no, body.seal_intact, body.requires_faraday, body.vault, body.rack, body.shelf,
                         body.locker, user["id"], user["id"]))
            ex = cur.fetchone()
            loc = " / ".join(x for x in [body.vault, body.rack, body.shelf, body.locker] if x)
            cur.execute("""INSERT INTO chain_of_custody (exhibit_id, action, from_user_id, to_user_id, location, notes,
                                   releasing_pin_ok, receiving_pin_ok, recorded_by)
                           VALUES (%s,'intake',%s,%s,%s,%s,%s,true,%s)""",
                        (ex["id"], body.submitted_by_id, user["id"], loc,
                         (body.notes or "Exhibit received at lab intake") + ("" if body.seal_intact else " — TAMPER SEAL BROKEN ON ARRIVAL"),
                         submit_ok, user["id"]))
            if body.request_item_id:
                cur.execute("""UPDATE request_items i SET exhibit_id = %s FROM service_requests r
                               WHERE i.id = %s AND r.id = i.request_id AND r.case_id = %s AND i.exhibit_id IS NULL
                               RETURNING r.request_number, i.item_no""", (ex["id"], body.request_item_id, body.case_id))
                linked = cur.fetchone()
                if not linked:
                    bad("That declared item does not belong to this case or has already been received")
                audit(cur, user, "request.item_received", "exhibit", ex["id"], exhibit_number=ex["exhibit_number"],
                      request_number=linked["request_number"], item_no=linked["item_no"])
            if not body.seal_intact:
                cur.execute("""INSERT INTO nonconforming_work (case_id, exhibit_id, title, description, clause, severity, raised_by)
                               VALUES (%s,%s,%s,%s,'7.10','Major',%s)""",
                            (body.case_id, ex["id"], f"Broken tamper seal on {ex['exhibit_number']}",
                             f"Seal {body.tamper_seal_no or '(none)'} was found broken at intake.", user["id"]))
            audit(cur, user, "exhibit.register", "exhibit", ex["id"], exhibit_number=ex["exhibit_number"], location=loc)
    except HTTPException as exc:
        log_block(user, "exhibit.register", exc, case_id=body.case_id)
        raise
    return ex


@router.get("/exhibits/lookup/{number}")
def lookup_exhibit(number: str, user: dict = Depends(require("exhibits.read"))):
    """Barcode / QR scan target."""
    with db.tx() as cur:
        return _exhibit_visible(cur, user, number=number)


@router.get("/exhibits/{exhibit_id}")
def get_exhibit(exhibit_id: str, user: dict = Depends(require("exhibits.read"))):
    with db.tx() as cur:
        return _exhibit_visible(cur, user, exhibit_id=exhibit_id)


@router.post("/exhibits/{exhibit_id}/photo")
def upload_photo(exhibit_id: str, file: UploadFile = File(...), user: dict = Depends(require("exhibits.write"))):
    if not (file.content_type or "").startswith("image/"):
        bad("Intake photo must be an image")
    stored = store_upload(file, f"intake-photos/{exhibit_id}")
    with db.tx() as cur:
        cur.execute("UPDATE exhibits SET intake_photo_uri = %s WHERE id = %s RETURNING id", (stored["storage_uri"], exhibit_id))
        if not cur.fetchone():
            not_found("Exhibit")
        audit(cur, user, "exhibit.photo", "exhibit", exhibit_id, sha256=stored["sha256"])
    return {"ok": True, "sha256": stored["sha256"]}


@router.get("/exhibits/{exhibit_id}/photo")
def get_photo(exhibit_id: str, user: dict = Depends(require("exhibits.read"))):
    with db.tx() as cur:
        ex = _exhibit_visible(cur, user, exhibit_id=exhibit_id)
    if not ex.get("intake_photo_uri"):
        not_found("Photo")
    return StreamingResponse(open_stored(ex["intake_photo_uri"]), media_type="image/jpeg")


class LocationIn(BaseModel):
    vault: str
    rack: str | None = None
    shelf: str | None = None
    locker: str | None = None


class ReprocIn(BaseModel):
    reprocessing_status: str


@router.post("/exhibits/{exhibit_id}/reprocessing")
def set_reprocessing(exhibit_id: str, body: ReprocIn, user: dict = Depends(require("forensics.write"))):
    if body.reprocessing_status not in ("none", "encrypted", "locked", "queued", "in_progress", "unlocked", "failed"):
        bad("Unknown reprocessing status")
    with db.tx() as cur:
        _exhibit_visible(cur, user, exhibit_id=exhibit_id)
        cur.execute("UPDATE exhibits SET reprocessing_status = %s WHERE id = %s", (body.reprocessing_status, exhibit_id))
        audit(cur, user, "exhibit.reprocessing", "exhibit", exhibit_id, status=body.reprocessing_status)
    return {"ok": True}


# ======================================================================= Chain of custody
COC_SQL = """
SELECT v.id, v.exhibit_id, v.event_at, v.prev_row_hash, v.row_hash, v.recomputed_hash, v.link_ok, v.hash_ok,
       c.action, c.location, c.notes, c.releasing_pin_ok, c.receiving_pin_ok,
       f.full_name AS from_name, f.badge_number AS from_badge,
       t.full_name AS to_name, t.badge_number AS to_badge,
       r.full_name AS recorded_by_name, r.badge_number AS recorded_by_badge
FROM coc_verification v JOIN chain_of_custody c ON c.id = v.id
LEFT JOIN users f ON f.id = c.from_user_id LEFT JOIN users t ON t.id = c.to_user_id
JOIN users r ON r.id = c.recorded_by
"""


@router.get("/exhibits/{exhibit_id}/custody")
def custody_timeline(exhibit_id: str, user: dict = Depends(require("custody.read"))):
    with db.tx() as cur:
        ex = _exhibit_visible(cur, user, exhibit_id=exhibit_id)
        cur.execute(COC_SQL + " WHERE v.exhibit_id = %s ORDER BY v.id", (exhibit_id,))
        events = cur.fetchall()
    verified = all(e["link_ok"] and e["hash_ok"] for e in events)
    ex["has_photo"] = bool(ex.pop("intake_photo_uri", None))
    return {"exhibit": ex, "events": events, "verified": verified,
            "broken_rows": [e["id"] for e in events if not (e["link_ok"] and e["hash_ok"])]}


class CustodyIn(BaseModel):
    action: str = "transfer"           # transfer | check_in | release | vault_audit
    to_user_id: str | None = None
    releasing_pin: str | None = None
    receiving_pin: str | None = None
    location: str = ""
    notes: str = ""
    scanned_code: str | None = None    # simulated barcode scan — must match exhibit number


@router.post("/exhibits/{exhibit_id}/custody", status_code=201)
def custody_event(exhibit_id: str, body: CustodyIn, user: dict = Depends(require("custody.write"))):
    try:
        with db.tx() as cur:
            ex = _exhibit_visible(cur, user, exhibit_id=exhibit_id)
            if body.scanned_code is not None and body.scanned_code.strip().upper() != ex["exhibit_number"].upper():
                bad(f"Scanned code '{body.scanned_code}' does not match exhibit {ex['exhibit_number']}", "SCAN_MISMATCH")
            if ex["status"] == "released":
                bad("Exhibit has been released from lab custody")
            holder = ex["current_holder_id"]

            if body.action == "vault_audit":
                if not has(user, "exhibits.write"):
                    forbid(user, "perform vault audits")
                cur.execute("""INSERT INTO chain_of_custody (exhibit_id, action, from_user_id, to_user_id, location, notes,
                                      releasing_pin_ok, receiving_pin_ok, recorded_by)
                               VALUES (%s,'vault_audit',%s,%s,%s,%s,false,false,%s) RETURNING id, row_hash""",
                            (exhibit_id, holder, holder, body.location or " / ".join(
                                x for x in [ex["vault"], ex["rack"], ex["shelf"], ex["locker"]] if x),
                             body.notes or "Presence verified during vault audit", user["id"]))
                row = cur.fetchone()
                audit(cur, user, "custody.vault_audit", "exhibit", exhibit_id, coc_id=row["id"])
                return row

            if body.action not in ("transfer", "check_in", "release"):
                bad("Unknown custody action")
            # Only a party to the handoff (or the Lab Manager / Custodian) may record it
            if user["role"] not in ("LAB_MANAGER", "CUSTODIAN") and str(user["id"]) not in (str(holder), body.to_user_id):
                forbid(user, "record a handoff you are not a party to")
            if not _check_pin(cur, holder, body.releasing_pin):
                bad("Releasing party PIN verification failed", "PIN_FAILED")

            if body.action == "release":
                to_id, receiving_ok, new_status = None, False, "released"
                if not has(user, "exhibits.write"):
                    forbid(user, "release exhibits from lab custody")
                if len(body.notes.strip()) < 5:
                    bad("Record who the exhibit was released to (name, agency, authority) in notes")
            else:
                if body.action == "check_in":
                    cur.execute("SELECT id FROM users WHERE role = 'CUSTODIAN' AND active ORDER BY badge_number LIMIT 1")
                    to_id = body.to_user_id or str(cur.fetchone()["id"])
                else:
                    to_id = body.to_user_id
                if not to_id:
                    bad("Select the receiving party")
                if str(to_id) == str(holder):
                    bad("Receiving party already holds this exhibit")
                if not _check_pin(cur, to_id, body.receiving_pin):
                    bad("Receiving party PIN verification failed", "PIN_FAILED")
                receiving_ok = True
                cur.execute("SELECT role::text AS role FROM users WHERE id = %s", (to_id,))
                to_role = cur.fetchone()["role"]
                if to_role in ("AUDITOR", "REVIEWER"):
                    bad(f"Role {to_role} cannot take physical custody of exhibits")
                new_status = "in_vault" if to_role == "CUSTODIAN" else "checked_out"

            location = body.location or ("Vault" if new_status == "in_vault" else "Examination lab")
            if new_status == "in_vault":
                location = body.location or " / ".join(x for x in [ex["vault"], ex["rack"], ex["shelf"], ex["locker"]] if x)
            action = "check_out" if (body.action == "transfer" and ex["status"] == "in_vault" and new_status == "checked_out") \
                else ("check_in" if new_status == "in_vault" else body.action)
            cur.execute("""INSERT INTO chain_of_custody (exhibit_id, action, from_user_id, to_user_id, location, notes,
                                  releasing_pin_ok, receiving_pin_ok, recorded_by)
                           VALUES (%s,%s,%s,%s,%s,%s,true,%s,%s) RETURNING id, prev_row_hash, row_hash, event_at""",
                        (exhibit_id, action, holder, to_id, location, body.notes, receiving_ok, user["id"]))
            row = cur.fetchone()
            cur.execute("UPDATE exhibits SET current_holder_id = %s, status = %s WHERE id = %s",
                        (to_id if new_status != "released" else None, new_status, exhibit_id))
            audit(cur, user, f"custody.{action}", "exhibit", exhibit_id, coc_id=row["id"], to_user=to_id,
                  row_hash=row["row_hash"])
    except HTTPException as exc:
        if exc.status_code != 403:
            log_block(user, f"custody.{body.action}", exc, exhibit_id=exhibit_id)
        raise
    return row


class AuditBatchIn(BaseModel):
    codes: list[str]
    location_note: str = ""


@router.post("/custody/vault-audit")
def batch_vault_audit(body: AuditBatchIn, user: dict = Depends(require("exhibits.write"))):
    found, missing = [], []
    for code in dict.fromkeys(c.strip().upper() for c in body.codes if c.strip()):
        with db.tx() as cur:
            cur.execute("SELECT id, exhibit_number, current_holder_id, vault, rack, shelf, locker, status "
                        "FROM exhibits WHERE upper(exhibit_number) = %s", (code,))
            ex = cur.fetchone()
            if not ex or ex["status"] == "released":
                missing.append(code)
                continue
            loc = " / ".join(x for x in [ex["vault"], ex["rack"], ex["shelf"], ex["locker"]] if x)
            cur.execute("""INSERT INTO chain_of_custody (exhibit_id, action, from_user_id, to_user_id, location, notes, recorded_by,
                                  prev_row_hash, row_hash)
                           VALUES (%s,'vault_audit',%s,%s,%s,%s,%s,'','') RETURNING id""",
                        (ex["id"], ex["current_holder_id"], ex["current_holder_id"], loc,
                         f"Batch vault audit scan. {body.location_note}".strip(), user["id"]))
            found.append({"exhibit_number": ex["exhibit_number"], "location": loc, "status": ex["status"]})
    with db.tx() as cur:
        cur.execute("SELECT exhibit_number FROM exhibits WHERE status = 'in_vault' AND NOT (upper(exhibit_number) = ANY(%s))",
                    ([f["exhibit_number"].upper() for f in found],))
        not_scanned = [r["exhibit_number"] for r in cur.fetchall()]
        audit(cur, user, "custody.batch_vault_audit", found=len(found), missing=missing, not_scanned=len(not_scanned))
    return {"found": found, "unknown_codes": missing, "in_vault_not_scanned": not_scanned}


@router.post("/custody/verify-all")
def verify_all(user: dict = Depends(require("custody.verify", "audit.read"))):
    with db.tx() as cur:
        cur.execute("""SELECT v.exhibit_id, e.exhibit_number, count(*) AS rows,
                              bool_and(v.link_ok AND v.hash_ok) AS verified,
                              array_agg(v.id ORDER BY v.id) FILTER (WHERE NOT (v.link_ok AND v.hash_ok)) AS broken_rows
                       FROM coc_verification v JOIN exhibits e ON e.id = v.exhibit_id
                       GROUP BY v.exhibit_id, e.exhibit_number ORDER BY e.exhibit_number""")
        rows = cur.fetchall()
        total = sum(r["rows"] for r in rows)
        bad_ex = [r for r in rows if not r["verified"]]
        audit(cur, user, "custody.verify_all", outcome="success" if not bad_ex else "tamper_detected",
              exhibits=len(rows), rows=total, failed=[r["exhibit_number"] for r in bad_ex])
    return {"verified": not bad_ex, "exhibits_checked": len(rows), "rows_checked": total, "results": rows}


@router.get("/exhibits/{exhibit_id}/custody.pdf")
def custody_pdf(exhibit_id: str, user: dict = Depends(require("custody.read"))):
    data = custody_timeline(exhibit_id, user)
    pdf = coc_pdf(data["exhibit"], data["events"], data["verified"], user, settings.TEST_MODE)
    with db.tx() as cur:
        audit(cur, user, "custody.export_pdf", "exhibit", exhibit_id, events=len(data["events"]), verified=data["verified"])
    fn = f"CoC_{data['exhibit']['exhibit_number']}.pdf"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fn}"'})
