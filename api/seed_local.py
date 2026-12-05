"""One-click reset & seed for CyberLab CIMS Local PC Testing Edition.

    python seed_local.py            # drop + recreate all 13 tables, triggers, grants, synthetic data
    python seed_local.py --if-empty # only seed if the database has never been seeded (container start)

Runs as the database OWNER. All data is synthetic and non-sensitive.
"""
import io
import zlib
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg import sql as pgsql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).parent))
from app.config import settings  # noqa: E402
from app.security import hash_secret  # noqa: E402
import seed_history  # noqa: E402

SEED_PASSWORD = os.getenv("SEED_PASSWORD", "CyberLab!2026")
NOW = datetime.now(timezone.utc).replace(second=0, microsecond=0)
TODAY = NOW.date()


def ago(days: float, hours: float = 0) -> datetime:
    return NOW - timedelta(days=days, hours=hours)


def schema_file() -> Path:
    for p in (Path(__file__).parent / "db" / "schema.sql", Path(__file__).parent.parent / "db" / "schema.sql"):
        if p.exists():
            return p
    raise FileNotFoundError("db/schema.sql not found")


def connect(retries: int = 30) -> psycopg.Connection:
    for i in range(retries):
        try:
            return psycopg.connect(settings.OWNER_DATABASE_URL, row_factory=dict_row, autocommit=False,
                                   options="-c timezone=UTC")
        except psycopg.OperationalError as exc:
            print(f"[seed] waiting for PostgreSQL ({i + 1}/{retries}): {exc.__class__.__name__}")
            time.sleep(2)
    raise SystemExit("[seed] PostgreSQL not reachable")


USERS = [
    # email, name, role, badge, pin
    ("manager@cyberlab.local", "Abena Owusu", "LAB_MANAGER", "MGR-001", "1001"),
    ("custodian@cyberlab.local", "Yaw Asante", "CUSTODIAN", "CUS-101", "1101"),
    ("defr.kofi@cyberlab.local", "Kofi Mensah", "DEFR", "DFR-201", "2201"),
    ("des.ama@cyberlab.local", "Ama Boateng", "DES", "DES-301", "3301"),
    ("des.kwame@cyberlab.local", "Kwame Adjei", "DES", "DES-302", "3302"),
    ("reviewer@cyberlab.local", "Efua Darko", "REVIEWER", "REV-401", "4401"),
    ("auditor@cyberlab.local", "Kwesi Appiah", "AUDITOR", "AUD-501", "5501"),
    ("requester@cyberlab.local", "Akosua Frimpong", "REQUESTER", "REQ-601", "6601"),  # external investigating officer
] + seed_history.EXTRA_USERS

REQ_AGENCY = "CID Financial Crimes"
REQ_CONTACT = "+233 30 000 4471 · a.frimpong@cid.example"

# Agency examination requests (portal). status, days_ago, fields, items, entities, comments
REQUESTS = [
    {"status": "submitted", "days": 0.3, "offence": "Mobile-money agent fraud", "urgency": "Urgent", "discipline": "mobile",
     "exams": "Extract call logs, SMS and MoMo app data from two seized handsets; identify linked wallets.",
     "authority": "Search warrant SW/ACC/2026/1184 (Accra Circuit Court)",
     "summary": "Agent network suspected of reversing customer MoMo deposits. Handsets seized at a kiosk in Madina.",
     "items": [("smartphone", "Samsung", "Galaxy A14", "IMEI 351234560011223", "TS-REQ-0101"),
               ("smartphone", "itel", "A70", "IMEI 352200110044556", "TS-REQ-0102")],
     "entities": [("suspect", "Agent 'Kojo Cash' (name unconfirmed)"), ("phone", "+233 24 000 1188")],
     "comments": []},
    {"status": "triaged", "days": 2, "offence": "Invoice fraud against district assembly", "urgency": "Normal", "discipline": "computer",
     "exams": "Image laptop; recover email artefacts and altered invoice documents; timeline of edits.",
     "authority": "Court order CO/KSI/2026/0412",
     "summary": "Procurement officer suspected of altering supplier invoices before payment.",
     "items": [("laptop", "HP", "EliteBook 840 G7", "5CG1234XYZ", "TS-REQ-0201")],
     "entities": [("suspect", "Procurement officer (staff no. DA-118)"), ("email", "procurement.da@example.gov")],
     "comments": [(1.5, "MGR-001", "Received. Please confirm whether the laptop is BitLocker-protected and send a copy of the court order.", False),
                  (1.4, "REQ-601", "Court order copy sent by dispatch rider. BitLocker status unknown — device was powered off at seizure.", False),
                  (1.0, "MGR-001", "Likely computer discipline; DES-302 has capacity. Await device delivery.", True)]},
    {"status": "converted", "days": 15, "case": 5, "offence": "SIM-swap fraud", "urgency": "Urgent", "discipline": "mobile",
     "exams": "Logical/file-system extraction of two handsets and the USB drive; recover SIM-swap request templates and wallet addresses.",
     "authority": "Search warrant SW/ACC/2026/0977",
     "summary": "Syndicate suspected of SIM-swap takeovers of mobile-money accounts.",
     "items": [("smartphone", "Tecno", "Camon 20", "IMEI 352104118845671", "TS-20051"),
               ("smartphone", "Infinix", "Hot 30", "IMEI 359911204477813", "TS-20052"),
               ("usb", "Transcend", "JetFlash 16GB", "TJF16-22841", "TS-20053")],
     "entities": [("suspect", "K. Tetteh")],
     "comments": [(14.5, "MGR-001", "Accepted — warrant verified. Converting to case.", False)]},
]

CERTS = [
    # badge, discipline, name, issuer, issued_days_ago, expires_in_days
    ("DES-301", "mobile", "Cellebrite Certified Physical Analyst (CCPA)", "Cellebrite", 400, 330),
    ("DES-301", "computer", "EnCase Certified Examiner (EnCE)", "OpenText", 300, 430),
    ("DES-301", "network", "GIAC Certified Intrusion Analyst (GCIA)", "GIAC", 200, 250),
    ("DES-302", "mobile", "Cellebrite Certified Physical Analyst (CCPA)", "Cellebrite", 765, -35),   # EXPIRED (TC-07)
    ("DES-302", "computer", "AccessData Certified Examiner (ACE)", "Exterro", 180, 185),
    ("DFR-201", "computer", "ISO/IEC 27037 Digital Evidence First Responder", "National Cyber Academy", 120, 245),
    ("REV-401", "mobile", "Cellebrite Certified Mobile Examiner (CCME)", "Cellebrite", 150, 215),
    ("REV-401", "computer", "GIAC Certified Forensic Examiner (GCFE)", "GIAC", 90, 640),
    ("REV-401", "network", "GIAC Network Forensic Analyst (GNFA)", "GIAC", 60, 670),
] + seed_history.EXTRA_CERTS

EQUIPMENT = [
    # tag, name, type, make_model, serial, last_cal_days_ago, due_in_days
    ("WB-001", "Hardware write-blocker (SATA/IDE)", "write_blocker", "Tableau T35u", "TB35U-77812", 165, 200),
    ("WB-002", "Hardware write-blocker (USB 3.0)", "write_blocker", "Tableau T8u", "TB8U-55103", 345, 20),
    ("WB-004", "Hardware write-blocker (NVMe)", "write_blocker", "CRU WiebeTech Forensic UltraDock", "WTD-90417", 410, -45),  # EXPIRED (TC-08)
    ("WS-001", "Forensic workstation", "workstation", "FRED Forensic Recovery Workstation", "FRED-2231", 65, 300),
    ("MK-001", "Mobile extraction toolkit", "mobile_kit", "Cellebrite UFED 4PC kit", "UFED-66120", 245, 120),
    ("IM-001", "Hardware forensic imager", "imager", "Logicube Falcon-NEO", "FNEO-30451", 275, 90),
] + seed_history.EXTRA_EQUIPMENT

