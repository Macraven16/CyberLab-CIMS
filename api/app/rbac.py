"""Role-based access control matrix (least privilege)."""

ROLE_LABELS = {
    "LAB_MANAGER": "Lab Manager",
    "CUSTODIAN": "Evidence Custodian",
    "DEFR": "DEFR (First Responder)",
    "DES": "DES (Forensic Examiner)",
    "REVIEWER": "Technical / Peer Reviewer",
    "AUDITOR": "System Auditor",
    "REQUESTER": "Requesting Officer (External Agency)",
}

PERMS: dict[str, set[str]] = {
    "LAB_MANAGER": {
        "command.read", "cases.read_all", "cases.create", "cases.assign", "cases.status",
        "worklog.read", "worklog.create", "entities.write",
        "exhibits.read", "exhibits.write", "custody.read", "custody.write", "custody.verify",
        "forensics.read", "forensics.write", "quality.read", "quality.manage",
        "review.assign", "review.submit", "ncw.create", "ncw.resolve",
        "audit.read", "analytics.read", "users.read",
        "requests.read_all", "requests.triage", "requests.decide", "requests.convert",
        "court.read", "court.draft", "court.authorize",
    },
    "CUSTODIAN": {
        "cases.read_basic", "exhibits.read", "exhibits.write",
        "custody.read", "custody.write", "custody.verify", "users.read",
        "requests.items",  # sees declared items of converted requests so intake can link them
    },
    "DEFR": {
        "cases.read_assigned", "cases.create", "worklog.read", "worklog.create", "entities.write",
        "exhibits.read", "custody.read", "custody.write", "users.read",
    },
    "DES": {
        "cases.read_assigned", "cases.create", "worklog.read", "worklog.create", "entities.write",
        "exhibits.read", "custody.read", "custody.write",
        "forensics.read", "forensics.write", "quality.read", "review.submit", "ncw.create", "users.read",
        "court.read", "court.draft", "court.review",
    },
    "REVIEWER": {
        "cases.read_review", "worklog.read", "exhibits.read", "custody.read",
        "forensics.read", "quality.read", "review.decide", "ncw.create", "users.read",
        "court.read", "court.review",
    },
    "AUDITOR": {
        "cases.read_all", "worklog.read", "exhibits.read", "custody.read", "custody.verify",
        "quality.read", "audit.read", "analytics.read", "users.read", "requests.read_all",
        "court.read",
    },
    # External investigating officer: submits requests and tracks only their own.
    # No case, exhibit, custody or findings permissions at all.
    "REQUESTER": {"requests.submit", "requests.read_own"},
}

# Navigation modules and the permission(s) that unlock each one
MODULES = [
    ("command", "Command Centre", {"command.read"}),
    ("requests", "Agency Requests", {"requests.submit", "requests.read_own", "requests.read_all"}),
    ("cases", "Case Management", {"cases.read_all", "cases.read_basic", "cases.read_assigned", "cases.read_review"}),
    ("evidence", "Evidence & Vault", {"exhibits.read"}),
    ("custody", "Chain of Custody", {"custody.read"}),
    ("forensics", "Forensic Modules", {"forensics.read"}),
    ("court", "Court Reports", {"court.read"}),
    ("quality", "Quality (ISO 17025)", {"quality.read"}),
    ("audit", "Audit & Analytics", {"audit.read", "analytics.read"}),
]


def perms_for(role: str) -> set[str]:
    return PERMS.get(role, set())


def modules_for(role: str) -> list[dict]:
    p = perms_for(role)
    return [{"key": k, "label": label} for k, label, need in MODULES if p & need]
