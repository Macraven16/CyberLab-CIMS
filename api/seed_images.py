"""Synthetic evidence imagery for the demo database (Pillow).

* Exhibit intake photographs: the device on an evidence mat with a scale bar and an exhibit label.
* Extraction-tool report pages: the summary page an examiner screenshots from the acquisition tool.
* Chat captures and scene photographs.

Everything is drawn from scratch and stamped SYNTHETIC — no real data, no vendor artwork or logos;
tool names appear only as plain text, the way an examiner would caption the screenshot.
"""
import io
import random
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 960, 720


def _font(size, bold=False):
    for path in (("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf"),
                 ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _mono(size):
    for path in ("/System/Library/Fonts/Menlo.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _rng(key: str) -> random.Random:
    return random.Random(zlib.crc32(key.encode()))


def _jpeg(img: Image.Image, quality=82) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _stamp(d: ImageDraw.ImageDraw, w: int, h: int):
    d.text((w - 14, h - 12), "SYNTHETIC DEMO DATA", font=_font(13, True), fill=(200, 40, 40), anchor="rs")


# ----------------------------------------------------------------------------- exhibit photographs
STOCK = Path(__file__).parent / "brand" / "stock"
STOCK_FOR = {"other": "hdd"}


_TITLES: dict = {}
MAKE_HINTS = {"apple": ("iphone", "macbook", "apple"), "hp": ("hp ",), "dell": ("dell",), "lenovo": ("thinkpad", "lenovo"),
              "samsung": ("samsung",), "tecno": ("tecno",), "sandisk": ("sandisk",), "kingston": ("kingston",)}


def _titles() -> dict:
    """file -> original Commons title, parsed from CREDITS.md (used to match a photo to the exhibit's make)."""
    if not _TITLES and (STOCK / "CREDITS.md").exists():
        import re
        for m in re.finditer(r"\| `([^`]+)` \| \[([^\]]+)\]", (STOCK / "CREDITS.md").read_text()):
            _TITLES[m.group(1)] = m.group(2).lower()
    return _TITLES


def _stock(kind: str, key: str, make: str = "") -> Image.Image | None:
    folder = STOCK_FOR.get(kind, kind)
    files = sorted((STOCK / folder).glob("*.jpg")) if (STOCK / folder).is_dir() else []
    if not files:
        return None
    hints = MAKE_HINTS.get(make.lower(), ())
    same = [f for f in files if any(h in _titles().get(f"{folder}/{f.name}", "") for h in hints)] if hints else []
    pool = same or files
    return Image.open(pool[zlib.crc32(key.encode()) % len(pool)]).convert("RGB")


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    """Scale and centre-crop to exactly w x h."""
    s = max(w / img.width, h / img.height)
    img = img.resize((max(w, int(img.width * s + 0.5)), max(h, int(img.height * s + 0.5))), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def exhibit_photo(exhibit_number: str, case_number: str, category: str, make: str, model: str, serial: str,
                  seal: str, date_str: str) -> bytes:
    """A real photograph of this kind of device (Wikimedia Commons, see brand/stock/CREDITS.md) with the
    exhibit label card and scale bar laid over it, as in an intake photograph."""
    base = _stock(category, exhibit_number, make)
    if base is None:
        return _drawn_exhibit(exhibit_number, case_number, category, make, model, serial, seal, date_str)
    # whole photograph fitted on a neutral documentation backdrop, label card to the right
    img = Image.new("RGB", (W, H), (214, 214, 210))
    base.thumbnail((620, 640), Image.LANCZOS)
    x, y = 20 + (620 - base.width) // 2, 20 + (640 - base.height) // 2
    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).rectangle((x + 6, y + 8, x + base.width + 6, y + base.height + 8), fill=120)
    img.paste((90, 90, 88), mask=shadow.filter(ImageFilter.GaussianBlur(8)))
    img.paste(base, (x, y))
    d = ImageDraw.Draw(img)
    d.rectangle((x - 1, y - 1, x + base.width, y + base.height), outline=(120, 120, 118))
    _overlay_label(d, exhibit_number, case_number, make, model, serial, seal, date_str)
    return _jpeg(img, 86)


def _overlay_label(d, exhibit_number, case_number, make, model, serial, seal, date_str):
    sx, sy = 40, H - 64
    d.rectangle((sx - 6, sy - 6, sx + 412, sy + 32), fill=(20, 20, 20))
    d.rectangle((sx, sy, sx + 400, sy + 26), fill=(240, 240, 236))
    for i in range(0, 41):
        x = sx + i * 10
        d.line([(x, sy), (x, sy + (14 if i % 5 == 0 else 8))], fill=(20, 20, 20), width=1)
        if i % 10 == 0:
            d.text((x + 2, sy + 14), f"{i}", font=_font(10), fill=(20, 20, 20))
    lx, ly = W - 308, 30
    d.rectangle((lx, ly, lx + 296, ly + 184), fill=(250, 250, 245), outline=(200, 160, 40), width=4)
    d.rectangle((lx, ly, lx + 296, ly + 32), fill=(11, 31, 58))
    d.text((lx + 148, ly + 16), "EVIDENCE — GPS CYBERCRIME LAB", font=_font(13, True), fill=(230, 198, 92), anchor="mm")
    rows = [("Exhibit", exhibit_number), ("Case", case_number), ("Item", f"{make} {model}"[:26]),
            ("Serial", serial[:24]), ("Seal", seal), ("Date", date_str)]
    for i, (k, v) in enumerate(rows):
        d.text((lx + 12, ly + 42 + i * 23), k, font=_font(12, True), fill=(90, 90, 90))
        d.text((lx + 78, ly + 42 + i * 23), v, font=_mono(13), fill=(15, 15, 20))
    d.rectangle((W - 230, H - 34, W - 8, H - 8), fill=(0, 0, 0))
    d.text((W - 14, H - 21), "SYNTHETIC DEMO RECORD", font=_font(13, True), fill=(255, 90, 90), anchor="rm")


def _drawn_exhibit(exhibit_number: str, case_number: str, category: str, make: str, model: str, serial: str,
                   seal: str, date_str: str) -> bytes:
    """Fallback when no stock photograph is available for a category: plain evidence mat with the label."""
    img = Image.new("RGB", (W, H), (36, 40, 46))
    d = ImageDraw.Draw(img)
    for x in range(0, W, 40):
        d.line([(x, 0), (x, H)], fill=(44, 48, 54))
    for y in range(0, H, 40):
        d.line([(0, y), (W, y)], fill=(44, 48, 54))
    d.text((W // 2 - 120, H // 2), f"{make} {model}", font=_font(28, True), fill=(200, 200, 205), anchor="mm")
    _overlay_label(d, exhibit_number, case_number, make, model, serial, seal, date_str)
    return _jpeg(img)


# ----------------------------------------------------------------------------- extraction reports
TOOLS = {
    "mobile": ["Cellebrite UFED 4PC", "MSAB XRY", "Magnet AXIOM"],
    "computer": ["Magnet AXIOM", "Exterro FTK Imager", "Autopsy"],
    "network": ["Wireshark", "Autopsy"],
    "cloud": ["Magnet AXIOM Cloud", "Cellebrite Cloud Analyzer"],
}


def extraction_report(tool: str, exhibit_number: str, case_number: str, category: str, make: str, model: str,
                      serial: str, examiner: str, date_str: str) -> bytes:
    r = _rng(exhibit_number + tool)
    img = Image.new("RGB", (W, H), (245, 247, 250))
    d = ImageDraw.Draw(img)
    # window chrome
    d.rectangle((0, 0, W, 36), fill=(52, 58, 70))
    for i, c in enumerate([(237, 106, 94), (245, 191, 79), (98, 197, 84)]):
        d.ellipse((14 + i * 22, 12, 26 + i * 22, 24), fill=c)
    d.text((W // 2, 18), f"{tool} — Extraction Summary", font=_font(14, True), fill=(230, 232, 236), anchor="mm")
    d.rectangle((0, 36, W, 96), fill=(255, 255, 255))
    d.text((24, 50), "Extraction Summary Report", font=_font(24, True), fill=(20, 30, 45))
    d.text((24, 78), f"Generated by {tool} · {date_str} · Examiner {examiner}", font=_font(13), fill=(100, 110, 120))
    d.line([(0, 96), (W, 96)], fill=(220, 224, 230), width=2)

    # device info table
    y = 116
    d.text((24, y), "Device information", font=_font(16, True), fill=(20, 30, 45))
    y += 28
    ext = r.choice(["Advanced Logical", "File System", "Full File System", "Logical"]) if category in ("smartphone", "tablet") \
        else r.choice(["Physical (E01)", "Logical (AD1)", "Targeted collection"])
    info = [("Case / exhibit", f"{case_number} / {exhibit_number}"), ("Device", f"{make} {model}"),
            ("Serial / IMEI", serial), ("Extraction type", ext),
            ("Start / end", f"{date_str} {r.randint(8, 11):02d}:{r.randint(0, 59):02d} — {r.randint(12, 17):02d}:{r.randint(0, 59):02d} UTC"),
            ("Write protection", "Write-blocker / Faraday isolation")]
    for i, (k, v) in enumerate(info):
        bg = (255, 255, 255) if i % 2 == 0 else (248, 250, 252)
        d.rectangle((24, y, 560, y + 28), fill=bg, outline=(226, 230, 236))
        d.text((34, y + 14), k, font=_font(13, True), fill=(80, 90, 100), anchor="lm")
        d.text((200, y + 14), v[:44], font=_font(13), fill=(20, 30, 45), anchor="lm")
        y += 28

    # artefact counts (bar chart)
    cats = (["Contacts", "Call log", "SMS / MMS", "Chats", "Images", "Videos", "Locations", "Apps"]
            if category in ("smartphone", "tablet", "sim_card", "memory_card")
            else ["Documents", "Emails", "Web history", "Images", "Registry keys", "Event logs", "USB devices", "Deleted files"])
    counts = [r.randint(40, 4200) for _ in cats]
    bx, by = 600, 116
    d.text((bx, by), "Decoded artefacts", font=_font(16, True), fill=(20, 30, 45))
    mx = max(counts)
    for i, (c, n) in enumerate(zip(cats, counts)):
        yy = by + 34 + i * 30
        d.text((bx, yy + 9), c, font=_font(12), fill=(60, 70, 80), anchor="lm")
        bw = int(170 * n / mx)
        d.rectangle((bx + 100, yy, bx + 100 + bw, yy + 18), fill=(31, 67, 128))
        d.text((bx + 106 + bw, yy + 9), f"{n:,}", font=_font(12, True), fill=(20, 30, 45), anchor="lm")

    # hashes
    y = 360
    d.text((24, y), "Integrity verification", font=_font(16, True), fill=(20, 30, 45))
    sha = "%064x" % r.getrandbits(256)
    md5 = "%032x" % r.getrandbits(128)
    for i, (k, v) in enumerate((("SHA-256", sha), ("MD5", md5))):
        d.rectangle((24, y + 28 + i * 32, W - 24, y + 56 + i * 32), fill=(255, 255, 255), outline=(226, 230, 236))
        d.text((34, y + 42 + i * 32), k, font=_font(13, True), fill=(80, 90, 100), anchor="lm")
        d.text((120, y + 42 + i * 32), v, font=_mono(13), fill=(20, 30, 45), anchor="lm")
    d.rounded_rectangle((24, y + 104, 330, y + 134), 6, fill=(220, 245, 228))
    d.text((36, y + 119), "VERIFIED — acquisition hashes match", font=_font(14, True), fill=(20, 110, 50), anchor="lm")

    # recent items table
    y = 520
    d.text((24, y), "Tagged items of interest", font=_font(16, True), fill=(20, 30, 45))
    heads = ["#", "Artefact", "Timestamp (UTC)", "Source"]
    xs = [24, 70, 420, 640]
    d.rectangle((24, y + 26, W - 24, y + 50), fill=(230, 234, 240))
    for x, hd in zip(xs, heads):
        d.text((x + 8, y + 38), hd, font=_font(12, True), fill=(60, 70, 80), anchor="lm")
    things = (["Chat message (WhatsApp)", "MoMo transaction SMS", "Outgoing call", "Image (DCIM)", "Contact entry"]
              if category in ("smartphone", "tablet", "sim_card") else
              ["Email (Outlook PST)", "Edited document (.docx)", "Browser download", "USB connection", "Deleted file (carved)"])
    for i in range(4):
        yy = y + 50 + i * 24
        d.rectangle((24, yy, W - 24, yy + 24), fill=(255, 255, 255) if i % 2 == 0 else (248, 250, 252))
        vals = [str(i + 1), r.choice(things), f"{date_str} {r.randint(0, 23):02d}:{r.randint(0, 59):02d}:{r.randint(0, 59):02d}",
                r.choice(["/data/data/…", "Partition 2", "User profile", "Unallocated"])]
        for x, v in zip(xs, vals):
            d.text((x + 8, yy + 12), v, font=_font(12), fill=(20, 30, 45), anchor="lm")
    _stamp(d, W, H)
    return _png(img)


# ----------------------------------------------------------------------------- chats & scene photos
CHAT = [
    ("in", "Hello, your MoMo account is due for upgrade"),
    ("in", "Send the code you just received to complete"),
    ("out", "Which code? I didn't request anything"),
    ("in", "It is from the network. Send fast or account will be blocked"),
    ("out", "Ok 48** ** sent"),
    ("in", "Thank you. Upgrade in progress"),
    ("out", "Now I can't log in to my wallet"),
    ("in", "Wait 24 hours. Do not call the network"),
    ("out", "My money is gone. Who is this?"),
]


def chat_capture(case_number: str, exhibit_number: str, contact: str, date_str: str) -> bytes:
    r = _rng(exhibit_number + "chat")
    w, h = 540, 900
    img = Image.new("RGB", (w, h), (236, 229, 221))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w, 90), fill=(7, 94, 84))
    d.ellipse((18, 22, 64, 68), fill=(200, 210, 210))
    d.text((80, 32), contact, font=_font(20, True), fill=(255, 255, 255))
    d.text((80, 58), "last seen today", font=_font(13), fill=(200, 230, 225))
    y = 120
    d.rounded_rectangle((w // 2 - 70, y, w // 2 + 70, y + 26), 8, fill=(225, 245, 254))
    d.text((w // 2, y + 13), date_str, font=_font(12), fill=(80, 90, 100), anchor="mm")
    y += 50
    f16 = _font(16)
    for who, text in CHAT[: r.randint(6, 9)]:
        lines, cur = [], ""
        for word in text.split():
            trial = (cur + " " + word).strip()
            if f16.getlength(trial) > 330 and cur:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        lines.append(cur)
        tw = 24 + int(max(f16.getlength(ln) for ln in lines))
        bh = 24 * len(lines) + 26
        x0 = 18 if who == "in" else w - 18 - tw
        d.rounded_rectangle((x0, y, x0 + tw, y + bh), 10, fill=(255, 255, 255) if who == "in" else (220, 248, 198))
        for i, ln in enumerate(lines):
            d.text((x0 + 10, y + 8 + i * 24), ln.strip(), font=_font(16), fill=(20, 20, 20))
        d.text((x0 + tw - 8, y + bh - 6), f"{r.randint(8, 22):02d}:{r.randint(0, 59):02d}", font=_font(11), fill=(120, 120, 120), anchor="rs")
        y += bh + 14
    d.rectangle((0, h - 70, w, h), fill=(245, 245, 245))
    d.text((w // 2, h - 40), f"Screenshot · {exhibit_number} · {case_number}", font=_font(13, True), fill=(90, 90, 90), anchor="mm")
    _stamp(d, w, h - 70)
    return _png(img)


def scene_photo(case_number: str, place: str, date_str: str) -> bytes:
    base = _stock("scene", case_number)
    if base is not None:
        img = _cover(base, W, H)
        d = ImageDraw.Draw(img)
        d.rectangle((0, H - 50, W, H), fill=(0, 0, 0))
        d.text((16, H - 25), f"Scene photograph · {place} · {date_str} · {case_number}", font=_font(15, True),
               fill=(240, 240, 240), anchor="lm")
        d.text((W - 14, H - 25), "SYNTHETIC DEMO RECORD", font=_font(12, True), fill=(255, 90, 90), anchor="rm")
        return _jpeg(img, 84)
    r = _rng(case_number + "scene")
    img = Image.new("RGB", (W, H), (120, 110, 95))
    d = ImageDraw.Draw(img)
    # room: floor, wall, desk, items with numbered evidence markers
    d.rectangle((0, 0, W, 380), fill=(196, 188, 170))
    d.rectangle((0, 380, W, H), fill=(140, 112, 84))
    for x in range(-200, W, 90):
        d.line([(x, H), (x + 260, 380)], fill=(128, 100, 74), width=2)
    d.rectangle((160, 300, 800, 330), fill=(92, 64, 40))
    d.rectangle((190, 330, 220, 560), fill=(78, 54, 34))
    d.rectangle((740, 330, 770, 560), fill=(78, 54, 34))
    d.rectangle((300, 180, 520, 300), fill=(30, 30, 34))          # monitor
    d.rectangle((312, 192, 508, 288), fill=(40, 70, 110))
    d.rectangle((400, 300, 420, 312), fill=(30, 30, 34))
    d.rounded_rectangle((600, 286, 650, 300), 4, fill=(20, 20, 24))  # phone
    d.rectangle((560, 288, 590, 298), fill=(30, 60, 140))          # usb
    for i, (x, y) in enumerate([(340, 340), (620, 260), (560, 262), (450, 600)], 1):
        d.polygon([(x, y), (x + 34, y), (x + 17, y - 40)], fill=(250, 200, 30), outline=(40, 40, 40))
        d.text((x + 17, y - 14), str(i), font=_font(16, True), fill=(20, 20, 20), anchor="mm")
    d.rectangle((0, H - 50, W, H), fill=(0, 0, 0))
    d.text((16, H - 25), f"Scene photograph · {place} · {date_str} · {case_number}", font=_font(15, True), fill=(240, 240, 240), anchor="lm")
    _stamp(d, W, H - 50)
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    return _jpeg(img)
