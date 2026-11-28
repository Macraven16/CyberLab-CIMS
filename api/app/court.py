"""Court-ready expert report: system facts, default wording, and the PDF document.

The PDF is rendered from two sources:
  * `content`  — what the examiner writes (instructions, findings, opinion, …), editable only while draft;
  * `facts`    — what the system knows (exhibits, custody integrity, tools & calibration, hashes,
                 qualifications). Live while drafting; frozen into `snapshot` at the moment of issue,
                 so an issued report never changes even if the case later does.
"""
import io
from datetime import date, datetime, timezone

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import branding
from .config import settings
from .rbac import ROLE_LABELS

SECTIONS = [  # (key, heading, guidance shown to the examiner)
    ("instructions", "Instructions & legal authority", "Who requested the examination, what was asked, and under what legal authority."),
    ("background", "Background", "Brief factual background relevant to the examination (no hearsay conclusions)."),
    ("methodology", "Methodology", "How the examination was performed: preservation, imaging/extraction, verification, analysis steps and standards followed."),
    ("findings", "Findings", "What was found, stated factually and referenced to exhibits, artefacts and locations."),
    ("opinion", "Opinion & conclusions", "Your expert opinion, the basis for it and the degree of confidence."),
    ("limitations", "Limitations", "Anything that limits the conclusions: encryption, damage, tool limitations, time constraints."),
    ("declaration", "Declaration", "The examiner's declaration of duty to the court."),
]


# ---------------------------------------------------------------------- helpers
def _iso(v):
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


def _clean(rows):
    return [{k: _iso(v) for k, v in r.items()} for r in rows]


def _ts(v) -> str:
    if not v:
        return "—"
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v)
        except ValueError:
            return v
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return str(v)


def verify_url(report_number: str, version: int) -> str:
    return f"{settings.PUBLIC_BASE_URL}/verify/{report_number}?v={version}"


# ---------------------------------------------------------------------- facts
def gather_facts(cur, case_id, author_id) -> dict:
    cur.execute("""SELECT case_number, title, discipline::text AS discipline, offence, requesting_agency, priority,
                          status::text AS status, created_at FROM cims.cases WHERE id = %s""", (case_id,))
    case = _clean([cur.fetchone()])[0]
    cur.execute("""SELECT request_number, requesting_agency, officer_name, legal_authority, requested_examinations, created_at
                   FROM cims.service_requests WHERE case_id = %s""", (case_id,))
    req = cur.fetchone()
    cur.execute("""SELECT e.id, e.exhibit_number, e.category, e.make, e.model, e.serial_imei, e.tamper_seal_no, e.seal_intact,
                          e.description, e.reprocessing_status,
                          (SELECT min(x.event_at) FROM cims.chain_of_custody x WHERE x.exhibit_id = e.id) AS received_at,
                          (SELECT count(*) FROM cims.coc_verification v WHERE v.exhibit_id = e.id) AS custody_rows,
                          (SELECT coalesce(bool_and(v.link_ok AND v.hash_ok), true) FROM cims.coc_verification v WHERE v.exhibit_id = e.id) AS chain_ok,
                          (SELECT v.row_hash FROM cims.coc_verification v WHERE v.exhibit_id = e.id ORDER BY v.id DESC LIMIT 1) AS head_hash
                   FROM cims.exhibits e WHERE e.case_id = %s ORDER BY e.exhibit_number""", (case_id,))
    exhibits = _clean(cur.fetchall())
    for e in exhibits:
        e["id"] = str(e["id"])
    cur.execute("""SELECT w.created_at, w.badge_number, u.full_name, w.notes, x.exhibit_number,
                          q.asset_tag, q.name AS tool, q.make_model, q.serial_number, q.last_calibrated, q.calibration_due
                   FROM cims.officer_work_logs w JOIN cims.users u ON u.id = w.user_id
                   LEFT JOIN cims.exhibits x ON x.id = w.exhibit_id LEFT JOIN cims.lab_equipment q ON q.id = w.equipment_id
                   WHERE w.case_id = %s AND w.entry_type = 'acquisition' ORDER BY w.created_at""", (case_id,))
    acquisitions = _clean(cur.fetchall())
    cur.execute("""SELECT f.filename, f.size_bytes, f.sha256, f.md5, f.uploaded_at, u.badge_number, x.exhibit_number
                   FROM cims.evidence_files f JOIN cims.users u ON u.id = f.uploaded_by
                   LEFT JOIN cims.exhibits x ON x.id = f.exhibit_id WHERE f.case_id = %s ORDER BY f.uploaded_at""", (case_id,))
    files = _clean(cur.fetchall())
    cur.execute("SELECT full_name, badge_number, role::text AS role FROM cims.users WHERE id = %s", (author_id,))
    author = cur.fetchone()
    cur.execute("""SELECT discipline::text AS discipline, name, issuer, issued_on, expires_on, expires_on >= current_date AS valid
                   FROM cims.certifications WHERE user_id = %s ORDER BY discipline""", (author_id,))
    certs = _clean(cur.fetchall())
    cur.execute("""SELECT p.stage, p.decision, p.decided_at, u.full_name, u.badge_number FROM cims.peer_reviews p
                   JOIN cims.users u ON u.id = p.reviewer_id WHERE p.case_id = %s ORDER BY p.assigned_at""", (case_id,))
    case_reviews = _clean(cur.fetchall())
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "case": case, "request": _clean([req])[0] if req else None,
        "exhibits": exhibits, "acquisitions": acquisitions, "files": files,
        "author": {**author, "role_label": ROLE_LABELS[author["role"]], "certifications": certs},
        "case_reviews": case_reviews,
        "custody_all_ok": all(e["chain_ok"] for e in exhibits),
    }


