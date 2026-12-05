"""Twelve months of synthetic laboratory history for the demo database.

Produces case specs in the same shapes seed_local.py already uses (CASES / ENTITIES / EXHIBITS /
WORKLOGS), so every historic record goes through the same insert path, custody hash chain and
peer-review rules as the hand-written scenario cases. Deterministic: the same seed always gives
the same lab history (relative to today's date).

All names, numbers, devices and identifiers are fictitious.
"""
import random

RNG_SEED = 2026

# Extra laboratory staff so the roster and workload charts look like a working unit.
EXTRA_USERS = [
    ("des.nana@cyberlab.local", "Nana Akua Sarpong", "DES", "DES-303", "3303"),
    ("des.kojo@cyberlab.local", "Kojo Ampofo", "DES", "DES-304", "3304"),
    ("defr.esi@cyberlab.local", "Esi Quansah", "DEFR", "DFR-202", "2202"),
]
EXTRA_CERTS = [
    ("DES-303", "mobile", "Cellebrite Certified Operator (CCO)", "Cellebrite", 280, 450),
    ("DES-303", "cloud", "Magnet Certified Forensics Examiner (MCFE)", "Magnet Forensics", 210, 520),
    ("DES-304", "computer", "Certified Forensic Computer Examiner (CFCE)", "IACIS", 500, 230),
    ("DES-304", "network", "GIAC Network Forensic Analyst (GNFA)", "GIAC", 330, 400),
    ("DFR-202", "computer", "ISO/IEC 27037 Digital Evidence First Responder", "National Cyber Academy", 260, 105),
]
EXTRA_EQUIPMENT = [
    ("WB-003", "Hardware write-blocker (PCIe/M.2)", "write_blocker", "Tableau TX1 Forensic Imager", "TX1-40211", 120, 245),
    ("MK-002", "Mobile extraction toolkit", "mobile_kit", "MSAB XRY Kiosk", "XRY-80315", 95, 270),
    ("WS-002", "Forensic workstation", "workstation", "SUMURI TALINO KA-601", "TAL-11820", 40, 325),
    ("WS-003", "Network forensics workstation", "workstation", "Dell Precision 7960 + Garland network TAP", "GT-55021", 300, 65),
]

# Which examiners take which disciplines (lead), and who supports in the field
LEADS = {
    "mobile": ["DES-301", "DES-303", "DES-302"],
    "computer": ["DES-302", "DES-304", "DES-301"],
    "network": ["DES-304", "DES-301"],
    "cloud": ["DES-303", "DES-301"],
}
FIELD = ["DFR-201", "DFR-202"]
ACQ_KIT = {"mobile": ["MK-001", "MK-002"], "computer": ["WB-001", "WB-003", "IM-001"],
           "network": ["WS-001", "WS-003"], "cloud": ["WS-001", "WS-002"]}

TOWNS = ["Accra", "Kumasi", "Tamale", "Takoradi", "Cape Coast", "Ho", "Koforidua", "Sunyani", "Tema", "Bolgatanga",
         "Kasoa", "Madina", "Obuasi", "Techiman", "Wa"]
AGENCIES = ["CID Financial Crimes", "CID Fraud Unit", "Regional Police Command", "Economic & Organised Crime Office",
            "National CERT", "Domestic Violence Unit", "Narcotics Control", "Bank Fraud Desk Referral",
            "Anti-Human Trafficking Unit", "Telecom Regulator Referral", "Child Protection Unit"]

