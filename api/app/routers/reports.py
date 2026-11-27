"""Report generation — every logged-in officer can generate reports, scoped by RBAC.

  GET /api/reports/catalog                  → which reports/sections this user may generate
  GET /api/reports/case/{id}.pdf?sections=  → Case Report (standard template, selectable sections)
  GET /api/reports/activity.pdf?date_from=&date_to=&user_id=
                                            → Officer Activity Report (own; manager/auditor any officer)
  GET /api/reports/lab.pdf                  → Lab Management Summary (manager / auditor)
  GET /api/reports/history                  → reports this user (or, for managers/auditors, anyone) generated
"""
import io
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .. import branding, db
from ..rbac import ROLE_LABELS
from ..security import audit, current_user, forbid, has
from .common import bad, ensure_case_visible, group_of, not_found

router = APIRouter(prefix="/api/reports", tags=["reports"])

ALL_SECTIONS = ["summary", "officers", "entities", "exhibits", "custody", "worklogs", "files", "quality"]
FINDINGS_SECTIONS = {"worklogs", "files", "quality"}           # need worklog.read (findings)
SECTION_LABELS = {
    "summary": "Case summary", "officers": "Assigned officers & history", "entities": "Linked entities",
    "exhibits": "Exhibit register", "custody": "Chain-of-custody integrity", "worklogs": "Work log & examination notes",
    "files": "Evidence files & hashes", "quality": "Peer review & nonconforming work",
}

# ---------------------------------------------------------------- styles / helpers
_ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=_ss["Title"], fontSize=17, leading=21, textColor=branding.NAVY, alignment=0, spaceAfter=1)
H2 = ParagraphStyle("h2", parent=_ss["Heading2"], fontSize=11.5, leading=14, textColor=branding.NAVY, spaceBefore=8, spaceAfter=4, keepWithNext=1)
BODY = ParagraphStyle("b", parent=_ss["Normal"], fontSize=9, leading=12)
SMALL = ParagraphStyle("s", parent=_ss["Normal"], fontSize=7.8, leading=9.6)
MONO = ParagraphStyle("m", parent=SMALL, fontName="Courier", fontSize=6.6, leading=8)
MUTED = ParagraphStyle("mu", parent=SMALL, textColor=branding.MUTED)


