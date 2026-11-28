"""Institutional branding shared by every generated PDF.

The logo is read from BRAND_LOGO_PATH (default: api/brand/logo.png). Drop the official
Ghana Police Service crest there (PNG with transparent background works best). If the file
is missing, a neutral placeholder emblem is drawn instead — the crest is never redrawn here.
"""
import os
from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas

from .config import settings

NAVY = colors.HexColor("#0b1f3a")      # GPS navy
GOLD = colors.HexColor("#c9a227")      # accent
GREY = colors.HexColor("#e2e8f0")
MUTED = colors.HexColor("#64748b")


def logo_path() -> str | None:
    candidates = [settings.BRAND_LOGO_PATH,
                  str(Path(__file__).resolve().parent.parent / "brand" / "logo.png")]
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return None


def _placeholder_emblem(c, x, y, size):
    c.saveState()
    c.setFillColor(NAVY)
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.5)
    c.circle(x + size / 2, y + size / 2, size / 2, fill=1, stroke=1)
    c.setFillColor(GOLD)
    c.setFont("Helvetica-Bold", size * 0.28)
    c.drawCentredString(x + size / 2, y + size * 0.38, "GPS")
    c.restoreState()


def draw_letterhead(c, doc, title: str, reference: str):
    """Header band + footer on every page."""
    w, h = doc.pagesize
    lm, rm = doc.leftMargin, doc.rightMargin
    c.saveState()
    # top band
    band_h = 22 * mm
    c.setFillColor(NAVY)
    c.rect(0, h - band_h, w, band_h, fill=1, stroke=0)
    c.setFillColor(GOLD)
    c.rect(0, h - band_h - 1.2 * mm, w, 1.2 * mm, fill=1, stroke=0)
    size = 16 * mm
    lx, ly = lm, h - band_h + (band_h - size) / 2
    lp = logo_path()
    if lp:
        c.drawImage(lp, lx, ly, size, size, preserveAspectRatio=True, mask="auto")
    else:
        _placeholder_emblem(c, lx, ly, size)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 12.5)
    c.drawString(lx + size + 4 * mm, h - 9.5 * mm, settings.BRAND_ORG.upper())
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#dbe4f0"))
    c.drawString(lx + size + 4 * mm, h - 14.5 * mm, settings.BRAND_UNIT)
    c.setFont("Helvetica-Bold", 9.5)
    c.setFillColor(GOLD)
    c.drawRightString(w - rm, h - 9.5 * mm, title.upper())
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#dbe4f0"))
    c.drawRightString(w - rm, h - 14.5 * mm, f"Ref: {reference}")
    # footer
    c.setStrokeColor(GREY)
    c.setLineWidth(0.6)
    c.line(lm, 12 * mm, w - rm, 12 * mm)
    c.setFont("Helvetica-Bold", 7.5)
    c.setFillColor(colors.HexColor("#b91c1c"))
    c.drawString(lm, 8 * mm, settings.BRAND_CLASSIFICATION
                 + ("  ·  LOCAL TEST MODE — SYNTHETIC DATA, NOT FOR EVIDENTIARY USE" if settings.TEST_MODE else ""))
    c.restoreState()


class NumberedCanvas(rl_canvas.Canvas):
    """Two-pass canvas so the footer can print 'Page X of Y'."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            w = self._pagesize[0]
            self.setFont("Helvetica", 7.5)
            self.setFillColor(MUTED)
            self.drawRightString(w - 14 * mm, 8 * mm, f"Page {self._pageNumber} of {total}")
            super().showPage()
        super().save()


def reference(kind: str, badge: str) -> str:
    return f"{settings.BRAND_REF_PREFIX}-{kind}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{badge}"


def build(doc, story, title: str, ref: str, extra=None):
    """extra(canvas, doc) runs after the letterhead on every page (QR codes, watermarks…)."""
    def page(c, d):
        draw_letterhead(c, d, title, ref)
        if extra:
            extra(c, d)
    doc.build(story, onFirstPage=page, onLaterPages=page, canvasmaker=NumberedCanvas)