# discipline -> (title template, offence, priority weights)
TEMPLATES = {
    "mobile": [
        ("Mobile-money fraud — {town} agent network", "Mobile-money fraud"),
        ("WhatsApp impersonation scam — {town}", "Obtaining by deception"),
        ("Sextortion complaint — seized handset ({town})", "Extortion"),
        ("Armed robbery suspect's phone — {town}", "Robbery"),
        ("Fake recruitment agency — {town}", "Human trafficking"),
        ("Threatening messages to a public official", "Offensive conduct"),
        ("Drug supply chats — {town} arrests", "Drug trafficking"),
        ("Child exploitation material report — {town}", "Child sexual abuse material"),
    ],
    "computer": [
        ("Business email compromise — {town} importer", "Fraud by false pretences"),
        ("Forged land documents — {town} lands office", "Forgery"),
        ("Payroll ghost names — {town} district assembly", "Stealing"),
        ("Cheque fraud ring — {town}", "Forgery"),
        ("Online shopping scam — seized laptop ({town})", "Obtaining by deception"),
        ("Exam paper leak — {town} printing contractor", "Unlawful disclosure"),
        ("Counterfeit currency templates — {town}", "Counterfeiting"),
    ],
    "network": [
        ("Website defacement — {town} municipal portal", "Unauthorised modification"),
        ("Ransomware attack — {town} clinic", "Unauthorised access"),
        ("DDoS on a mobile-money gateway", "Interference with a computer system"),
        ("Hotel Wi-Fi data interception — {town}", "Unlawful interception"),
    ],
    "cloud": [
        ("Cloud mailbox takeover — {town} SME", "Account takeover"),
        ("Social-media account hijack — public figure", "Unauthorised access"),
        ("Crypto exchange account fraud — {town}", "Investment fraud"),
        ("Leaked customer database on cloud storage", "Unlawful data disclosure"),
    ],
}

DEVICES = {
    "mobile": [("smartphone", "Tecno", "Spark 10"), ("smartphone", "Samsung", "Galaxy A15"), ("smartphone", "Infinix", "Note 30"),
               ("smartphone", "itel", "P40"), ("smartphone", "Apple", "iPhone 11"), ("smartphone", "Samsung", "Galaxy S21"),
               ("sim_card", "MTN", "SIM"), ("sim_card", "Telecel", "SIM"), ("memory_card", "SanDisk", "microSD 64GB"),
               ("tablet", "Samsung", "Galaxy Tab A8")],
    "computer": [("laptop", "HP", "ProBook 440 G9"), ("laptop", "Dell", "Latitude 3420"), ("laptop", "Lenovo", "IdeaPad 3"),
                 ("desktop", "HP", "ProDesk 400 G7"), ("hdd", "Seagate", "Barracuda 1TB"), ("usb", "SanDisk", "Cruzer 32GB"),
                 ("ssd", "Kingston", "A400 480GB")],
    "network": [("ssd", "Samsung", "980 PRO 1TB"), ("hdd", "Western Digital", "Red Plus 4TB"), ("desktop", "Dell", "PowerEdge T150"),
                ("usb", "Kingston", "DataTraveler 64GB")],
    "cloud": [("laptop", "Apple", "MacBook Air M2"), ("smartphone", "Samsung", "Galaxy A34"), ("laptop", "HP", "Pavilion 15"),
              ("usb", "Transcend", "JetFlash 64GB")],
}