def _ts(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return str(v)


def _p(text, style=SMALL):
    return Paragraph("" if text is None else str(text).replace("&", "&amp;").replace("<", "&lt;"), style)


def _table(head, rows, widths, zebra=True):
    data = [[_p(h, ParagraphStyle("th", parent=SMALL, fontName="Helvetica-Bold", textColor=colors.white)) for h in head]]
    data += [[c if hasattr(c, "wrap") else _p(c) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [("BACKGROUND", (0, 0), (-1, 0), branding.NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if zebra:
        style.append(("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]))
    t.setStyle(TableStyle(style))
    return t


def _kv(pairs, widths=(38 * mm, 52 * mm, 38 * mm, 54 * mm)):
    rows, it = [], list(pairs)
    for i in range(0, len(it), 2):
        a = it[i]
        b = it[i + 1] if i + 1 < len(it) else ("", "")
        rows.append([_p(a[0], ParagraphStyle("k", parent=SMALL, fontName="Helvetica-Bold")), _p(a[1]),
                     _p(b[0], ParagraphStyle("k2", parent=SMALL, fontName="Helvetica-Bold")), _p(b[1])])
    t = Table(rows, colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                           ("BACKGROUND", (0, 0), (0, -1), branding.GREY), ("BACKGROUND", (2, 0), (2, -1), branding.GREY),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def _banner(text, ok=True):
    t = Table([[Paragraph(f"<b>{text}</b>", BODY)]], colWidths=[182 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#dcfce7" if ok else "#fee2e2")),
                           ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#16a34a" if ok else "#dc2626")),
                           ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


def _doc(buf, title):
    return SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=30 * mm,
                             bottomMargin=18 * mm, title=title, author=branding.settings.BRAND_SHORT)


def _prepared_by(user, ref):
    return _kv([("Prepared by", f"{user['full_name']} ({user['badge_number']})"), ("Role", ROLE_LABELS[user["role"]]),
                ("Generated (UTC)", _ts(datetime.now(timezone.utc))), ("Report reference", ref)])


def _signatures(left="Prepared by", right="Verified by (Lab Manager)"):
    t = Table([[f"{left}: ______________________________", f"{right}: ______________________________"],
               ["Date: ________________", "Date: ________________"]], colWidths=[91 * mm, 91 * mm])
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 8.5), ("TOPPADDING", (0, 0), (-1, -1), 8)]))
    return KeepTogether([Spacer(1, 8 * mm), t])


def _pdf_response(pdf: bytes, filename: str) -> Response:
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


# ---------------------------------------------------------------- catalog
@router.get("/catalog")
def catalog(user: dict = Depends(current_user)):
    findings = has(user, "worklog.read")
    return {
        "case": {"allowed": has(user, "cases.read_all", "cases.read_basic", "cases.read_assigned", "cases.read_review"),
                 "sections": [{"key": k, "label": SECTION_LABELS[k], "allowed": findings or k not in FINDINGS_SECTIONS}
                              for k in ALL_SECTIONS]},
        "activity": {"allowed": True, "any_officer": has(user, "command.read", "audit.read")},
        "lab": {"allowed": has(user, "command.read", "analytics.read")},
        "custody": {"allowed": has(user, "custody.read")},
    }


# ---------------------------------------------------------------- case report
@router.get("/case/{case_id}.pdf")
def case_report(case_id: str, sections: str = Query(default=",".join(ALL_SECTIONS)), user: dict = Depends(current_user)):
    if not has(user, "cases.read_all", "cases.read_basic", "cases.read_assigned", "cases.read_review"):
        forbid(user, "generate case reports")
    wanted = [s for s in sections.split(",") if s in ALL_SECTIONS] or ["summary"]
    findings_ok = has(user, "worklog.read")
    restricted = [s for s in wanted if s in FINDINGS_SECTIONS and not findings_ok]
    wanted = [s for s in wanted if s not in restricted]

    with db.tx() as cur:
        ensure_case_visible(cur, user, case_id)
        cur.execute("""SELECT c.*, c.status::text AS status, c.discipline::text AS discipline, u.full_name AS created_by_name,
                              u.badge_number AS created_by_badge
                       FROM cases c JOIN users u ON u.id = c.created_by WHERE c.id = %s""", (case_id,))
        c = cur.fetchone()
        cur.execute("""SELECT a.*, u.full_name, u.badge_number, u.role::text AS role, ab.full_name AS by_name
                       FROM case_assignments a JOIN users u ON u.id = a.user_id JOIN users ab ON ab.id = a.assigned_by
                       WHERE a.case_id = %s ORDER BY a.assigned_at, a.id""", (case_id,))
        assignments = cur.fetchall()
        cur.execute("SELECT entity_type, value, notes FROM case_entities WHERE case_id = %s ORDER BY created_at", (case_id,))
        entities = cur.fetchall()
        cur.execute("""SELECT e.id, e.exhibit_number, e.category, e.make, e.model, e.serial_imei, e.tamper_seal_no, e.seal_intact,
                              e.status, e.vault, e.rack, e.shelf, e.locker, e.reprocessing_status,
                              (SELECT count(*) FROM coc_verification v WHERE v.exhibit_id = e.id) AS coc_rows,
                              (SELECT coalesce(bool_and(v.link_ok AND v.hash_ok), true) FROM coc_verification v WHERE v.exhibit_id = e.id) AS coc_ok,
                              (SELECT v.row_hash FROM coc_verification v WHERE v.exhibit_id = e.id ORDER BY v.id DESC LIMIT 1) AS head_hash
                       FROM exhibits e WHERE e.case_id = %s ORDER BY e.exhibit_number""", (case_id,))
        exhibits = cur.fetchall()
        logs = files = reviews = ncw = []
        if "worklogs" in wanted or "summary" in wanted:
            cur.execute("""SELECT w.created_at, w.badge_number, u.full_name, w.entry_type, w.hours, w.notes, e.exhibit_number,
                                  q.asset_tag FROM officer_work_logs w JOIN users u ON u.id = w.user_id
                           LEFT JOIN exhibits e ON e.id = w.exhibit_id LEFT JOIN lab_equipment q ON q.id = w.equipment_id
                           WHERE w.case_id = %s ORDER BY w.created_at""", (case_id,))
            logs = cur.fetchall() if findings_ok else []
        if "files" in wanted:
            cur.execute("""SELECT f.filename, f.size_bytes, f.sha256, f.md5, f.uploaded_at, u.badge_number, e.exhibit_number
                           FROM evidence_files f JOIN users u ON u.id = f.uploaded_by LEFT JOIN exhibits e ON e.id = f.exhibit_id
                           WHERE f.case_id = %s ORDER BY f.uploaded_at""", (case_id,))
            files = cur.fetchall()
        if "quality" in wanted:
            cur.execute("""SELECT p.stage, p.decision, p.comments, p.decided_at, u.full_name, u.badge_number
                           FROM peer_reviews p JOIN users u ON u.id = p.reviewer_id WHERE p.case_id = %s ORDER BY p.assigned_at""",
                        (case_id,))
            reviews = cur.fetchall()
            cur.execute("""SELECT n.title, n.clause, n.severity, n.status, n.raised_at, n.resolution, n.resolved_at
                           FROM nonconforming_work n WHERE n.case_id = %s ORDER BY n.raised_at""", (case_id,))
            ncw = cur.fetchall()

    ref = branding.reference("CASE", user["badge_number"])
    kind = "Case Examination Report" if findings_ok else "Case Status Report"
    buf = io.BytesIO()
    doc = _doc(buf, f"{kind} {c['case_number']}")
    lead = next((a for a in assignments if a["assignment"] == "lead" and not a["ended_at"]), None)
    story = [Paragraph(f"{kind} — {c['case_number']}", H1), _p(c["title"], BODY), Spacer(1, 3 * mm), _prepared_by(user, ref)]
    if restricted:
        story += [Spacer(1, 2 * mm), _p(f"Sections omitted (restricted for {ROLE_LABELS[user['role']]}): "
                                        + ", ".join(SECTION_LABELS[s] for s in restricted), MUTED)]

    if "summary" in wanted:
        hours = sum(float(l["hours"]) for l in logs)
        story += [Paragraph("1. Case summary", H2), _kv([
            ("Case number", c["case_number"]), ("Status", f"{c['status']} ({group_of(c['status'])})"),
            ("Discipline", c["discipline"]), ("Priority", c["priority"]),
            ("Requesting agency", c["requesting_agency"] or "—"), ("Offence", c["offence"] or "—"),
            ("Opened (UTC)", _ts(c["created_at"])), ("Closed (UTC)", _ts(c["closed_at"])),
            ("Lead officer", f"{lead['full_name']} ({lead['badge_number']})" if lead else "Unassigned"),
            ("Opened by", f"{c['created_by_name']} ({c['created_by_badge']})"),
            ("Exhibits", str(len(exhibits))),
            ("Officer hours logged", f"{hours:.2f} h" if findings_ok else "restricted"),
        ])]
        if c["description"]:
            story += [Spacer(1, 2 * mm), _p(c["description"], BODY)]

    if "officers" in wanted:
        story += [Paragraph("2. Assigned officers & assignment history", H2), _table(
            ["Officer", "Badge", "Role on case", "Assigned (UTC)", "Reason", "Ended"],
            [[a["full_name"], a["badge_number"], a["assignment"].title(), _ts(a["assigned_at"]), a["reason"] or "—",
              f"{_ts(a['ended_at'])} — {a['end_reason']}" if a["ended_at"] else "Active"] for a in assignments],
            [32 * mm, 18 * mm, 20 * mm, 28 * mm, 42 * mm, 42 * mm])]

    if "entities" in wanted:
        story += [Paragraph("3. Linked entities", H2),
                  _table(["Type", "Value", "Notes"], [[e["entity_type"].replace("_", " ").title(), e["value"], e["notes"] or ""] for e in entities],
                         [32 * mm, 80 * mm, 70 * mm]) if entities else _p("No linked entities.", MUTED)]

    if "exhibits" in wanted:
        story += [Paragraph("4. Exhibit register", H2),
                  _table(["Exhibit #", "Device", "Serial / IMEI", "Seal", "Location", "Status"],
                         [[x["exhibit_number"], f"{x['category']} — {x['make']} {x['model']}", x["serial_imei"],
                           f"{x['tamper_seal_no']} ({'intact' if x['seal_intact'] else 'BROKEN'})",
                           " / ".join(v for v in [x["vault"], x["rack"], x["shelf"], x["locker"]] if v),
                           x["status"].replace("_", " ") + ("" if x["reprocessing_status"] == "none" else f" · {x['reprocessing_status']}")]
                          for x in exhibits], [30 * mm, 38 * mm, 34 * mm, 26 * mm, 34 * mm, 20 * mm])
                  if exhibits else _p("No exhibits registered.", MUTED)]

    if "custody" in wanted:
        all_ok = all(x["coc_ok"] for x in exhibits)
        story += [Paragraph("5. Chain-of-custody integrity", H2),
                  _banner("All exhibit custody chains verified (SHA-256 recomputed, every link intact)." if all_ok
                          else "TAMPER DETECTED on one or more exhibit custody chains — see table.", all_ok), Spacer(1, 2 * mm),
                  _table(["Exhibit #", "Rows", "Result", "Current chain head (SHA-256)"],
                         [[x["exhibit_number"], str(x["coc_rows"]), "Verified" if x["coc_ok"] else "TAMPERED",
                           _p(x["head_hash"] or "—", MONO)] for x in exhibits], [32 * mm, 14 * mm, 22 * mm, 114 * mm])
                  if exhibits else _p("No custody records.", MUTED),
                  _p("Full per-event custody records are available as separate Chain of Custody exports per exhibit.", MUTED)]

    if "worklogs" in wanted:
        by_officer = defaultdict(float)
        for l in logs:
            by_officer[f"{l['full_name']} ({l['badge_number']})"] += float(l["hours"])
        story += [Paragraph("6. Work log & examination notes", H2)]
        if logs:
            story += [_p("Hours by officer: " + "; ".join(f"{k}: {v:.2f} h" for k, v in by_officer.items()), ParagraphStyle("kw", parent=BODY, keepWithNext=1)),
                      _table(["UTC", "Badge", "Type", "Hours", "Notes"],
                             [[_ts(l["created_at"]), l["badge_number"], l["entry_type"].replace("_", " "), f"{float(l['hours']):.2f}",
                               (l["notes"] or "") + (f" [exhibit {l['exhibit_number']}]" if l["exhibit_number"] else "")
                               + (f" [tool {l['asset_tag']}]" if l["asset_tag"] else "")] for l in logs],
                             [28 * mm, 18 * mm, 22 * mm, 14 * mm, 100 * mm])]
        else:
            story.append(_p("No work logged.", MUTED))

    if "files" in wanted:
        story += [Paragraph("7. Evidence files & integrity hashes", H2),
                  _table(["File", "Size", "Exhibit", "Uploaded", "SHA-256 / MD5"],
                         [[f["filename"], f"{f['size_bytes']:,} B", f["exhibit_number"] or "—", f"{_ts(f['uploaded_at'])} {f['badge_number']}",
                           Paragraph(f"{f['sha256']}<br/>{f['md5']}", MONO)] for f in files],
                         [34 * mm, 16 * mm, 24 * mm, 30 * mm, 78 * mm]) if files else _p("No evidence files stored.", MUTED)]

    if "quality" in wanted:
        story += [Paragraph("8. Peer review & nonconforming work (ISO/IEC 17025)", H2),
                  _table(["Stage", "Reviewer", "Decision", "Decided (UTC)", "Comments"],
                         [[r["stage"].title(), f"{r['full_name']} ({r['badge_number']})", r["decision"].upper(), _ts(r["decided_at"]),
                           r["comments"] or ""] for r in reviews], [26 * mm, 40 * mm, 22 * mm, 30 * mm, 64 * mm])
                  if reviews else _p("No peer reviews recorded.", MUTED), Spacer(1, 2 * mm),
                  _table(["NCW", "Clause", "Severity", "Status", "Resolution"],
                         [[n["title"], n["clause"], n["severity"], n["status"].upper(), n["resolution"] or "—"] for n in ncw],
                         [50 * mm, 16 * mm, 18 * mm, 18 * mm, 80 * mm]) if ncw else _p("No nonconforming work recorded.", MUTED)]

    story.append(_signatures())
    branding.build(doc, story, kind, ref)
    with db.tx() as cur:
        audit(cur, user, "report.case", "case", case_id, reference=ref, sections=wanted, omitted=restricted,
              case_number=c["case_number"])
    return _pdf_response(buf.getvalue(), f"{ref}_{c['case_number']}.pdf")


# ---------------------------------------------------------------- officer activity report
@router.get("/activity.pdf")
def activity_report(date_from: date | None = None, date_to: date | None = None, user_id: str | None = None,
                    user: dict = Depends(current_user)):
    date_to = date_to or datetime.now(timezone.utc).date()
    date_from = date_from or (date_to - timedelta(days=30))
    if date_from > date_to:
        bad("date_from must be on or before date_to")
    target_id = user_id or str(user["id"])
    if target_id != str(user["id"]) and not has(user, "command.read", "audit.read"):
        forbid(user, "generate activity reports for other officers")
    start = datetime.combine(date_from, datetime.min.time(), tzinfo=timezone.utc)
    end = datetime.combine(date_to + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)

    with db.tx() as cur:
        cur.execute("SELECT id, full_name, badge_number, role::text AS role, email FROM users WHERE id = %s", (target_id,))
        officer = cur.fetchone() or not_found("Officer")
        cur.execute("""SELECT c.case_number, c.title, c.status::text AS status, a.assignment, a.assigned_at
                       FROM case_assignments a JOIN cases c ON c.id = a.case_id
                       WHERE a.user_id = %s AND a.ended_at IS NULL ORDER BY c.case_number""", (target_id,))
        assigned = cur.fetchall()
        cur.execute("""SELECT w.created_at, c.case_number, w.entry_type, w.hours, w.notes
                       FROM officer_work_logs w JOIN cases c ON c.id = w.case_id
                       WHERE w.user_id = %s AND w.created_at >= %s AND w.created_at < %s ORDER BY w.created_at""",
                    (target_id, start, end))
        logs = cur.fetchall()
        cur.execute("""SELECT x.event_at, e.exhibit_number, x.action, f.badge_number AS from_badge, t.badge_number AS to_badge
                       FROM chain_of_custody x JOIN exhibits e ON e.id = x.exhibit_id
                       LEFT JOIN users f ON f.id = x.from_user_id LEFT JOIN users t ON t.id = x.to_user_id
                       WHERE (x.from_user_id = %s OR x.to_user_id = %s OR x.recorded_by = %s)
                         AND x.event_at >= %s AND x.event_at < %s ORDER BY x.event_at""",
                    (target_id, target_id, target_id, start, end))
        custody = cur.fetchall()
        cur.execute("""SELECT c.name, c.discipline::text AS discipline, c.expires_on, c.expires_on >= current_date AS valid
                       FROM certifications c WHERE c.user_id = %s ORDER BY c.discipline""", (target_id,))
        certs = cur.fetchall()
        cur.execute("""SELECT count(*) FILTER (WHERE outcome = 'success') AS ok,
                              count(*) FILTER (WHERE outcome IN ('blocked','denied')) AS blocked
                       FROM audit_log WHERE user_id = %s AND at >= %s AND at < %s""", (target_id, start, end))
        acts = cur.fetchone()

    ref = branding.reference("ACT", user["badge_number"])
    buf = io.BytesIO()
    doc = _doc(buf, f"Officer Activity Report {officer['badge_number']}")
    total = sum(float(l["hours"]) for l in logs)
    by_case, by_type = defaultdict(float), defaultdict(float)
    for l in logs:
        by_case[l["case_number"]] += float(l["hours"])
        by_type[l["entry_type"].replace("_", " ")] += float(l["hours"])
    story = [Paragraph(f"Officer Activity Report — {officer['full_name']}", H1),
             _p(f"{ROLE_LABELS[officer['role']]} · Badge {officer['badge_number']} · Period {date_from} to {date_to} (UTC)", BODY),
             Spacer(1, 3 * mm), _prepared_by(user, ref),
             Paragraph("1. Summary", H2),
             _kv([("Hours logged", f"{total:.2f} h"), ("Work-log entries", str(len(logs))),
                  ("Cases worked", str(len(by_case))), ("Active assignments", str(len(assigned))),
                  ("Custody events", str(len(custody))), ("Audited actions (blocked)", f"{acts['ok']} ({acts['blocked']})")])]
    if by_case:
        story += [Spacer(1, 2 * mm), _table(["Case", "Hours"], [[k, f"{v:.2f}"] for k, v in sorted(by_case.items())], [60 * mm, 30 * mm]),
                  Spacer(1, 2 * mm), _table(["Entry type", "Hours"], [[k, f"{v:.2f}"] for k, v in sorted(by_type.items())], [60 * mm, 30 * mm])]
    story += [Paragraph("2. Active case assignments", H2),
              _table(["Case", "Title", "Status", "Role", "Since (UTC)"],
                     [[a["case_number"], a["title"], a["status"], a["assignment"].title(), _ts(a["assigned_at"])] for a in assigned],
                     [30 * mm, 70 * mm, 28 * mm, 20 * mm, 34 * mm]) if assigned else _p("No active assignments.", MUTED),
              Paragraph("3. Work log entries in period", H2),
              _table(["UTC", "Case", "Type", "Hours", "Notes"],
                     [[_ts(l["created_at"]), l["case_number"], l["entry_type"].replace("_", " "), f"{float(l['hours']):.2f}", l["notes"]] for l in logs],
                     [28 * mm, 28 * mm, 22 * mm, 14 * mm, 90 * mm]) if logs else _p("No work logged in this period.", MUTED),
              Paragraph("4. Chain-of-custody events", H2),
              _table(["UTC", "Exhibit", "Action", "From", "To"],
                     [[_ts(x["event_at"]), x["exhibit_number"], x["action"].replace("_", " "), x["from_badge"] or "—", x["to_badge"] or "—"] for x in custody],
                     [30 * mm, 46 * mm, 30 * mm, 38 * mm, 38 * mm]) if custody else _p("No custody events in this period.", MUTED)]
    if certs:
        story += [Paragraph("5. Competence (ISO/IEC 17025 Clause 6.2)", H2),
                  _table(["Discipline", "Certification", "Expires", "Status"],
                         [[c["discipline"], c["name"], str(c["expires_on"]), "VALID" if c["valid"] else "EXPIRED"] for c in certs],
                         [26 * mm, 100 * mm, 26 * mm, 30 * mm])]
    story.append(_signatures("Officer", "Supervisor"))
    branding.build(doc, story, "Officer Activity Report", ref)
    with db.tx() as cur:
        audit(cur, user, "report.activity", "user", target_id, reference=ref, date_from=date_from, date_to=date_to)
    return _pdf_response(buf.getvalue(), f"{ref}_{officer['badge_number']}.pdf")


# ---------------------------------------------------------------- lab management summary
@router.get("/lab.pdf")
def lab_report(user: dict = Depends(current_user)):
    if not has(user, "command.read", "analytics.read"):
        forbid(user, "generate the lab management summary")
    with db.tx() as cur:
        cur.execute("SELECT status::text AS status, count(*)::int AS n FROM cases GROUP BY status")
        by_status = {r["status"]: r["n"] for r in cur.fetchall()}
        cur.execute("""SELECT u.full_name, u.badge_number, u.role::text AS role,
                              count(DISTINCT a.case_id) FILTER (WHERE a.ended_at IS NULL) AS active,
                              (SELECT coalesce(sum(w.hours),0) FROM officer_work_logs w WHERE w.user_id = u.id
                                 AND w.created_at > now() - interval '30 days') AS hours30,
                              (SELECT max(w.created_at) FROM officer_work_logs w WHERE w.user_id = u.id) AS last_log
                       FROM users u LEFT JOIN case_assignments a ON a.user_id = u.id
                       WHERE u.role IN ('DES','DEFR') GROUP BY u.id ORDER BY u.badge_number""")
        roster = cur.fetchall()
        cur.execute("""SELECT c.case_number, c.title, c.status::text AS status,
                              (SELECT max(w.created_at) FROM officer_work_logs w WHERE w.case_id = c.id) AS last_log
                       FROM cases c WHERE c.status IN ('In Examination','Peer Review')
                         AND coalesce((SELECT max(w.created_at) FROM officer_work_logs w WHERE w.case_id = c.id), c.created_at)
                             < now() - interval '5 days' ORDER BY c.case_number""")
        stale = cur.fetchall()
        cur.execute("SELECT asset_tag, name, calibration_due, calibration_due - current_date AS days FROM lab_equipment ORDER BY calibration_due")
        equipment = cur.fetchall()
        cur.execute("""SELECT u.full_name, u.badge_number, c.discipline::text AS discipline, c.expires_on,
                              c.expires_on - current_date AS days FROM certifications c JOIN users u ON u.id = c.user_id
                       WHERE c.expires_on < current_date + 90 ORDER BY c.expires_on""")
        certs = cur.fetchall()
        cur.execute("""SELECT n.title, c.case_number, n.severity, n.raised_at FROM nonconforming_work n JOIN cases c ON c.id = n.case_id
                       WHERE n.status = 'open' ORDER BY n.raised_at""")
        ncw = cur.fetchall()
        cur.execute("SELECT count(*) AS n FROM peer_reviews WHERE decision = 'pending'")
        pending_reviews = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n, coalesce(bool_and(link_ok AND hash_ok), true) AS ok FROM coc_verification")
        coc = cur.fetchone()
        cur.execute("""SELECT round(avg(extract(epoch FROM (closed_at - created_at)) / 86400.0)::numeric, 1) AS avg_days
                       FROM cases WHERE closed_at IS NOT NULL""")
        avg_days = cur.fetchone()["avg_days"]

    ref = branding.reference("LAB", user["badge_number"])
    buf = io.BytesIO()
    doc = _doc(buf, "Lab Management Summary")
    groups = {g: sum(by_status.get(s, 0) for s in sts) for g, sts in
              {"Pending": ("Intake", "Queued", "Pending Reprocessing"), "Ongoing": ("In Examination", "Peer Review"),
               "Finished": ("Completed", "Released")}.items()}
    story = [Paragraph("Lab Management Summary", H1), _p(f"Snapshot as at {_ts(datetime.now(timezone.utc))}", BODY),
             Spacer(1, 3 * mm), _prepared_by(user, ref),
             Paragraph("1. Caseload", H2),
             _kv([("Finished", str(groups["Finished"])), ("Ongoing", str(groups["Ongoing"])), ("Pending", str(groups["Pending"])),
                  ("Pending peer reviews", str(pending_reviews)), ("Avg. turnaround", f"{avg_days} days" if avg_days else "—"),
                  ("Open NCW records", str(len(ncw)))]),
             Spacer(1, 2 * mm),
             _table(["Status", "Cases"], [[k, str(v)] for k, v in sorted(by_status.items())], [60 * mm, 30 * mm]),
             Paragraph("2. Officer workload", H2),
             _table(["Officer", "Badge", "Role", "Active cases", "Hours (30 d)", "Last work log"],
                    [[r["full_name"], r["badge_number"], r["role"], str(r["active"]), f"{float(r['hours30']):.2f}", _ts(r["last_log"])] for r in roster],
                    [40 * mm, 20 * mm, 18 * mm, 22 * mm, 24 * mm, 58 * mm]),
             Paragraph("3. Stale ongoing cases (no update > 5 days)", H2),
             _table(["Case", "Title", "Status", "Last work log"], [[s["case_number"], s["title"], s["status"], _ts(s["last_log"])] for s in stale],
                    [30 * mm, 82 * mm, 28 * mm, 42 * mm]) if stale else _p("None.", MUTED),
             Paragraph("4. Quality & compliance (ISO/IEC 17025)", H2),
             _banner(f"Chain of custody: {coc['n']} rows {'all verified' if coc['ok'] else '— TAMPER DETECTED'}", coc["ok"]),
             Spacer(1, 2 * mm),
             _table(["Asset", "Equipment", "Calibration due", "Status"],
                    [[q["asset_tag"], q["name"], str(q["calibration_due"]),
                      "EXPIRED" if q["days"] < 0 else ("Due ≤ 30 days" if q["days"] <= 30 else "OK")] for q in equipment],
                    [22 * mm, 90 * mm, 34 * mm, 36 * mm]),
             Spacer(1, 2 * mm),
             _table(["Officer", "Discipline", "Cert expires", "Status"],
                    [[f"{c['full_name']} ({c['badge_number']})", c["discipline"], str(c["expires_on"]),
                      "EXPIRED" if c["days"] < 0 else f"{c['days']} days left"] for c in certs],
                    [60 * mm, 30 * mm, 34 * mm, 58 * mm]) if certs else _p("No certifications expiring within 90 days.", MUTED),
             Spacer(1, 2 * mm),
             _table(["Open NCW", "Case", "Severity", "Raised (UTC)"], [[n["title"], n["case_number"], n["severity"], _ts(n["raised_at"])] for n in ncw],
                    [74 * mm, 34 * mm, 24 * mm, 50 * mm]) if ncw else _p("No open nonconforming work.", MUTED),
             _signatures("Prepared by", "Head of Unit")]
    branding.build(doc, story, "Lab Management Summary", ref)
    with db.tx() as cur:
        audit(cur, user, "report.lab", reference=ref)
    return _pdf_response(buf.getvalue(), f"{ref}.pdf")


# ---------------------------------------------------------------- history
@router.get("/history")
def history(user: dict = Depends(current_user)):
    everyone = has(user, "command.read", "audit.read")
    with db.tx() as cur:
        cur.execute(f"""SELECT a.id, a.at, a.action, a.badge_number, a.entity_type, a.entity_id, a.detail, u.full_name
                        FROM audit_log a LEFT JOIN users u ON u.id = a.user_id
                        WHERE (a.action LIKE 'report.%%' OR a.action = 'custody.export_pdf')
                          {'' if everyone else 'AND a.user_id = %s'}
                        ORDER BY a.id DESC LIMIT 50""", [] if everyone else [user["id"]])
        return cur.fetchall()