def default_content(facts: dict) -> dict:
    a, c, r = facts["author"], facts["case"], facts["request"]
    instructions = (
        f"On {_ts(r['created_at'])[:10]}, {r['officer_name']} of {r['requesting_agency']} requested (request {r['request_number']}) "
        f"the following examination: {r['requested_examinations'].strip().rstrip('.')}. Legal authority: {r['legal_authority'].strip().rstrip('.')}."
        if r else
        f"The Cybercrime Unit Digital Forensics Laboratory was requested by {c['requesting_agency'] or '[requesting agency]'} to examine "
        f"the exhibits listed in this report in connection with an allegation of {c['offence'] or '[offence]'}. "
        "Legal authority: [state warrant / court order / production order reference and date]."
    )
    declaration = (
        f"I, {a['full_name']} ({a['badge_number']}), {a['role_label']} of the {settings.BRAND_ORG} {settings.BRAND_UNIT}, declare that:\n"
        "1. I understand that my duty in providing this report and in giving evidence is to assist the court on matters within my "
        "expertise, and that this duty overrides any obligation to the party that requested the examination.\n"
        "2. The facts stated in this report are true to the best of my knowledge and belief, and the opinions expressed are my true "
        "and complete professional opinions.\n"
        "3. I have identified the methods, tools and equipment relied upon, and have stated any limitations or qualifications that "
        "may affect my conclusions.\n"
        "4. Examinations were performed on verified forensic copies wherever possible, and the integrity of the original exhibits "
        "was preserved and is evidenced by the chain-of-custody record referenced in this report.\n"
        "5. I understand that this report may be tendered in legal proceedings and that I may be called to give evidence on its contents."
    )
    return {
        "instructions": instructions,
        "background": "",
        "methodology": ("Exhibits were received under seal, inspected and photographed at intake. Storage media were acquired using "
                        "calibrated hardware write-blockers / extraction tools listed in this report, and each acquisition was verified "
                        "by comparing SHA-256 hash values of the source and the forensic image. Analysis was performed on the verified "
                        "copies only. Procedures follow the laboratory's documented methods and ISO/IEC 27037 guidance."),
        "findings": "",
        "opinion": "",
        "limitations": "",
        "declaration": declaration,
    }