NOTES = {
    "mobile": ["Logical and file-system extraction completed; hash of extraction report recorded.",
               "Recovered chat threads, call logs and mobile-money SMS confirmations.",
               "Contacts and messaging artefacts cross-referenced with complainant statements.",
               "Deleted SQLite records carved from messaging database.",
               "Location history and Wi-Fi connection records exported for timeline."],
    "computer": ["E01 image acquired through write-blocker; source and image SHA-256 match.",
                 "Recovered document templates and revision history from user profile.",
                 "Email artefacts parsed; forwarding rules and sent items reviewed.",
                 "Browser history and downloads timeline built for the offence window.",
                 "Registry and USB device history show the seized drive connected on key dates."],
    "network": ["Server disk imaged; web and authentication logs preserved.",
                "Attacker IP addresses and user agents extracted from access logs.",
                "Malware sample hashed and isolated; indicators shared with CERT.",
                "Lateral movement reconstructed from Windows event logs."],
    "cloud": ["Provider data returned under production order; package hashed on receipt.",
              "Sign-in logs show access from foreign IP addresses during the offence window.",
              "Mail forwarding and recovery-option changes identified.",
              "Device tokens and session artefacts recovered from the seized laptop."],
}
ENTITY_POOL = {
    "mobile": ["phone", "suspect", "victim"], "computer": ["email", "suspect", "victim"],
    "network": ["ip_address", "domain", "suspect"], "cloud": ["email", "ip_address", "crypto_wallet"],
}
SUSPECTS = ["K. Boateng", "A. Mensah", "Y. Ofori", "S. Nkrumah", "E. Agyei", "F. Amponsah", "R. Lartey", "J. Addo",
            "M. Ansah", "P. Danquah", "Unknown suspect (alias 'Chairman')", "Unknown suspect (alias 'Big Sister')"]


def _pick_weighted(rng, items):
    total = sum(w for _, w in items)
    x = rng.uniform(0, total)
    for v, w in items:
        x -= w
        if x <= 0:
            return v
    return items[-1][0]


def _entity(rng, etype):
    if etype == "phone":
        return f"+233 {rng.choice(['20', '24', '26', '27', '50', '54', '55', '59'])} 000 {rng.randint(1000, 9999)}"
    if etype == "email":
        return f"{rng.choice(['accounts', 'info', 'payments', 'admin', 'support'])}{rng.randint(10, 99)}@{rng.choice(['mailbox', 'securepay', 'gh-trade', 'quickmail'])}.example"
    if etype == "ip_address":
        return f"{rng.choice([41, 45, 102, 154, 185, 196, 197])}.{rng.randint(1, 254)}.{rng.randint(1, 254)}.{rng.randint(1, 254)}"
    if etype == "domain":
        return f"{rng.choice(['secure', 'portal', 'verify', 'update'])}-{rng.choice(['login', 'gov', 'bank', 'pay'])}{rng.randint(1, 99)}.example"
    if etype == "crypto_wallet":
        return "T" + "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz123456789") for _ in range(33))
    if etype == "suspect":
        return rng.choice(SUSPECTS)
    return f"Complainant #{rng.choice('ABCDEFGH')}-{rng.randint(100, 999)}"


def _serial(rng, cat):
    if cat in ("smartphone", "tablet"):
        return f"IMEI 35{rng.randint(10**12, 10**13 - 1)}"
    if cat == "sim_card":
        return f"8923{rng.randint(10**14, 10**15 - 1)}"
    return f"{rng.choice('ABCDEFGHKLMNPRSTVWXZ')}{rng.choice('ABCDEFGHKLMNPRSTVWXZ')}{rng.randint(10000, 99999)}-{rng.randint(100, 999)}"