# n, title, discipline, status, lead, supports, created_days_ago, closed_days_ago, agency, offence, priority
CASES = [
    (1, "Business email compromise — port logistics supplier", "computer", "Completed", "DES-301", ["DFR-201"], 62, 30, "CID Financial Crimes", "Fraud by false pretences", "High"),
    (2, "WhatsApp sextortion complaint — handset review", "mobile", "Released", "DES-301", [], 55, 21, "Regional Police Command", "Extortion", "High"),
    (3, "Ransomware intrusion — district hospital", "network", "Completed", "DES-301", ["DFR-201"], 48, 12, "National CERT", "Unauthorised access", "Urgent"),
    (4, "Online romance scam — seized laptop", "computer", "Released", "DES-302", [], 70, 40, "CID Fraud Unit", "Obtaining by deception", "Normal"),
    (5, "Mobile-money SIM-swap syndicate", "mobile", "In Examination", "DES-301", ["DFR-201"], 14, None, "CID Financial Crimes", "SIM-swap fraud", "Urgent"),
    (6, "Crypto investment fraud — seized laptop", "computer", "In Examination", "DES-302", ["DES-301"], 25, None, "Economic & Organised Crime Office", "Investment fraud", "High"),
    (7, "Insider data theft — telecom employee", "computer", "Peer Review", "DES-301", [], 30, None, "Telecom Regulator Referral", "Unlawful data disclosure", "Normal"),
    (8, "Cyber-stalking — seized handset", "mobile", "In Examination", "DES-302", [], 20, None, "Domestic Violence Unit", "Cyber-stalking", "High"),
    (9, "Government website defacement", "network", "In Examination", "DFR-201", ["DES-301"], 10, None, "National CERT", "Unauthorised modification", "High"),
    (10, "Phishing kit hosting — reported domain", "computer", "Intake", "DFR-201", [], 2, None, "Bank Fraud Desk Referral", "Phishing", "Normal"),
    (11, "Cloud account takeover — SME payroll", "cloud", "Queued", None, [], 4, None, "CID Financial Crimes", "Account takeover", "Normal"),
    (12, "Narcotics communications — locked handsets", "mobile", "Pending Reprocessing", "DES-301", [], 6, None, "Narcotics Control", "Drug trafficking", "Urgent"),
]

ENTITIES = {
    1: [("suspect", "J. Okafor (alias 'Port Agent')"), ("email", "accounts@p0rtlogistics-pay.example"), ("ip_address", "185.220.101.44"), ("victim", "Harbour Freight Ltd")],
    2: [("victim", "Anonymous complainant #A-221"), ("phone", "+233 20 000 0142")],
    3: [("ip_address", "45.137.21.9"), ("crypto_wallet", "bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh"), ("victim", "District Hospital IT")],
    5: [("suspect", "K. Tetteh"), ("suspect", "Unknown SIM vendor 'Boss T'"), ("phone", "+233 24 000 7781"), ("crypto_wallet", "TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE")],
    6: [("crypto_wallet", "0x9f8F72aA9304c8B593d555F12eF6589cC3A579A2"), ("domain", "goldyield-invest.example"), ("suspect", "E. Quaye")],
    7: [("suspect", "Telecom staff ID T-4471"), ("email", "dropbox.transfer77@example.com")],
    8: [("victim", "Complainant #DV-093"), ("suspect", "Ex-partner (name withheld)")],
    9: [("ip_address", "103.75.190.12"), ("domain", "ministry-portal.gov.example"), ("suspect", "Group 'GhostByte'")],
    10: [("domain", "secure-login-bankgh.example"), ("ip_address", "91.243.44.17")],
    11: [("email", "payroll-admin@sme-client.example"), ("ip_address", "102.176.65.3")],
    12: [("suspect", "M. Owusu-Ansah"), ("phone", "+233 55 000 3390")],
}

# case n -> list of exhibits: (category, make, model, serial, rack, shelf, locker, extra)
EXHIBITS = {
    1: [("laptop", "Dell", "Latitude 5420", "DL5420-8812XK", "Rack 1", "Shelf A", "Locker 01", {}),
        ("usb", "SanDisk", "Ultra 64GB", "SDU64-44120", "Rack 1", "Shelf A", "Locker 02", {})],
    2: [("smartphone", "Samsung", "Galaxy A54", "IMEI 356789104455120", "Rack 1", "Shelf A", "Faraday F1", {})],
    3: [("ssd", "Samsung", "870 EVO 1TB", "S6PNNM0T401233", "Rack 1", "Shelf B", "Locker 04", {}),
        ("usb", "Kingston", "DataTraveler 32GB", "KDT32-99017", "Rack 1", "Shelf B", "Locker 05", {})],
    4: [("laptop", "HP", "ProBook 450 G8", "HPPB450-5CD12", "Rack 1", "Shelf C", "Locker 07", {})],
    5: [("smartphone", "Tecno", "Camon 20", "IMEI 352104118845671", "Rack 1", "Shelf B", "Faraday F2", {}),
        ("smartphone", "Infinix", "Hot 30", "IMEI 359911204477813", "Rack 1", "Shelf B", "Faraday F2", {}),
        ("usb", "Transcend", "JetFlash 16GB", "TJF16-22841", "Rack 1", "Shelf C", "Locker 08", {})],
    6: [("laptop", "Lenovo", "ThinkPad T14", "LNVT14-PF3XQ2", "Rack 2", "Shelf A", "Locker 10", {}),
        ("ssd", "Crucial", "MX500 500GB", "CT500MX-2211", "Rack 2", "Shelf A", "Locker 11", {})],
    7: [("usb", "Kingston", "IronKey 32GB", "IKY32-77120", "Rack 2", "Shelf B", "Locker 12", {}),
        ("laptop", "Apple", "MacBook Air M1", "C02FX1Q0Q6L4", "Rack 2", "Shelf B", "Locker 13", {})],
    8: [("smartphone", "Apple", "iPhone 12", "IMEI 353012114560098", "Rack 2", "Shelf A", "Faraday F3", {})],
    9: [("ssd", "Western Digital", "Blue SN570 1TB", "WD-22A0915", "Rack 2", "Shelf C", "Locker 14", {"seal_intact": False})],
    10: [("laptop", "Acer", "Aspire 5", "ACR-NXA1234", "Rack 2", "Shelf C", "Locker 15", {})],
    12: [("smartphone", "Apple", "iPhone 14 Pro", "IMEI 356120334410982", "Rack 2", "Shelf B", "Faraday F4", {"reprocessing_status": "encrypted"}),
         ("smartphone", "Samsung", "Galaxy S22", "IMEI 350077129980451", "Rack 2", "Shelf B", "Faraday F4", {"reprocessing_status": "locked"})],
}

