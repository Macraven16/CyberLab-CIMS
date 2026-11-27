"""Court-ready Chain of Custody PDF export (ReportLab)."""
import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import branding

NAVY = colors.HexColor("#0f172a")
GREY = colors.HexColor("#e2e8f0")


def _fmt(ts) -> str:
    return ts.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if ts else "—"


def coc_pdf(exhibit: dict, events: list[dict], verified: bool, generated_by: dict, test_mode: bool) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=30 * mm, bottomMargin=18 * mm,
                            title=f"Chain of Custody {exhibit['exhibit_number']}", author=branding.settings.BRAND_SHORT)
    ref = branding.reference("COC", generated_by["badge_number"])
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=16, textColor=NAVY, alignment=0, spaceAfter=2)
    small = ParagraphStyle("s", parent=ss["Normal"], fontSize=7.5, leading=9)
    mono = ParagraphStyle("m", parent=small, fontName="Courier", fontSize=6.5, leading=8)
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=9, leading=11)
    now = datetime.now(timezone.utc)

    story = [
        Paragraph(f"Chain of Custody Record — {exhibit['exhibit_number']}", h1),
        Paragraph(f"Generated {_fmt(now)} by {generated_by['full_name']} ({generated_by['badge_number']})"
                  + f" · Reference {ref}", body),
        Spacer(1, 5 * mm),
    ]

    meta = [
        ["Exhibit #", exhibit["exhibit_number"], "Case #", exhibit["case_number"]],
        ["Category", exhibit["category"], "Make / Model", f"{exhibit['make']} {exhibit['model']}".strip() or "—"],
        ["Serial / IMEI", exhibit["serial_imei"] or "—", "Tamper seal", f"{exhibit['tamper_seal_no'] or '—'} ({'intact' if exhibit['seal_intact'] else 'BROKEN'})"],
        ["Vault location", " → ".join(x for x in [exhibit["vault"], exhibit["rack"], exhibit["shelf"], exhibit["locker"]] if x),
         "Current status", exhibit["status"]],
    ]
    t = Table(meta, colWidths=[30 * mm, 95 * mm, 30 * mm, 95 * mm])
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8.5),
        ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 8.5), ("FONT", (2, 0), (2, -1), "Helvetica-Bold", 8.5),
        ("BACKGROUND", (0, 0), (0, -1), GREY), ("BACKGROUND", (2, 0), (2, -1), GREY),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#94a3b8")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story += [t, Spacer(1, 5 * mm)]

    banner = "HASH CHAIN VERIFIED — every row's SHA-256 recomputes and links to its predecessor." if verified \
        else "TAMPER DETECTED — one or more rows fail SHA-256 recomputation or linkage. Treat this record as compromised."
    bt = Table([[Paragraph(f"<b>{banner}</b>", body)]], colWidths=[250 * mm])
    bt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#dcfce7" if verified else "#fee2e2")),
                            ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#16a34a" if verified else "#dc2626")),
                            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 5),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [bt, Spacer(1, 5 * mm)]

    head = ["#", "UTC timestamp", "Action", "Released by", "Received by", "Location", "Dual PIN",
            "Notes", "Previous row hash / Row hash (SHA-256)", "OK"]
    rows = [head]
    for i, e in enumerate(events, 1):
        rows.append([
            str(i), Paragraph(_fmt(e["event_at"]), small), e["action"].replace("_", " "),
            Paragraph(f"{e['from_name'] or '—'}<br/>{e['from_badge'] or ''}", small),
            Paragraph(f"{e['to_name'] or '—'}<br/>{e['to_badge'] or ''}", small),
            Paragraph(e["location"] or "—", small),
            f"{'Y' if e['releasing_pin_ok'] else '-'} / {'Y' if e['receiving_pin_ok'] else '-'}",
            Paragraph(e["notes"] or "", small),
            Paragraph(f"prev: {e['prev_row_hash']}<br/>row:&nbsp; {e['row_hash']}", mono),
            "OK" if e["link_ok"] and e["hash_ok"] else "FAIL",
        ])
    ct = Table(rows, colWidths=[7 * mm, 22 * mm, 17 * mm, 26 * mm, 26 * mm, 26 * mm, 14 * mm, 37 * mm, 86 * mm, 8 * mm],
               repeatRows=1)
    ct.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.5), ("FONT", (0, 1), (-1, -1), "Helvetica", 7.5),
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#94a3b8")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
    ]))
    story += [Paragraph("<b>Custody events</b>", body), Spacer(1, 2 * mm), ct, Spacer(1, 10 * mm)]

    sig = Table([["Custodian signature: ____________________________", "Date: ______________",
                  "Witness signature: ____________________________", "Date: ______________"]],
                colWidths=[80 * mm, 45 * mm, 80 * mm, 45 * mm])
    sig.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 8.5)]))
    story += [sig, Spacer(1, 4 * mm),
              Paragraph("Hash method: SHA-256 over the canonical row payload (id | exhibit | action | parties | location | notes | "
                        "PIN flags | recorder | UTC timestamp | previous row hash). Genesis rows link to 64 zeros. "
                        "Prepared in line with ISO/IEC 27037 handling guidance and ISO/IEC 17025 record-control requirements.", small)]
    branding.build(doc, story, "Chain of Custody", ref)
    return buf.getvalue()