def build(first_n: int = 101):
    """Returns (cases, entities, exhibits, worklogs, ncw, court_candidates)."""
    rng = random.Random(RNG_SEED)
    cases, entities, exhibits, worklogs, ncw, court = [], {}, {}, {}, [], []
    n = first_n
    locker = 20

    # ~7 cases a month for the last year, finished ones older than ~5 weeks; plus a few current ones
    plan = []
    day = 365
    while day > 70:
        plan.append(day)
        day -= rng.uniform(2.5, 6.5)
    current = [rng.uniform(18, 60) for _ in range(7)]

    for created in plan + current:
        disc = _pick_weighted(rng, [("mobile", 45), ("computer", 30), ("network", 10), ("cloud", 15)])
        title_t, offence = rng.choice(TEMPLATES[disc])
        town = rng.choice(TOWNS)
        title = title_t.format(town=town)
        agency = rng.choice(AGENCIES)
        if "child" in offence.lower():
            agency = "Child Protection Unit"
        prio = _pick_weighted(rng, [("Normal", 50), ("High", 35), ("Urgent", 12), ("Low", 3)])
        lead = rng.choice(LEADS[disc])
        # DES-302's mobile certificate lapsed recently: keep their mobile work in the past, as in the scenario
        if lead == "DES-302" and disc == "mobile" and created < 120:
            lead = "DES-303"
        supports = [rng.choice(FIELD)] if rng.random() < 0.55 else []
        historic = created in plan
        if historic:
            turnaround = rng.uniform(9, 58) * (0.7 if prio == "Urgent" else 1.0)
            closed = max(created - turnaround, 36 + rng.uniform(0, 4))
            status = "Released" if rng.random() < 0.6 else "Completed"
        else:
            closed = None
            status = _pick_weighted(rng, [("In Examination", 70), ("Peer Review", 15), ("Queued", 15)])
            if status == "Queued":
                lead, supports = None, []
        cases.append((n, title, disc, status, lead, supports, round(created, 2), closed and round(closed, 2), agency, offence, prio))

        etypes = rng.sample(ENTITY_POOL[disc], k=rng.randint(1, 3))
        entities[n] = [(t, _entity(rng, t)) for t in etypes]

        items = []
        for _ in range(rng.choices([1, 2, 3], weights=[45, 40, 15])[0]):
            cat, make, model = rng.choice(DEVICES[disc])
            locker += 1
            items.append((cat, make, model, _serial(rng, cat), f"Rack {3 + locker // 40}", rng.choice(["Shelf A", "Shelf B", "Shelf C"]),
                          f"Locker {locker:03d}" if cat not in ("smartphone", "tablet") else f"Faraday F{5 + locker % 12}", {}))
        exhibits[n] = items

        logs = []
        end = closed if closed else max(1.5, created - rng.uniform(5, 20))
        span = created - end
        if supports:
            logs.append((created - 0.3, supports[0], "field_update", round(rng.uniform(1.5, 5), 1),
                         f"Exhibits seized at {town} under warrant; photographed in situ and sealed.", None))
        if lead:
            logs.append((created - min(2, span * 0.1), lead, "acquisition", round(rng.uniform(1.5, 5), 1),
                         rng.choice(NOTES[disc][:2]), rng.choice(ACQ_KIT[disc])))
            for k in range(rng.randint(1, 3)):
                at = created - span * (0.3 + 0.2 * k) - rng.uniform(0, 1)
                logs.append((at, lead, "exam_note", round(rng.uniform(2, 7.5), 1), rng.choice(NOTES[disc]), None))
            if historic:
                logs.append((end + 3, lead, "work_update", round(rng.uniform(2, 4), 1),
                             "Examination report drafted and submitted for technical and administrative review.", None))
            elif status == "Peer Review":
                logs.append((rng.uniform(1, 4), lead, "work_update", 1.5, "Final report submitted for peer review.", None))
            else:
                logs.append((rng.uniform(0.2, 3.5), lead, "work_update", round(rng.uniform(1, 3.5), 1),
                             rng.choice(["Parsing in progress; interim findings shared with investigator.",
                                         "Awaiting provider response to production order.",
                                         "Correlating artefacts with complainant timeline."]), None))
        worklogs[n] = [(round(d, 2), b, t, h, txt, tag) for d, b, t, h, txt, tag in logs if d > 0]

        if historic and rng.random() < 0.07:
            ncw.append((n, rng.choice([("Exhibit label mismatch at intake", "Exhibit label did not match the submission form; corrected after confirming with the submitting officer."),
                                        ("Work note missing tool version", "Acquisition note omitted the extraction tool version; added from tool log and template updated."),
                                        ("Custody signature late", "Handover recorded 40 minutes after physical transfer; staff reminded to record in real time.")])))
        if historic and lead in ("DES-301", "DES-303", "DES-304") and rng.random() < 0.25:
            court.append(n)
        n += 1
    return cases, entities, exhibits, worklogs, ncw, court