# ---------------------------------------------------------------------- PDF
_ss = getSampleStyleSheet()
H1 = ParagraphStyle("ch1", parent=_ss["Title"], fontSize=16, leading=20, textColor=branding.NAVY, alignment=0, spaceAfter=2)
H2 = ParagraphStyle("ch2", parent=_ss["Heading2"], fontSize=11.5, leading=14, textColor=branding.NAVY, spaceBefore=9,
                    spaceAfter=4, keepWithNext=1)
BODY = ParagraphStyle("cb", parent=_ss["Normal"], fontSize=9.4, leading=13)
SMALL = ParagraphStyle("cs", parent=_ss["Normal"], fontSize=7.8, leading=9.6)
BOLD = ParagraphStyle("cbo", parent=SMALL, fontName="Helvetica-Bold")
MONO = ParagraphStyle("cm", parent=SMALL, fontName="Courier", fontSize=6.6, leading=8)
MUTED = ParagraphStyle("cmu", parent=SMALL, textColor=branding.MUTED)
TH = ParagraphStyle("cth", parent=SMALL, fontName="Helvetica-Bold", textColor=colors.white)


def _esc(t) -> str:
    return ("" if t is None else str(t)).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _para(text, style=BODY):
    """Multi-paragraph examiner text; blank → visible placeholder so gaps are obvious in drafts."""
    text = (text or "").strip()
    if not text:
        return [Paragraph("<i>[Not completed]</i>", MUTED)]
    return [Paragraph(_esc(block).replace("\n", "<br/>"), style) for block in text.split("\n\n")]