# case n -> work logs: (days_ago, badge, type, hours, notes, equipment_tag or None)
WORKLOGS = {
    1: [(60, "DFR-201", "field_update", 3.0, "Seized laptop and USB at supplier office under warrant; photographed in situ, sealed bags T-10021/T-10022.", None),
        (58, "DES-301", "acquisition", 4.0, "E01 imaged via write-blocker; SHA-256 verified source = image.", "WB-001"),
        (52, "DES-301", "exam_note", 6.5, "Recovered spoofed invoice templates and mailbox rules forwarding to external address.", None),
        (40, "DES-301", "work_update", 3.0, "Draft report prepared; timeline of 14 fraudulent payment requests.", None)],
    2: [(54, "DES-301", "acquisition", 2.5, "Logical + file-system extraction completed.", "MK-001"),
        (45, "DES-301", "exam_note", 5.0, "Identified extortion chat threads and payment requests; exported to report.", None)],
    3: [(47, "DFR-201", "field_update", 5.0, "On-site triage at hospital; collected boot SSD and admin USB.", None),
        (45, "DES-301", "acquisition", 3.5, "SSD imaged; ransomware binary hash recorded.", "WB-002"),
        (30, "DES-301", "exam_note", 7.0, "Lateral movement reconstructed from event logs; C2 IP identified.", None)],
    4: [(68, "DES-302", "acquisition", 3.0, "Laptop imaged (pre-dated mobile cert expiry; computer cert valid).", "WB-001"),
        (55, "DES-302", "exam_note", 6.0, "Chat logs with victims recovered from browser artefacts.", None)],
    5: [(13, "DFR-201", "field_update", 4.0, "Two handsets and a USB recovered at vendor kiosk; Faraday bags applied on scene.", None),
        (11, "DES-301", "acquisition", 3.0, "Tecno handset extraction (logical).", "MK-001"),
        (6, "DES-301", "exam_note", 4.5, "SIM-swap request SMS templates located; correlating with telco logs.", None),
        (3, "DFR-201", "work_update", 2.0, "Obtained telco subscriber records via production order.", None),
        (1, "DES-301", "exam_note", 3.0, "Infinix handset parsing in progress; wallet addresses extracted.", None)],
    6: [(24, "DES-302", "acquisition", 3.5, "Laptop SSD imaged.", "WB-001"),
        (15, "DES-301", "work_update", 2.0, "Assisted with wallet clustering.", None),
        (9, "DES-302", "exam_note", 4.0, "Browser wallet extensions recovered; awaiting exchange KYC response.", None)],
    7: [(28, "DES-301", "acquisition", 2.0, "USB and MacBook imaged.", "WB-002"),
        (18, "DES-301", "exam_note", 6.0, "Exfiltration of 41,200 subscriber records traced to USB.", None),
        (2, "DES-301", "exam_note", 1.5, "Final report submitted for peer review.", None)],
    8: [(19, "DES-302", "acquisition", 2.5, "Handset acquired before CCPA certification lapsed.", "MK-001"),
        (8, "DES-302", "exam_note", 3.0, "Location-sharing app artefacts identified; awaiting recertification.", None)],
    9: [(9, "DFR-201", "field_update", 5.0, "Web server SSD collected; NOTE tamper seal found broken at check-in.", None),
        (5, "DES-301", "work_update", 2.0, "Web logs pulled from hosting provider (no device imaging until NCW resolved).", None),
        (1, "DFR-201", "work_update", 1.5, "Coordinated with CERT on defacement IOCs.", None)],
    10: [(1, "DFR-201", "field_update", 1.0, "Intake request filed; awaiting lab acceptance.", None)],
    12: [(5, "DES-301", "work_update", 1.0, "Both handsets passcode-locked; iPhone shows full-disk encryption.", None),
         (3, "DES-301", "status_note", 0.5, "Moved to Pending Reprocessing — awaiting brute-force license.", None)],
}


# Twelve months of finished casework (plus a few current cases) for realistic dashboards and reports.
HIST_CASES, HIST_ENTITIES, HIST_EXHIBITS, HIST_WORKLOGS, HIST_NCW, HIST_COURT = seed_history.build()
ALL_CASES = CASES + HIST_CASES
ENTITIES.update(HIST_ENTITIES)
EXHIBITS.update(HIST_EXHIBITS)
WORKLOGS.update(HIST_WORKLOGS)


def case_numbers() -> dict:
    """CYB-YYYY-NNNN issued in order of receipt, restarting each calendar year (as next_case_number() does)."""
    nums, per_year = {}, {}
    for c in sorted(ALL_CASES, key=lambda c: -c[6]):
        y = (NOW - timedelta(days=c[6])).year
        per_year[y] = per_year.get(y, 0) + 1
        nums[c[0]] = f"CYB-{y}-{per_year[y]:04d}"
    return nums, per_year.get(NOW.year, 0)


_req_counter: dict = {}
CASE_NUMBERS: dict = {}


def request_number(days_ago: float) -> str:
    y = (NOW - timedelta(days=days_ago)).year
    _req_counter[y] = _req_counter.get(y, 0) + 1
    return f"REQ-{y}-{_req_counter[y]:04d}"


def historic_requests(case_meta: dict) -> list:
    """Past CID Financial Crimes submissions: converted into the historic cases they fed, plus a few rejections."""
    out = []
    for n, m in case_meta.items():
        if n < 100 or m["agency"] != REQ_AGENCY:
            continue
        out.append({"status": "converted", "days": m["created"] + 0.5, "case": n, "offence": m["offence"],
                    "urgency": {"Low": "Normal", "Normal": "Normal", "High": "High", "Urgent": "Urgent"}[m["priority"]],
                    "discipline": m["discipline"],
                    "exams": "Forensic examination of the submitted items; recover communications, documents and transaction records "
                             "relevant to the offence.",
                    "authority": f"Search warrant SW/{m['number'][4:8]}/{zlib.crc32(m["number"].encode()) % 9000 + 1000} (Circuit Court)",
                    "summary": f"{m['title']}. Items seized by CID and submitted for examination.",
                    "items": [(cat, make, model, serial, f"TS-R{zlib.crc32(serial.encode()) % 90000 + 10000}")
                              for cat, make, model, serial, *_ in EXHIBITS.get(n, [])],
                    "entities": ENTITIES.get(n, [])[:2],
                    "comments": [(m["created"] + 0.2, "MGR-001", "Accepted — legal authority verified. Converting to case.", False)]})
    for days, offence, reason in ((300, "Suspected loan-app harassment", "No legal authority attached; resubmit with a court order."),
                                  (190, "Lost phone recovery", "Not a criminal matter within the laboratory's scope."),
                                  (95, "Bank statement verification", "Request is for document authentication — refer to the Document Examination Unit.")):
        out.append({"status": "rejected", "days": days, "offence": offence, "urgency": "Normal", "discipline": "mobile",
                    "exams": "See summary.", "authority": "None stated", "summary": offence + ".", "reason": reason,
                    "items": [], "entities": [], "comments": [(days - 0.4, "MGR-001", reason, False)]})
    return out