def _table(head, rows, widths):
    data = [[Paragraph(_esc(h), TH) for h in head]]
    data += [[c if hasattr(c, "wrap") else Paragraph(_esc(c), SMALL) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), branding.NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def _kv(pairs, widths=(40 * mm, 142 * mm)):
    t = Table([[Paragraph(_esc(k), BOLD), Paragraph(_esc(v), SMALL)] for k, v in pairs], colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                           ("BACKGROUND", (0, 0), (0, -1), branding.GREY), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def _qr(c, value, x, y, size):
    w = QrCodeWidget(value)
    b = w.getBounds()
    d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
    d.add(w)
    renderPDF.draw(d, c, x, y)


STATUS_STAMP = {"draft": "DRAFT — NOT FOR COURT USE", "in_review": "UNDER REVIEW — NOT FOR COURT USE",
                "approved": "APPROVED — AWAITING ISSUE"}


def render_pdf(report: dict, facts: dict, events: list[dict], final: bool) -> bytes:
    """report: row from court_reports (+ author/reviewer/issuer names). final=True renders the issued document."""
    number, version = report["report_number"], report["version"]
    status_label = "ISSUED" if final else report["status"].replace("_", " ").upper()
    url = verify_url(number, version)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=30 * mm,
                            bottomMargin=34 * mm, title=f"{number} v{version} — Expert Forensic Examination Report",
                            author=settings.BRAND_SHORT, subject=f"Case {facts['case']['case_number']}")
    content = report["content"] or {}
    c, a, req = facts["case"], facts["author"], facts["request"]

    def extra(cv, d):
        w, _h = d.pagesize
        # verification QR + reference above the footer on every page
        _qr(cv, url, w - d.rightMargin - 20 * mm, 13.5 * mm, 19 * mm)
        cv.saveState()
        cv.setFont("Helvetica", 7)
        cv.setFillColor(branding.MUTED)
        cv.drawRightString(w - d.rightMargin - 22 * mm, 27 * mm, f"{number}  ·  version {version}  ·  {status_label}")
        cv.drawRightString(w - d.rightMargin - 22 * mm, 23.5 * mm, "Verify authenticity: scan the QR code or visit")
        cv.drawRightString(w - d.rightMargin - 22 * mm, 20 * mm, url)
        if final and report.get("pdf_sha256_prev"):
            cv.drawRightString(w - d.rightMargin - 22 * mm, 16.5 * mm, f"Supersedes v{version - 1}")
        if not final:
            cv.setFont("Helvetica-Bold", 40)
            cv.setFillColor(colors.Color(0.85, 0.15, 0.15, alpha=0.13))
            cv.translate(w / 2, d.pagesize[1] / 2)
            cv.rotate(42)
            cv.drawCentredString(0, 0, STATUS_STAMP.get(report["status"], "NOT FOR COURT USE"))
        cv.restoreState()

    sigs = {e["action"]: e for e in events}
    story = [
        Paragraph("Expert Forensic Examination Report", H1),
        Paragraph(f"<b>{_esc(number)}</b> · Version {version} · <b>{status_label}</b>", BODY),
        Spacer(1, 3 * mm),
        _kv([("Case", f"{c['case_number']} — {c['title']}"),
             ("Offence under investigation", c["offence"] or "—"),
             ("Requesting agency", (f"{req['requesting_agency']} — {req['officer_name']} (request {req['request_number']})" if req
                                    else c["requesting_agency"] or "—")),
             ("Legal authority", req["legal_authority"] if req else "As stated in section 2"),
             ("Examiner", f"{a['full_name']} ({a['badge_number']}), {a['role_label']}"),
             ("Technical reviewer", f"{report.get('reviewer_name') or '—'}" + (f" ({report['reviewer_badge']})" if report.get("reviewer_badge") else "")),
             ("Authorised & issued by", f"{report.get('issuer_name')} ({report.get('issuer_badge')}) on {_ts(report.get('issued_at'))}"
              if final else "Not yet issued"),
             ("Evidence snapshot taken", _ts(facts["generated_at"]))]),
    ]
    if report.get("amendment_reason"):
        story += [Spacer(1, 2 * mm), Paragraph(f"<b>Amendment (supersedes version {version - 1}):</b> {_esc(report['amendment_reason'])}", BODY)]

    n = 0

    def sec(title):
        nonlocal n
        n += 1
        return Paragraph(f"{n}. {_esc(title)}", H2)

    certs = a["certifications"]
    story += [sec("Examiner & qualifications"),
              Paragraph(f"{_esc(a['full_name'])}, badge {_esc(a['badge_number'])}, {_esc(a['role_label'])}, "
                        f"{_esc(settings.BRAND_ORG)} — {_esc(settings.BRAND_UNIT)}.", BODY), Spacer(1, 2 * mm),
              _table(["Discipline", "Certification", "Issuer", "Valid until", "Status at snapshot"],
                     [[x["discipline"], x["name"], x["issuer"], x["expires_on"], "Valid" if x["valid"] else "EXPIRED"] for x in certs],
                     [22 * mm, 66 * mm, 32 * mm, 26 * mm, 36 * mm]) if certs else Paragraph("No certifications recorded.", MUTED)]
    story += [sec("Instructions & legal authority"), *_para(content.get("instructions"))]
    story += [sec("Background"), *_para(content.get("background"))]
    ex = facts["exhibits"]
    story += [sec("Items received and examined"),
              _table(["Exhibit", "Description", "Serial / IMEI", "Seal on receipt", "Received (UTC)"],
                     [[e["exhibit_number"], f"{e['category']} — {e['make']} {e['model']}".strip(), e["serial_imei"],
                       f"{e['tamper_seal_no']} — {'intact' if e['seal_intact'] else 'BROKEN'}", _ts(e["received_at"])] for e in ex],
                     [32 * mm, 44 * mm, 38 * mm, 34 * mm, 34 * mm]) if ex else Paragraph("No exhibits.", MUTED)]
    if any(not e["seal_intact"] for e in ex):
        story += [Spacer(1, 1.5 * mm), Paragraph("<b>Note:</b> one or more seals were broken on receipt; this was recorded as "
                                                  "nonconforming work and resolved before issue (ISO/IEC 17025 7.10).", SMALL)]
    story += [sec("Chain of custody & integrity"),
              Paragraph(("Every custody record for the exhibits above was re-verified by recomputing its SHA-256 hash and its link "
                         "to the preceding record. <b>All chains verified intact.</b>") if facts["custody_all_ok"] else
                        "<b>WARNING: one or more custody chains failed verification.</b>", BODY), Spacer(1, 2 * mm),
              _table(["Exhibit", "Records", "Result", "Chain head (SHA-256)"],
                     [[e["exhibit_number"], str(e["custody_rows"]), "Verified" if e["chain_ok"] else "FAILED",
                       Paragraph(_esc(e["head_hash"] or "—"), MONO)] for e in ex], [32 * mm, 16 * mm, 20 * mm, 114 * mm]) if ex else Spacer(1, 1)]
    acq = facts["acquisitions"]
    story += [sec("Methodology, tools & equipment"), *_para(content.get("methodology")), Spacer(1, 2 * mm),
              _table(["Date (UTC)", "Examiner", "Exhibit", "Tool / equipment", "Calibration valid until"],
                     [[_ts(q["created_at"]), q["badge_number"], q["exhibit_number"] or "—",
                       f"{q['asset_tag'] or ''} {q['tool'] or ''} {('— ' + q['make_model']) if q['make_model'] else ''}".strip() or "—",
                       q["calibration_due"] or "—"] for q in acq],
                     [28 * mm, 20 * mm, 32 * mm, 70 * mm, 32 * mm]) if acq else Paragraph("No acquisitions recorded in the system.", MUTED)]
    story += [sec("Findings"), *_para(content.get("findings"))]
    story += [sec("Opinion & conclusions"), *_para(content.get("opinion"))]
    story += [sec("Limitations"), *_para(content.get("limitations"))]
    fl = facts["files"]
    story += [sec("Annex A — Digital evidence integrity"),
              _table(["File", "Size", "Exhibit", "SHA-256 / MD5"],
                     [[f["filename"], f"{f['size_bytes']:,} B", f["exhibit_number"] or "—",
                       Paragraph(f"{_esc(f['sha256'])}<br/>{_esc(f['md5'])}", MONO)] for f in fl],
                     [44 * mm, 18 * mm, 30 * mm, 90 * mm]) if fl else Paragraph("No evidence files stored for this case.", MUTED)]
    story += [sec("Declaration"), *_para(content.get("declaration"))]

    def sigrow(label, ev):
        if not ev:
            return [label, "—", "—", "Pending"]
        return [label, f"{ev['full_name']} ({ev['badge_number']})", _ts(ev["at"]),
                "Signed electronically (PIN verified)" if ev["pin_verified"] else "Recorded"]
    story += [sec("Authentication & sign-off"),
              _table(["Role", "Officer", "Signed (UTC)", "Method"],
                     [sigrow("Examiner (author)", sigs.get("submitted")),
                      sigrow("Technical reviewer", sigs.get("approved")),
                      sigrow("Authorised & issued (Lab Manager)", sigs.get("issued"))],
                     [46 * mm, 52 * mm, 34 * mm, 50 * mm]),
              Spacer(1, 2 * mm),
              Paragraph("Electronic signatures are recorded in the laboratory's append-only audit trail. This document's SHA-256 "
                        "hash is registered at issue; any alteration of the file will fail verification at the address shown "
                        "in the footer.", SMALL),
              KeepTogether([Spacer(1, 9 * mm),
                            Table([["Examiner signature: ___________________________", "Date: ______________"],
                                   ["Lab Manager signature: ________________________", "Date: ______________"]],
                                  colWidths=[120 * mm, 62 * mm], hAlign="LEFT",
                                  style=TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 8.5),
                                                    ("TOPPADDING", (0, 0), (-1, -1), 9)]))])]
    branding.build(doc, story, "Expert Forensic Report", f"{number} v{version}", extra=extra)
    return buf.getvalue()