def seed_images(cur, uid, case_id, case_meta, exhibit_info) -> int:
    """Exhibit intake photographs, extraction-tool report screenshots, chat captures and scene photos."""
    import random as _random

    import seed_images as im
    from app.storage import store_bytes
    rng = _random.Random(7)
    count = 0

    def add(n, ex_id, data, filename, ctype, source, caption, by, when):
        nonlocal count
        st = store_bytes(data, f"cases/{case_id[n]}/images", filename, ctype)
        cur.execute("""INSERT INTO evidence_files (case_id, exhibit_id, filename, size_bytes, sha256, md5, storage_backend, storage_uri,
                                                   notes, content_type, source, uploaded_by, uploaded_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (case_id[n], ex_id, st["filename"], st["size_bytes"], st["sha256"], st["md5"], st["storage_backend"],
                     st["storage_uri"], caption, ctype, source, by, when))
        count += 1

    examined = ("Completed", "Released", "In Examination", "Peer Review")
    chat_done, scene_done = set(), set()
    for x in exhibit_info:
        n, m = x["n"], case_meta[x["n"]]
        day = ago(x["t0"]).strftime("%Y-%m-%d")
        # 1. intake photograph — every exhibit, taken by the custodian at intake
        photo = im.exhibit_photo(x["number"], m["number"], x["cat"], x["make"], x["model"], x["serial"], x["seal"], day)
        st = store_bytes(photo, f"intake-photos/{x['id']}", f"{x['number']}_intake.jpg", "image/jpeg")
        cur.execute("UPDATE exhibits SET intake_photo_uri = %s WHERE id = %s", (st["storage_uri"], x["id"]))
        count += 1

        lead = m["lead"] if m["lead"] and m["lead"].startswith("DES") else None
        if not lead or m["status"] not in examined or n == 9:
            continue
        scripted = n < 100
        # 2. extraction-tool summary page — scripted cases: every exhibit; history: the first exhibit
        if scripted or x["i"] == 1:
            tool = rng.choice(im.TOOLS[m["discipline"]])
            when = ago(x["t0"] - 1.4)
            data = im.extraction_report(tool, x["number"], m["number"], x["cat"], x["make"], x["model"], x["serial"],
                                        lead, when.strftime("%Y-%m-%d"))
            add(n, x["id"], data, f"{x['number']}_{tool.split()[0].lower()}_summary.png", "image/png", tool,
                f"{tool} extraction summary for {x['number']} ({x['make']} {x['model']})", uid[lead], when)
        # 3. chat capture from a handset
        if x["cat"] == "smartphone" and n not in chat_done and (scripted or rng.random() < 0.3):
            chat_done.add(n)
            when = ago(x["t0"] - 2.5)
            contact = rng.choice(["MoMo Support", "Boss T", "Unknown +233 24 000 7781", "Agent Kojo", "Customer Care"])
            add(n, x["id"], im.chat_capture(m["number"], x["number"], contact, when.strftime("%d %B %Y")),
                f"{x['number']}_chat_capture.png", "image/png", "Screenshot (decoded chat)",
                f"Chat thread with '{contact}' decoded from {x['number']}", uid[lead], when)
        # 4. scene photograph from the field responder
        field = [w for w in WORKLOGS.get(n, []) if w[2] == "field_update"]
        if field and n not in scene_done and (scripted or rng.random() < 0.35):
            scene_done.add(n)
            w = field[0]
            place = m["title"].split("—")[-1].strip() if "—" in m["title"] else "seizure location"
            add(n, None, im.scene_photo(m["number"], place, ago(w[0]).strftime("%Y-%m-%d")),
                f"{m['number']}_scene_01.jpg", "image/jpeg", "Scene photograph",
                f"Seizure location — evidence markers 1–4 ({place})", uid[w[1]], ago(w[0], hours=1))
    return count


def seed_teamwork(cur, uid, case_id, case_meta, exhibit_ids) -> None:
    """Two officers on one case: a task split per exhibit and a team thread with handovers and @mentions."""
    def ex(n, i):
        return exhibit_ids.get(f"{case_meta[n]['number']}-E{i:02d}")

    def task(n, badge, title, status, by, exhibit=None, note="", days=3):
        cur.execute("""INSERT INTO exhibit_tasks (case_id, exhibit_id, assigned_to, title, status, note, created_by, created_at, completed_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (case_id[n], exhibit, uid[badge], title, status, note, uid[by], ago(days), ago(days - 1) if status == "done" else None))

    def msg(n, badge, body, days, kind="note", exhibit=None):
        mentions = [uid[b] for b in uid if f"@{b}" in body]
        cur.execute("""INSERT INTO case_messages (case_id, user_id, badge_number, kind, body, mentions, exhibit_id, created_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""", (case_id[n], uid[badge], badge, kind, body, mentions, exhibit, ago(days)))

    # Crypto investment fraud — DES-302 leads, DES-301 supports on wallet clustering
    task(6, "DES-302", "Image laptop SSD and verify hashes", "done", "DES-302", ex(6, 1), days=24)
    task(6, "DES-302", "Recover browser wallet extensions and seed phrases", "done", "DES-302", ex(6, 1), days=16)
    task(6, "DES-301", "Cluster wallet addresses and trace to exchange deposits", "in_progress", "DES-302", ex(6, 2),
         "Two clusters linked to the same exchange account so far", days=15)
    task(6, "DES-302", "Prepare KYC request for exchange", "blocked", "DES-302", None, "Waiting on legal authority from EOCO", days=9)
    task(6, "DES-301", "Draft findings section for wallet analysis", "todo", "DES-302", ex(6, 2), days=2)
    msg(6, "DES-302", "@DES-301 thanks for helping on this one. I've imaged both drives — E02 (Crucial SSD) is back in the vault, "
                     "E01 laptop is still with me. Can you take the wallet clustering?", 15.2)
    msg(6, "DES-301", "Yes, I'll start on E02 today. Please hand over the address list you pulled from the browser extensions.", 15.0,
        kind="question")
    msg(6, "DES-302", "Handover: extension data exported to the case files (wallets_export.csv). 37 addresses, 9 with balances. "
                     "Seed phrase found in a notes app on E01 — treat as sensitive. @DES-301 you own the clustering from here.", 14.6,
        kind="handover", exhibit=ex(6, 1))
    msg(6, "DES-301", "Clustering done for 2 of 3 groups — both deposit into the same exchange account. That's what we need "
                     "the KYC request for. @MGR-001 can you chase EOCO for the authority?", 9.2)
    msg(6, "MGR-001", "Chased EOCO this morning; they expect the court order this week.", 8.8)

    # SIM-swap syndicate — DES-301 leads, DFR-201 supports with telco liaison
    task(5, "DES-301", "Extract Tecno Camon 20 (E01)", "done", "DES-301", ex(5, 1), days=11)
    task(5, "DES-301", "Parse Infinix Hot 30 (E02) and extract wallet addresses", "in_progress", "DES-301", ex(5, 2), days=6)
    task(5, "DFR-201", "Obtain telco subscriber records for the 14 swapped numbers", "done", "DES-301", None,
         "Production order served; records received", days=5)
    task(5, "DFR-201", "Match SIM-swap times against victim withdrawals", "in_progress", "DES-301", None, days=2)
    task(5, "DES-301", "Image USB drive (E03)", "todo", "DES-301", ex(5, 3), days=1)
    msg(5, "DES-301", "@DFR-201 the SMS templates on E01 reference 14 numbers. Can you get subscriber records for them?", 6.1)
    msg(5, "DFR-201", "Production order served on the network. Records in — 11 of 14 numbers were swapped at the same agent kiosk.", 3.0,
        kind="handover")
    msg(5, "DES-301", "Good. I'm halfway through E02; wallet addresses match two of the victims' transfers. "
                     "Leaving E03 for tomorrow.", 1.1, exhibit=ex(5, 2))

    # Website defacement — DFR-201 leads, DES-301 supports (exhibit held back by the open NCW)
    task(9, "DFR-201", "Collect hosting-provider web logs", "done", "DFR-201", None, days=6)
    task(9, "DES-301", "Analyse web logs for attacker IPs", "in_progress", "DFR-201", None, days=5)
    task(9, "DES-301", "Image web-server SSD (after NCW is closed)", "blocked", "DFR-201", ex(9, 1),
         "Seal broken at intake — waiting on the NCW decision", days=5)
    msg(9, "DFR-201", "@DES-301 don't image E01 until the Lab Manager closes the NCW on the broken seal. Logs from the host are in.", 5.2,
        kind="handover", exhibit=ex(9, 1))
    msg(9, "DES-301", "Understood. Working from the hosting logs for now — 103.75.190.12 shows up before the defacement.", 1.0)


def clear_local_store() -> None:
    """A reset recreates the database, so stored objects from the previous seed are orphaned — remove them."""
    import shutil
    if settings.STORAGE_BACKEND != "minio" and os.path.isdir(settings.FS_STORE_PATH):
        for name in os.listdir(settings.FS_STORE_PATH):
            target = os.path.join(settings.FS_STORE_PATH, name)
            shutil.rmtree(target) if os.path.isdir(target) else os.remove(target)


class _Upload:
    def __init__(self, name: str, data: bytes, ctype: str = "application/octet-stream"):
        self.filename, self.file, self.content_type = name, io.BytesIO(data), ctype


def seed(conn: psycopg.Connection) -> None:
    cur = conn.cursor()
    # --- roles & schema
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'cims_app'")
    if cur.fetchone():
        cur.execute(pgsql.SQL("ALTER ROLE cims_app WITH LOGIN PASSWORD {}").format(pgsql.Literal(settings.APP_DB_PASSWORD)))
    else:
        cur.execute(pgsql.SQL("CREATE ROLE cims_app WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE").format(
            pgsql.Literal(settings.APP_DB_PASSWORD)))
    cur.execute("ALTER ROLE cims_app SET search_path = cims, public")
    cur.execute(schema_file().read_text())
    clear_local_store()
    cur.execute("SET search_path = cims, public")

    # Seeding historic records: temporarily disable the gates that would block back-dated history.
    cur.execute("ALTER TABLE officer_work_logs DISABLE TRIGGER owl_gate")
    cur.execute("ALTER TABLE case_assignments DISABLE TRIGGER ca_competence")

    # --- users
    uid, badge_of = {}, {}
    for email, name, role, badge, pin in USERS:
        cur.execute("INSERT INTO users (email, full_name, role, badge_number, password_hash, pin_hash, created_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    (email, name, role, badge, hash_secret(SEED_PASSWORD), hash_secret(pin), ago(400)))
        uid[badge] = cur.fetchone()["id"]
        badge_of[uid[badge]] = badge
    mgr, cus = uid["MGR-001"], uid["CUS-101"]

    for badge, disc, name, issuer, issued, expires in CERTS:
        cur.execute("INSERT INTO certifications (user_id, discipline, name, issuer, issued_on, expires_on) VALUES (%s,%s,%s,%s,%s,%s)",
                    (uid[badge], disc, name, issuer, TODAY - timedelta(days=issued), TODAY + timedelta(days=expires)))

    eq = {}
    for tag, name, typ, mm, serial, last, due in EQUIPMENT:
        cur.execute("INSERT INTO lab_equipment (asset_tag, name, equipment_type, make_model, serial_number, last_calibrated, calibration_due, notes) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    (tag, name, typ, mm, serial, TODAY - timedelta(days=last), TODAY + timedelta(days=due),
                     "Calibration EXPIRED — must not be used for acquisitions" if due < 0 else ""))
        eq[tag] = cur.fetchone()["id"]

    # --- cases, assignments, entities
    year = NOW.strftime("%Y")
    numbers, this_year = case_numbers()
    CASE_NUMBERS.update(numbers)
    case_id, case_meta = {}, {}
    for n, title, disc, status, lead, supports, created, closed, agency, offence, prio in ALL_CASES:
        num = numbers[n]
        cur.execute("""INSERT INTO cases (case_number, title, description, discipline, priority, status, requesting_agency, offence,
                                          created_by, created_at, updated_at, closed_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (num, title, f"{agency} requests forensic examination of seized items in connection with "
                     f"{offence.lower()} (synthetic demo record).", disc, prio, status, agency, offence,
                     uid["DFR-201"] if n in (10,) else mgr, ago(created), ago(closed or 0), closed and ago(closed)))
        case_id[n] = cur.fetchone()["id"]
        case_meta[n] = {"created": created, "closed": closed, "status": status, "number": num, "lead": lead,
                        "agency": agency, "offence": offence, "discipline": disc, "title": title, "priority": prio}
        if lead:
            cur.execute("INSERT INTO case_assignments (case_id, user_id, assignment, assigned_by, assigned_at, reason) "
                        "VALUES (%s,%s,'lead',%s,%s,'Initial allocation')", (case_id[n], uid[lead], mgr, ago(created - 0.2)))
        for s in supports:
            cur.execute("INSERT INTO case_assignments (case_id, user_id, assignment, assigned_by, assigned_at, reason) "
                        "VALUES (%s,%s,'support',%s,%s,'Supporting officer')", (case_id[n], uid[s], mgr, ago(created - 0.3)))
        for etype, val in ENTITIES.get(n, []):
            cur.execute("INSERT INTO case_entities (case_id, entity_type, value, created_by, created_at) VALUES (%s,%s,%s,%s,%s)",
                        (case_id[n], etype, val, mgr, ago(created - 0.1)))
    cur.execute("SELECT setval('case_number_seq', %s)", (this_year,))

    # --- exhibits & chain of custody (hash-chain trigger stays ACTIVE)
    def coc(ex_id, action, frm, to, loc, notes, when, rp=True, cp=True, rec=None):
        cur.execute("""INSERT INTO chain_of_custody (exhibit_id, action, from_user_id, to_user_id, location, notes,
                              releasing_pin_ok, receiving_pin_ok, recorded_by, event_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (ex_id, action, frm, to, loc, notes, rp, cp, rec or cus, when))

    ex_count = 0
    exhibit_ids, exhibit_info = {}, []
    for n, items in EXHIBITS.items():
        m = case_meta[n]
        for i, (cat, make, model, serial, rack, shelf, locker, extra) in enumerate(items, 1):
            num = f"{m['number']}-E{i:02d}"
            seal = f"TS-{20000 + n * 10 + i}"
            faraday = cat == "smartphone"
            cur.execute("""INSERT INTO exhibits (exhibit_number, case_id, category, make, model, serial_imei, description, tamper_seal_no,
                                  seal_intact, requires_faraday, vault, rack, shelf, locker, status, current_holder_id,
                                  reprocessing_status, registered_by, created_at)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Vault A',%s,%s,%s,'in_vault',%s,%s,%s,%s) RETURNING id""",
                        (num, case_id[n], cat, make, model, serial, f"{make} {model} seized for {m['number']}", seal,
                         extra.get("seal_intact", True), faraday, rack, shelf, locker, cus,
                         extra.get("reprocessing_status", "none"), cus, ago(m["created"] - 0.1)))
            ex = cur.fetchone()["id"]
            exhibit_ids[num] = ex
            exhibit_info.append({"n": n, "number": num, "id": ex, "cat": cat, "make": make, "model": model,
                                 "serial": serial, "seal": seal, "t0": m["created"] - 0.1, "i": i})
            ex_count += 1
            loc = f"Vault A / {rack} / {shelf} / {locker}"
            t0 = m["created"] - 0.1
            seal_note = "" if extra.get("seal_intact", True) else " — TAMPER SEAL BROKEN ON ARRIVAL"
            coc(ex, "intake", uid["DFR-201"], cus, loc, f"Received from DEFR at lab intake, seal {seal}{seal_note}", ago(t0))
            holder, status = cus, "in_vault"
            lead = m["lead"]
            examiner = uid[lead] if lead and lead.startswith("DES") else uid["DES-301"]
            if m["status"] in ("Completed", "Released", "In Examination", "Peer Review") and n != 9:
                coc(ex, "check_out", cus, examiner, "Examination Lab 1", "Released to examiner for acquisition", ago(t0 - 1))
                if m["status"] in ("Completed", "Released", "Peer Review") or (n == 6 and i == 2):
                    coc(ex, "check_in", examiner, cus, loc, "Returned to vault after imaging", ago(t0 - 3))
                    if n == 1 and i == 1:  # extra cycle so TC-10 has a rich (5-event) chain
                        coc(ex, "check_out", cus, examiner, "Examination Lab 2", "Re-examination of mailbox artefacts", ago(t0 - 8))
                        coc(ex, "check_in", examiner, cus, loc, "Returned to vault", ago(t0 - 12))
                else:
                    holder, status = examiner, "checked_out"
            if m["status"] == "Released":
                coc(ex, "release", cus, None, "Lab front desk",
                    "Released to investigating officer (CID) on court order — receipt #R-" + str(4400 + n), ago(m["closed"] - 1), cp=False)
                holder, status = None, "released"
            cur.execute("UPDATE exhibits SET current_holder_id = %s, status = %s WHERE id = %s", (holder, status, ex))

    # --- officer work logs (badge stamped exactly as the trigger would)
    wl = 0
    for n, logs in WORKLOGS.items():
        for days, badge, typ, hours, notes, tag in logs:
            cur.execute("""INSERT INTO officer_work_logs (case_id, user_id, badge_number, entry_type, hours, notes, equipment_id, created_at)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (case_id[n], uid[badge], badge, typ, hours, notes, tag and eq[tag], ago(days, hours=2)))
            wl += 1

    # --- peer reviews: finished cases approved; CYB-0007 pending both stages
    for n in [k for k, m in case_meta.items() if m["status"] in ("Completed", "Released")]:
        closed = case_meta[n]["closed"]
        for stage, rev, d in (("technical", "REV-401", 3), ("administrative", "MGR-001", 1)):
            cur.execute("""INSERT INTO peer_reviews (case_id, stage, reviewer_id, decision, comments, assigned_by, assigned_at, decided_at)
                           VALUES (%s,%s,%s,'approved',%s,%s,%s,%s)""",
                        (case_id[n], stage, uid[rev], "Methodology and findings verified." if stage == "technical"
                         else "Report format, case file and CoC complete.", mgr, ago(closed + d + 2), ago(closed + d)))
    for stage, rev in (("technical", "REV-401"), ("administrative", "MGR-001")):
        cur.execute("INSERT INTO peer_reviews (case_id, stage, reviewer_id, assigned_by, assigned_at) VALUES (%s,%s,%s,%s,%s)",
                    (case_id[7], stage, uid[rev], uid["DES-301"], ago(2)))
    for n in [k for k, m in case_meta.items() if m["status"] == "Peer Review" and k != 7]:
        cur.execute("INSERT INTO peer_reviews (case_id, stage, reviewer_id, assigned_by, assigned_at) VALUES (%s,'technical',%s,%s,%s)",
                    (case_id[n], uid["REV-401"], uid[case_meta[n]["lead"]], ago(1.5)))

    seed_teamwork(cur, uid, case_id, case_meta, exhibit_ids)

    # --- nonconforming work: 1 OPEN (broken seal on CYB-0009), 1 historic resolved
    cur.execute("""INSERT INTO nonconforming_work (case_id, exhibit_id, title, description, clause, severity, raised_by, raised_at)
                   VALUES (%s,%s,%s,%s,'7.10','Major',%s,%s)""",
                (case_id[9], exhibit_ids[f"{case_meta[9]['number']}-E01"], "Broken tamper seal at check-in",
                 "Seal TS-20091 on the web-server SSD was found broken when received at intake. Integrity of the exhibit "
                 "prior to lab receipt cannot be confirmed; investigation and customer notification required.", cus, ago(9.9)))
    cur.execute("""INSERT INTO nonconforming_work (case_id, title, description, clause, severity, status, raised_by, raised_at,
                                                   resolution, resolved_by, resolved_at)
                   VALUES (%s,%s,%s,'7.10','Minor','resolved',%s,%s,%s,%s,%s)""",
                (case_id[3], "Acquisition hash not recorded in notes",
                 "Initial exam note omitted the verification hash.", uid["REV-401"], ago(35),
                 "Hash added from imaging log; examiner retrained on note template.", mgr, ago(33)))
    for n, (title, resolution) in HIST_NCW:
        m = case_meta[n]
        raised = m["created"] - 1.5
        cur.execute("""INSERT INTO nonconforming_work (case_id, title, description, clause, severity, status, raised_by, raised_at,
                                                       resolution, resolved_by, resolved_at)
                       VALUES (%s,%s,%s,'7.10','Minor','resolved',%s,%s,%s,%s,%s)""",
                    (case_id[n], title, f"{title} on {m['number']}.", uid["REV-401"], ago(raised), resolution, mgr, ago(raised - 2)))

    # --- seed sample forensic files into the configured store
    files = 0
    try:
        sys.path.insert(0, str(Path(__file__).parent))
        from app.storage import store_upload
        if settings.STORAGE_BACKEND == "minio":
            from app import storage
            for i in range(15):  # MinIO may still be starting on first `docker compose up`
                try:
                    storage._client()
                    break
                except Exception:  # noqa: BLE001
                    storage._minio = None
                    print(f"[seed] waiting for MinIO ({i + 1}/15)")
                    time.sleep(2)
        samples = [(1, "mailbox_rules_export.txt", b"Rule: forward *invoice* -> accounts@p0rtlogistics-pay.example\n" * 20),
                   (3, "ransom_note_sample.txt", b"YOUR FILES ARE ENCRYPTED (synthetic test artefact)\n" * 10),
                   (5, "sms_templates.txt", b"Dear customer, your SIM upgrade is ready. Reply with PIN (synthetic)\n" * 8)]
        for n, name, data in samples:
            st = store_upload(_Upload(name, data, "text/plain"), f"cases/{case_id[n]}")
            uploader = uid[case_meta[n]["lead"]]
            cur.execute("""INSERT INTO evidence_files (case_id, filename, size_bytes, sha256, md5, storage_backend, storage_uri, notes,
                                                       uploaded_by, uploaded_at)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (case_id[n], st["filename"], st["size_bytes"], st["sha256"], st["md5"], st["storage_backend"],
                         st["storage_uri"], "Seeded synthetic artefact", uploader, ago(case_meta[n]["created"] - 3)))
            files += 1
        images = seed_images(cur, uid, case_id, case_meta, exhibit_info)
    except Exception as exc:  # noqa: BLE001
        images = 0
        print(f"[seed] WARNING: could not seed sample files into {settings.STORAGE_BACKEND}: {exc}")

    # --- agency requests (portal); the converted one feeds CYB-0005 and links to its exhibits
    req_n = 0
    for i, r in enumerate(sorted(REQUESTS + historic_requests(case_meta), key=lambda r: -r["days"]), 1):
        num = request_number(r["days"])
        comments = [{"at": ago(d).isoformat(), "by_name": next(u[1] for u in USERS if u[3] == b), "by_badge": b,
                     "role": next(u[2] for u in USERS if u[3] == b), "text": t, "internal": internal}
                    for d, b, t, internal in r["comments"]]
        conv = r["status"] == "converted"
        decided = conv or r["status"] == "rejected"
        cur.execute("""INSERT INTO service_requests (request_number, submitted_by, requesting_agency, officer_name, officer_contact,
                              offence, urgency, discipline, requested_examinations, legal_authority, summary, entities, status, comments,
                              decided_by, decided_at, decision_reason, case_id, converted_by, converted_at, created_at, updated_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (num, uid["REQ-601"], REQ_AGENCY, "Det. Insp. Akosua Frimpong", REQ_CONTACT, r["offence"], r["urgency"],
                     r["discipline"], r["exams"], r["authority"], r["summary"],
                     Jsonb([{"entity_type": t, "value": v, "notes": ""} for t, v in r["entities"]]), r["status"], Jsonb(comments),
                     mgr if decided else None, ago(r["days"] - 0.5) if decided else None, r.get("reason"),
                     case_id[r["case"]] if conv else None,
                     mgr if conv else None, ago(r["days"] - 0.5) if conv else None, ago(r["days"]), ago(r["days"] - 0.5 if decided else 0)))
        rid = cur.fetchone()["id"]
        for j, (cat, make, model, serial, seal) in enumerate(r["items"], 1):
            ex = exhibit_ids.get(f"{case_meta[r['case']]['number']}-E{j:02d}") if conv else None
            cur.execute("""INSERT INTO request_items (request_id, item_no, category, make, model, serial_imei, seal_no, description, exhibit_id)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (rid, j, cat, make, model, serial, seal, f"{make} {model} declared by requesting officer", ex))
        req_n += 1
    cur.execute("SELECT setval('request_number_seq', %s)", (_req_counter.get(NOW.year, 0),))

    cur.execute("ALTER TABLE officer_work_logs ENABLE TRIGGER owl_gate")
    cur.execute("ALTER TABLE case_assignments ENABLE TRIGGER ca_competence")

    court_n = seed_court_reports(cur, uid, case_id)
    audit_n = backfill_audit(cur)

    cur.execute("INSERT INTO audit_log (action, detail) VALUES ('system.seed', %s)",
                (Jsonb({"cases": len(ALL_CASES), "exhibits": ex_count, "work_logs": wl, "files": files, "images": images,
                        "court_reports": court_n, "audit_backfill": audit_n}),))
    conn.commit()
    print(f"[seed] OK — {len(USERS)} users, {len(ALL_CASES)} cases, {req_n} agency requests, {ex_count} exhibits, {wl} work logs, "
          f"{len(EQUIPMENT)} equipment, 1 open NCW, {files} sample files, {images} images, {court_n} court reports, "
          f"{audit_n} audit events.")


COURT_0001 = {
    "instructions": ("On 2026-09-26, Inspector R. Ansah of CID Financial Crimes requested the laboratory to examine a laptop and a USB "
                     "flash drive seized from the offices of the port logistics supplier, to establish how fraudulent payment "
                     "instructions were sent to Harbour Freight Ltd. Legal authority: Search warrant SW/ACC/2026/0811 issued by "
                     "the Circuit Court, Accra, on 2026-09-25."),
    "background": ("Harbour Freight Ltd reported that 14 invoices from a long-standing port logistics supplier had been paid into a "
                   "new bank account over six weeks. The supplier denied sending the payment-change instructions. The supplier's "
                   "office laptop (CYB-2026-0001-E01) and a USB flash drive (CYB-2026-0001-E02) were seized under warrant and "
                   "submitted to the laboratory."),
    "findings": ("1. Exhibit E01 contained a Microsoft Outlook profile for accounts@portlogistics.example. Two inbox rules created on "
                 "2026-08-02 forwarded every message containing the word \"invoice\" to accounts@p0rtlogistics-pay.example and then "
                 "deleted the original from the Sent Items folder.\n\n"
                 "2. Browser history on E01 recorded a sign-in to the mail service from IP address 185.220.101.44 on 2026-08-02 at "
                 "21:14 UTC, outside the employee's working hours; the same address appears in the mail-server audit export.\n\n"
                 "3. Fourteen PDF invoice templates in a folder named \"upd_bank\" on E02 carry the supplier's letterhead with the "
                 "bank details altered to an account that does not belong to the supplier. Their creation times precede each "
                 "fraudulent payment request by between 2 and 26 hours.\n\n"
                 "4. No malware was detected on E01. The inbox rules were created through the webmail interface, which is consistent "
                 "with use of stolen credentials rather than compromise of the laptop itself."),
    "opinion": ("In my opinion the findings strongly support the proposition that the supplier's mailbox was accessed by an unauthorised "
                "party who created forwarding rules to intercept invoice correspondence, and that the altered invoice templates on E02 "
                "were used to prepare the fraudulent payment instructions. The findings do not, on their own, identify the individual "
                "who used the IP address 185.220.101.44, which is associated with an anonymising network."),
    "limitations": ("Mail-server logs older than 90 days had been purged by the provider before the examination. Attribution of the "
                    "IP address is outside the scope of this examination. Opinions are limited to the exhibits listed in this report."),
}


def seed_court_reports(cur, uid, case_id) -> int:
    """One issued report (CYB-…-0001, full workflow through the DB gates) and one draft (CYB-…-0005)."""
    from app import court
    from app.routers.court import issue_report
    users = {}
    cur.execute("SELECT id, full_name, badge_number, role::text AS role FROM users")
    for u in cur.fetchall():
        users[u["badge_number"]] = u

    def ev(rid, badge, action, comment, at, pin=True):
        u = users[badge]
        cur.execute("""INSERT INTO court_report_events (report_id, action, user_id, badge_number, role, pin_verified, comment, at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""", (rid, action, u["id"], badge, u["role"], pin, comment, at))

    # Historic issued reports (numbered in issue order, per calendar year), then the scenario reports
    hist = seed_historic_court_reports(cur, users, uid, case_id, ev, issue_report)

    # Issued report — Business email compromise case
    facts = court.gather_facts(cur, case_id[1], uid["DES-301"])
    swap = {"CYB-2026-0001": facts["case"]["case_number"] if isinstance(facts.get("case"), dict) and facts["case"].get("case_number")
            else CASE_NUMBERS[1],
            "2026-09-26": ago(63).strftime("%Y-%m-%d"), "2026-09-25": ago(64).strftime("%Y-%m-%d"),
            "2026-08-02": ago(100).strftime("%Y-%m-%d")}
    scenario = {}
    for k, v in COURT_0001.items():
        for a, b in swap.items():
            v = v.replace(a, b)
        scenario[k] = v
    content = {**court.default_content(facts), **scenario}
    cur.execute("""INSERT INTO court_reports (report_number, case_id, title, content, author_id, created_at)
                   VALUES (next_court_report_number(), %s, %s, %s, %s, %s) RETURNING id""",
                (case_id[1], "Expert forensic examination report — business email compromise", Jsonb(content), uid["DES-301"], ago(36)))
    r1 = cur.fetchone()["id"]
    ev(r1, "DES-301", "created", "", ago(36), pin=False)
    ev(r1, "DES-301", "edited", "Sections: background, findings, limitations, opinion", ago(34), pin=False)
    cur.execute("UPDATE court_reports SET reviewer_id = %s, status = 'in_review', submitted_at = %s WHERE id = %s",
                (uid["REV-401"], ago(33), r1))
    ev(r1, "DES-301", "submitted", "Examiner signed the report and declaration", ago(33))
    cur.execute("UPDATE court_reports SET status = 'approved', reviewed_at = %s, review_comments = %s WHERE id = %s",
                (ago(32), "Methods appropriate, findings reproduced from the forensic images, opinion supported.", r1))
    ev(r1, "REV-401", "approved", "Methods appropriate, findings reproduced from the forensic images, opinion supported.", ago(32))
    issue_report(cur, users["MGR-001"], r1, at=ago(31))

    # Draft report — SIM-swap case (in examination)
    facts5 = court.gather_facts(cur, case_id[5], uid["DES-301"])
    content5 = {**court.default_content(facts5),
                "background": "Victims reported unauthorised SIM replacements followed by mobile-money withdrawals.",
                "findings": "1. SMS templates impersonating the network operator were recovered from exhibit E01 (Tecno Camon 20).\n\n2. [Analysis of E02 in progress]"}
    cur.execute("""INSERT INTO court_reports (report_number, case_id, title, content, author_id, created_at)
                   VALUES (next_court_report_number(), %s, %s, %s, %s, %s) RETURNING id""",
                (case_id[5], "Expert forensic examination report — SIM-swap syndicate", Jsonb(content5), uid["DES-301"], ago(1)))
    r2 = cur.fetchone()["id"]
    ev(r2, "DES-301", "created", "", ago(1), pin=False)
    return 2 + hist


def seed_historic_court_reports(cur, users, uid, case_id, ev, issue_report) -> int:
    from app import court
    valid = {(b, d) for b, d, _, _, _, exp in CERTS if exp > 0}
    meta = {c[0]: c for c in HIST_CASES}
    picks = [n for n in HIST_COURT if (meta[n][4], meta[n][2]) in valid]
    picks.sort(key=lambda n: -meta[n][7])        # oldest closure first → lowest report number
    per_year: dict = {}
    for n in picks:
        _, title, disc, status, lead, _, created, closed, agency, offence, _ = meta[n]
        issued_days = closed + 2
        y = (NOW - timedelta(days=issued_days)).year
        per_year[y] = per_year.get(y, 0) + 1
        number = f"GPS-CCU-CR-{y}-{per_year[y]:04d}"
        facts = court.gather_facts(cur, case_id[n], uid[lead])
        content = {**court.default_content(facts),
                   "instructions": f"{agency} requested the laboratory to examine the submitted exhibits in connection with an "
                                   f"allegation of {offence.lower()}, and to report any artefacts relevant to that allegation.",
                   "background": f"{title}. The exhibits listed in this report were received at the laboratory under seal and "
                                 f"recorded in the chain of custody.",
                   "findings": "1. Each exhibit was acquired using validated tools through write-protection; acquisition hashes "
                               "were verified.\n\n2. Communications, documents and transaction artefacts relevant to the allegation "
                               "were recovered and are listed in the attached schedule.\n\n3. A timeline of user activity during the "
                               "offence window was reconstructed from the recovered artefacts.",
                   "opinion": "In my opinion the recovered artefacts support the proposition that the exhibits were used in "
                              "connection with the alleged offence. The findings do not, on their own, identify the user of each device.",
                   "limitations": "Opinions are limited to the exhibits listed. Encrypted or deleted data that could not be recovered "
                                  "was not examined."}
        cur.execute("""INSERT INTO court_reports (report_number, case_id, title, content, author_id, created_at)
                       VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
                    (number, case_id[n], f"Expert forensic examination report — {title.split('—')[0].strip().lower()}",
                     Jsonb(content), uid[lead], ago(issued_days + 6)))
        rid = cur.fetchone()["id"]
        ev(rid, lead, "created", "", ago(issued_days + 6), pin=False)
        cur.execute("UPDATE court_reports SET reviewer_id = %s, status = 'in_review', submitted_at = %s WHERE id = %s",
                    (uid["REV-401"], ago(issued_days + 4), rid))
        ev(rid, lead, "submitted", "Examiner signed the report and declaration", ago(issued_days + 4))
        cur.execute("UPDATE court_reports SET status = 'approved', reviewed_at = %s, review_comments = %s WHERE id = %s",
                    (ago(issued_days + 3), "Findings reproduced from the forensic images; opinion supported.", rid))
        ev(rid, "REV-401", "approved", "Findings reproduced from the forensic images; opinion supported.", ago(issued_days + 3))
        issue_report(cur, users["MGR-001"], rid, at=ago(issued_days))
    cur.execute("SELECT setval('court_report_seq', %s, %s)", (max(per_year.get(NOW.year, 0), 1), per_year.get(NOW.year, 0) > 0))
    return len(picks)


def backfill_audit(cur) -> int:
    """Reconstruct the system audit trail for the seeded history, in time order, so the Audit page
    reads like a year of real use (sign-ins, intake, custody, work logs, reviews, reports)."""
    cur.execute("""
        INSERT INTO audit_log (at, user_id, badge_number, role, action, entity_type, entity_id, outcome, detail)
        SELECT at, user_id, badge, role, action, etype, eid, 'success', detail FROM (
          SELECT min(x.at) - interval '25 minutes' AS at, x.user_id, u.badge_number AS badge, u.role::text AS role,
                 'auth.login' AS action, NULL AS etype, NULL AS eid, '{}'::jsonb AS detail
            FROM (SELECT user_id, created_at AS at FROM officer_work_logs
                  UNION ALL SELECT recorded_by, event_at FROM chain_of_custody) x
            JOIN users u ON u.id = x.user_id
           GROUP BY x.user_id, u.badge_number, u.role, date_trunc('day', x.at)
          UNION ALL
          SELECT c.created_at, c.created_by, u.badge_number, u.role::text, 'case.create', 'case', c.id::text,
                 jsonb_build_object('case_number', c.case_number)
            FROM cases c JOIN users u ON u.id = c.created_by
          UNION ALL
          SELECT a.assigned_at, a.assigned_by, u.badge_number, u.role::text,
                 CASE a.assignment WHEN 'lead' THEN 'case.assign_lead' ELSE 'case.assign_support' END, 'case', a.case_id::text,
                 jsonb_build_object('officer', o.badge_number)
            FROM case_assignments a JOIN users u ON u.id = a.assigned_by JOIN users o ON o.id = a.user_id
          UNION ALL
          SELECT e.created_at, e.registered_by, u.badge_number, u.role::text, 'exhibit.register', 'exhibit', e.id::text,
                 jsonb_build_object('exhibit_number', e.exhibit_number)
            FROM exhibits e JOIN users u ON u.id = e.registered_by
          UNION ALL
          SELECT k.event_at, k.recorded_by, u.badge_number, u.role::text, 'custody.' || k.action, 'exhibit', k.exhibit_id::text,
                 jsonb_build_object('coc_id', k.id, 'location', k.location)
            FROM chain_of_custody k JOIN users u ON u.id = k.recorded_by
          UNION ALL
          SELECT w.created_at, w.user_id, w.badge_number, u.role::text, 'worklog.' || w.entry_type, 'case', w.case_id::text,
                 jsonb_build_object('hours', w.hours)
            FROM officer_work_logs w JOIN users u ON u.id = w.user_id
          UNION ALL
          SELECT f.uploaded_at, f.uploaded_by, u.badge_number, u.role::text,
                 CASE WHEN f.content_type LIKE 'image/%%' THEN 'case.image_add' ELSE 'forensics.file_upload' END, 'case', f.case_id::text,
                 jsonb_build_object('file', f.filename, 'sha256', f.sha256)
            FROM evidence_files f JOIN users u ON u.id = f.uploaded_by
          UNION ALL
          SELECT p.decided_at, p.reviewer_id, u.badge_number, u.role::text, 'review.' || p.decision, 'case', p.case_id::text,
                 jsonb_build_object('stage', p.stage)
            FROM peer_reviews p JOIN users u ON u.id = p.reviewer_id WHERE p.decided_at IS NOT NULL
          UNION ALL
          SELECT n.raised_at, n.raised_by, u.badge_number, u.role::text, 'ncw.raise', 'case', n.case_id::text,
                 jsonb_build_object('title', n.title)
            FROM nonconforming_work n JOIN users u ON u.id = n.raised_by
          UNION ALL
          SELECT n.resolved_at, n.resolved_by, u.badge_number, u.role::text, 'ncw.resolve', 'case', n.case_id::text,
                 jsonb_build_object('title', n.title)
            FROM nonconforming_work n JOIN users u ON u.id = n.resolved_by WHERE n.resolved_at IS NOT NULL
          UNION ALL
          SELECT e.at, e.user_id, e.badge_number, e.role, 'court.' || e.action, 'court_report', e.report_id::text,
                 jsonb_build_object('report_number', r.report_number)
            FROM court_report_events e JOIN court_reports r ON r.id = e.report_id
          UNION ALL
          SELECT m.created_at, m.user_id, m.badge_number, u.role::text, 'team.' || m.kind, 'case', m.case_id::text,
                 jsonb_build_object('message_id', m.id)
            FROM case_messages m JOIN users u ON u.id = m.user_id
          UNION ALL
          SELECT t.created_at, t.created_by, u.badge_number, u.role::text, 'team.task_create', 'case', t.case_id::text,
                 jsonb_build_object('task_id', t.id, 'title', t.title)
            FROM exhibit_tasks t JOIN users u ON u.id = t.created_by          UNION ALL
          SELECT s.created_at, s.submitted_by, u.badge_number, u.role::text, 'request.submit', 'service_request', s.id::text,
                 jsonb_build_object('request_number', s.request_number)
            FROM service_requests s JOIN users u ON u.id = s.submitted_by
          UNION ALL
          SELECT s.decided_at, s.decided_by, u.badge_number, u.role::text,
                 CASE s.status WHEN 'converted' THEN 'request.convert' ELSE 'request.' || s.status END, 'service_request', s.id::text,
                 jsonb_build_object('request_number', s.request_number)
            FROM service_requests s JOIN users u ON u.id = s.decided_by WHERE s.decided_at IS NOT NULL
        ) t WHERE at <= now() ORDER BY at""")
    return cur.rowcount


def main() -> None:
    conn = connect()
    if "--if-empty" in sys.argv:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('cims.users') IS NOT NULL AS present")
            if cur.fetchone()["present"]:
                cur.execute("SELECT count(*) AS n FROM cims.users")
                if cur.fetchone()["n"] > 0:
                    print("[seed] database already seeded — skipping (run `python seed_local.py` to reset)")
                    return
        conn.rollback()
    seed(conn)
    conn.close()


if __name__ == "__main__":
    main()
