#!/usr/bin/env python3
"""Automated run of the PRD Section 7 local acceptance suite (TC-01 … TC-10)
plus TC-11, the agency request portal (requester → Lab Manager → case → intake),
and TC-12, court-ready expert reports (draft → review → issue → public verification → amendment).

    python3 scripts/acceptance_test.py              # resets + reseeds first, then runs all tests
    python3 scripts/acceptance_test.py --no-reset   # run against current data
    CIMS_API=http://localhost:8001 python3 scripts/acceptance_test.py   # another API instance

Needs only the Python standard library and a running stack with TEST_MODE=true.
"""
import json
import os
import sys
import urllib.error
import urllib.request

API = os.getenv("CIMS_API", "http://localhost:8000")
PINS = {"MGR-001": "1001", "CUS-101": "1101", "DFR-201": "2201", "DES-301": "3301", "DES-302": "3302", "REV-401": "4401", "REQ-601": "6601"}
results: list[tuple[str, bool, str]] = []



# The hand-written scenario cases the test cases exercise (seed_local.CASES), by their original scenario number
SCENARIO = {
    "0001": "Business email compromise — port logistics supplier", "0002": "WhatsApp sextortion complaint — handset review",
    "0003": "Ransomware intrusion — district hospital", "0004": "Online romance scam — seized laptop",
    "0005": "Mobile-money SIM-swap syndicate", "0006": "Crypto investment fraud — seized laptop",
    "0007": "Insider data theft — telecom employee", "0008": "Cyber-stalking — seized handset",
    "0009": "Government website defacement", "0010": "Phishing kit hosting — reported domain",
    "0011": "Cloud account takeover — SME payroll", "0012": "Narcotics communications — locked handsets",
}

def call(method, path, token=None, body=None, raw=False):
    req = urllib.request.Request(API + path, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data, timeout=120) as r:
            payload = r.read()
            return r.status, (payload if raw else json.loads(payload or b"null")), dict(r.headers)
    except urllib.error.HTTPError as e:
        payload = e.read()
        try:
            return e.code, json.loads(payload), dict(e.headers)
        except Exception:  # noqa: BLE001
            return e.code, payload.decode(errors="replace"), dict(e.headers)


def login(email):
    s, d, _ = call("POST", "/api/test/switch", body={"email": email})
    assert s == 200, f"role switch failed for {email}: {s} {d}"
    return d["token"], d["user"]


def check(tc, ok, detail):
    results.append((tc, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {tc}: {detail}")


def code(d):
    return d.get("detail", {}).get("code") if isinstance(d, dict) and isinstance(d.get("detail"), dict) else None


def upload(path, filename, data: bytes):
    """multipart/form-data POST with a single 'file' field (stdlib only, no auth — public endpoint)."""
    boundary = "----cims" + str(len(data))
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            f"Content-Type: application/pdf\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(API + path, data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def main():
    s, cfg, _ = call("GET", "/api/config")
    if s != 200 or not cfg.get("test_mode"):
        sys.exit("API not reachable on :8000 or TEST_MODE is off")
    mgr, _ = login("manager@cyberlab.local")
    if "--no-reset" not in sys.argv:
        print("Resetting & reseeding local database …")
        s, d, _ = call("POST", "/api/test/reset", mgr)
        assert s == 200, d
        mgr, _ = login("manager@cyberlab.local")

    cus, _ = login("custodian@cyberlab.local")
    ama, ama_u = login("des.ama@cyberlab.local")
    kwame, kwame_u = login("des.kwame@cyberlab.local")
    _, cases, _ = call("GET", "/api/cases", mgr)
    # Case numbers follow date of receipt (12 months of history), so address the scenario cases by title
    by_title = {c["title"]: c for c in cases}
    by_num = {k: by_title[t] for k, t in SCENARIO.items()}
    _, users, _ = call("GET", "/api/users", mgr)
    uid = {u["badge_number"]: u["id"] for u in users}

    print("\nTC-01 Manager status & roster visibility")
    s, cc, _ = call("GET", "/api/command/summary", mgr)
    k = cc["kpis"]
    grouped = {g: sum(n for st, n in cc["by_status"].items() if st in sts) for g, sts in
               (("Finished", ("Completed", "Released")), ("Ongoing", ("In Examination", "Peer Review")),
                ("Pending", ("Intake", "Queued", "Pending Reprocessing")))}
    check("TC-01", s == 200 and all(k[g] == grouped[g] for g in grouped) and k["Finished"] >= 4 and k["Ongoing"] >= 5 and k["Pending"] >= 3,
          f"Finished/Ongoing/Pending = {k['Finished']}/{k['Ongoing']}/{k['Pending']} (matches case statuses)")
    badges = {o["badge_number"]: o for o in cc["roster"]}
    check("TC-01", {"DFR-201", "DES-301", "DES-302"} <= set(badges) and all(o["latest_log"] for o in badges.values()),
          f"roster lists {sorted(badges)} each with latest work-log timestamp")
    check("TC-01", len(cc["stale_cases"]) >= 2, f"{len(cc['stale_cases'])} stale ongoing cases flagged (>5 days)")

    print("\nTC-02 RBAC least-privilege isolation (custodian)")
    _, me, _ = call("GET", "/api/auth/me", cus)
    mods = {m["key"] for m in me["modules"]}
    check("TC-02", not mods & {"forensics", "quality", "audit", "command"}, f"custodian navigation = {sorted(mods)}")
    for path in ("/api/forensics/files", "/api/forensics/notes", f"/api/cases/{by_num['0005']['id']}/worklogs", "/api/audit/log"):
        s, d, _ = call("GET", path, cus)
        check("TC-02", s == 403, f"GET {path} → HTTP {s}")

    print("\nTC-03 Officer work logging (des.ama)")
    _, mine, _ = call("GET", "/api/cases?mine=true", ama)
    target = next(c for c in mine if c["id"] == by_num["0005"]["id"])
    s, log, _ = call("POST", f"/api/cases/{target['id']}/worklogs", ama,
                     {"entry_type": "work_update", "hours": 2.5, "notes": "TC-03 acceptance: parsed Infinix SMS database."})
    check("TC-03", s == 201 and log["badge_number"] == "DES-301", f"HTTP {s}, stamped badge {log.get('badge_number')} at {log.get('created_at')}")
    _, cc2, _ = call("GET", "/api/command/summary", mgr)
    check("TC-03", cc2["recent_logs"][0]["id"] == log.get("id"),
          "entry appears immediately at the top of the Command Centre feed")

    print("\nTC-04 Case reassignment audit (DES-301 → DFR-201)")
    reason = "TC-04 acceptance: DES-301 reallocated to urgent case"
    s, d, _ = call("POST", f"/api/cases/{target['id']}/reassign", mgr, {"new_user_id": uid["DFR-201"], "reason": reason})
    _, c, _ = call("GET", f"/api/cases/{target['id']}", mgr)
    old = [a for a in c["assignments"] if a["badge_number"] == "DES-301" and a["assignment"] == "lead"]
    new = [a for a in c["assignments"] if a["badge_number"] == "DFR-201" and a["assignment"] == "lead" and not a["ended_at"]]
    check("TC-04", s == 200 and c["lead_badge"] == "DFR-201", f"lead is now {c['lead_badge']}")
    check("TC-04", bool(old and old[0]["ended_at"] and reason in old[0]["end_reason"] and new and new[0]["reason"] == reason),
          f"case_assignments keeps old row (ended, reason) + new row — {len(c['assignments'])} history rows")

    print("\nTC-05 Dual-party CoC handoff & hash chain")
    _, exs, _ = call("GET", "/api/exhibits", cus)
    ex = next(e for e in exs if e["status"] == "in_vault" and e["exhibit_number"] == by_num["0007"]["case_number"] + "-E01")
    _, before, _ = call("GET", f"/api/exhibits/{ex['id']}/custody", cus)
    s, d, _ = call("POST", f"/api/exhibits/{ex['id']}/custody", cus,
                   {"action": "transfer", "to_user_id": uid["DES-301"], "releasing_pin": "0000", "receiving_pin": "3301", "scanned_code": ex["exhibit_number"]})
    check("TC-05", s == 422 and code(d) == "PIN_FAILED", f"wrong releasing PIN rejected (HTTP {s} {code(d)})")
    s, row, _ = call("POST", f"/api/exhibits/{ex['id']}/custody", cus,
                     {"action": "transfer", "to_user_id": uid["DES-301"], "releasing_pin": "1101", "receiving_pin": "3301",
                      "scanned_code": ex["exhibit_number"], "notes": "TC-05 acceptance handoff"})
    check("TC-05", s == 201 and row["prev_row_hash"] == before["events"][-1]["row_hash"],
          f"new row #{row.get('id')} prev_row_hash == prior row_hash {before['events'][-1]['row_hash'][:16]}…")
    _, after, _ = call("GET", f"/api/exhibits/{ex['id']}/custody", cus)
    check("TC-05", after["verified"] and len(after["events"]) == len(before["events"]) + 1, "chain shows 'Hash Chain Verified'")

    print("\nTC-06 Tamper detection & immutability")
    s, d, _ = call("POST", "/api/test/immutability-probe", mgr)
    for r in d["results"]:
        check("TC-06", r["rejected"], f"{r['operation']} as {r['db_user']} rejected — {r.get('sqlstate')} {(r.get('error') or '')[:90]}")

    print("\nTC-07 ISO 17025 Clause 6.2 block (des.kwame, expired mobile cert)")
    s, d, _ = call("POST", f"/api/cases/{target['id']}/assign", mgr,
                   {"user_id": uid["DES-302"], "assignment": "support", "reason": "TC-07 attempt"})
    check("TC-07", s == 409 and code(d) == "ISO17025_6_2", f"assign to mobile case → HTTP {s} {code(d)}: {d.get('detail', {}).get('message', '')[:80]}")
    c8 = by_num["0008"]
    s, d, _ = call("POST", f"/api/cases/{c8['id']}/worklogs", kwame, {"entry_type": "exam_note", "hours": 1, "notes": "TC-07 exam note"})
    check("TC-07", s == 409 and code(d) == "ISO17025_6_2", f"exam note on {c8['case_number']} → HTTP {s} {code(d)}")
    s, d, _ = call("POST", f"/api/cases/{c8['id']}/submit-review", kwame,
                   {"technical_reviewer_id": uid["REV-401"], "administrative_reviewer_id": uid["MGR-001"]})
    check("TC-07", s == 409 and code(d) == "ISO17025_6_2", f"report submission → HTTP {s} {code(d)}")

    print("\nTC-08 ISO 17025 Clause 6.4/6.5 block (WB-004)")
    _, eq, _ = call("GET", "/api/quality/equipment", ama)
    tag = {q["asset_tag"]: q["id"] for q in eq}
    c6 = by_num["0006"]
    s, d, _ = call("POST", f"/api/cases/{c6['id']}/worklogs", ama, {"entry_type": "acquisition", "hours": 1.5, "notes": "TC-08 imaging", "equipment_id": tag["WB-004"]})
    check("TC-08", s == 409 and code(d) == "ISO17025_6_4", f"acquisition with WB-004 → HTTP {s} {code(d)}")
    s, d, _ = call("POST", f"/api/cases/{c6['id']}/worklogs", ama, {"entry_type": "acquisition", "hours": 1.5, "notes": "TC-08 imaging", "equipment_id": tag["WB-001"]})
    check("TC-08", s == 201, f"same acquisition with calibrated WB-001 → HTTP {s}")

    print("\nTC-09 Peer review impartiality & NCW closure block")
    c7 = by_num["0007"]
    s, d, _ = call("POST", f"/api/cases/{c7['id']}/reviewers", mgr, {"stage": "technical", "reviewer_id": uid["DES-301"]})
    check("TC-09", s == 409 and code(d) == "ISO17025_IMPARTIALITY", f"des.ama as technical reviewer of own exam → HTTP {s} {code(d)}")
    c9 = by_num["0009"]
    s, d, _ = call("POST", f"/api/cases/{c9['id']}/status", mgr, {"status": "Released"})
    check("TC-09", s == 409 and code(d) == "ISO17025_7_10", f"close {c9['case_number']} with open NCW → HTTP {s} {code(d)}")
    _, ncw, _ = call("GET", "/api/quality/ncw", mgr)
    open_ncw = next(n for n in ncw if n["status"] == "open" and n["case_id"] == c9["id"])
    call("POST", f"/api/quality/ncw/{open_ncw['id']}/resolve", mgr, {"resolution": "TC-09: seal break documented, customer notified, exhibit re-hashed."})
    s, d, _ = call("POST", f"/api/cases/{c9['id']}/status", mgr, {"status": "Released"})
    check("TC-09", s == 200, f"after Lab Manager resolves NCW, closure allowed → HTTP {s}")

    print("\nTC-10 Court-ready PDF export")
    e1 = next(e for e in exs if e["exhibit_number"] == by_num["0001"]["case_number"] + "-E01")
    s, pdf, hdr = call("GET", f"/api/exhibits/{e1['id']}/custody.pdf", mgr, raw=True)
    _, tl, _ = call("GET", f"/api/exhibits/{e1['id']}/custody", mgr)
    check("TC-10", s == 200 and pdf[:4] == b"%PDF" and len(tl["events"]) >= 3,
          f"{hdr.get('content-disposition') or hdr.get('Content-Disposition')} · {len(pdf):,} bytes · {len(tl['events'])} custody events")

    print("\nTC-11 Agency request portal (requester → Lab Manager → case → intake)")
    req, _ = login("requester@cyberlab.local")
    _, me, _ = call("GET", "/api/auth/me", req)
    check("TC-11", [m["key"] for m in me["modules"]] == ["requests"], f"requester navigation = {[m['key'] for m in me['modules']]}")
    blocked = [(p, call("GET", p, req)[0]) for p in ("/api/cases", "/api/exhibits", "/api/forensics/files", "/api/audit/log")]
    check("TC-11", all(st == 403 for _, st in blocked), "requester blocked from " + ", ".join(f"{p} ({st})" for p, st in blocked))
    _, seeded, _ = call("GET", "/api/requests", req)
    check("TC-11", {r["status"] for r in seeded} >= {"submitted", "triaged", "converted"} and all("case_status" not in r for r in seeded),
          f"requester sees own {len(seeded)} seeded requests ({', '.join(sorted({r['status'] for r in seeded}))}), status group only")
    s, new, _ = call("POST", "/api/requests", req, {
        "requesting_agency": "CID Financial Crimes", "officer_name": "Det. Insp. Akosua Frimpong", "officer_contact": "+233 30 000 4471",
        "offence": "TC-11 romance scam", "urgency": "High", "discipline": "mobile",
        "requested_examinations": "Extract chat history and payment screenshots", "legal_authority": "SW/ACC/2026/TC11",
        "items": [{"category": "smartphone", "make": "Samsung", "model": "Galaxy A34", "serial_imei": "IMEI 350000000000111", "seal_no": "TS-TC11-1"},
                  {"category": "sim_card", "make": "MTN", "serial_imei": "8923301000000000111"}],
        "entities": [{"entity_type": "suspect", "value": "TC-11 suspect"}, {"entity_type": "phone", "value": "+233 20 000 1111"}]})
    check("TC-11", s == 201 and new["status"] == "submitted" and new["request_number"].startswith("REQ-"),
          f"requester submits {new.get('request_number')} → HTTP {s} ({new.get('status')})")
    rid = new["id"]
    s, d, _ = call("POST", f"/api/requests/{rid}/convert", req, {})
    check("TC-11", s == 403, f"requester cannot convert their own request → HTTP {s}")
    s, d, _ = call("POST", f"/api/requests/{rid}/comments", mgr, {"text": "TC-11 internal: route to DES-301", "internal": True})
    call("POST", f"/api/requests/{rid}/comments", mgr, {"text": "TC-11: please deliver both items sealed."})
    _, rq, _ = call("GET", f"/api/requests/{rid}", req)
    check("TC-11", s == 201 and d["status"] == "triaged" and len(rq["comments"]) == 1 and not rq["comments"][0]["internal"],
          f"Lab Manager triage comment → {d.get('status')}; requester sees {len(rq['comments'])} of 2 comments (internal note hidden)")
    s, d, _ = call("POST", f"/api/requests/{rid}/decision", mgr, {"decision": "reject", "reason": ""})
    check("TC-11", s == 422, f"reject without a reason → HTTP {s}")
    s, conv, _ = call("POST", f"/api/requests/{rid}/convert", mgr, {"lead_officer_id": uid["DES-301"]})
    check("TC-11", s == 201 and conv["case_number"].startswith("CYB-"), f"Convert to case → HTTP {s} {conv.get('case_number')}")
    _, case, _ = call("GET", f"/api/cases/{conv['case_id']}", mgr)
    check("TC-11", case["status"] == "Intake" and case["requesting_agency"] == "CID Financial Crimes" and case["lead_badge"] == "DES-301"
          and {e["value"] for e in case["entities"]} >= {"TC-11 suspect", "+233 20 000 1111"},
          f"{case['case_number']} in {case['status']}, lead {case['lead_badge']}, {len(case['entities'])} entities copied")
    s, d, _ = call("POST", f"/api/requests/{rid}/convert", mgr, {})
    check("TC-11", s == 409 and code(d) == "REQUEST_CLOSED", f"second conversion → HTTP {s} {code(d)}")
    _, aud, _ = call("GET", "/api/audit/log?action=request.convert", mgr)
    check("TC-11", any(a["entity_id"] == rid for a in aud), "request.convert recorded in the audit log")
    _, items, _ = call("GET", f"/api/requests/intake-items?case_id={conv['case_id']}", cus)
    phone = next(i for i in items if i["category"] == "smartphone")
    s, ex, _ = call("POST", "/api/exhibits", cus, {"case_id": conv["case_id"], "category": "smartphone", "make": phone["make"], "model": phone["model"],
                                                  "serial_imei": phone["serial_imei"], "tamper_seal_no": phone["seal_no"], "requires_faraday": True,
                                                  "custodian_pin": PINS["CUS-101"], "request_item_id": phone["id"]})
    _, rq, _ = call("GET", f"/api/requests/{rid}", req)
    prog = {i["item_no"]: i["progress"] for i in rq["items"]}
    check("TC-11", s == 201 and prog == {1: "Received — in secure vault", 2: "Awaiting delivery to lab"}
          and rq["status_group"] == "Pending" and "case_status" not in rq,
          f"custodian receives item 1 as {ex.get('exhibit_number')}; requester tracker: {prog}, case group {rq.get('status_group')}")
    blocked = [call("GET", p, req)[0] for p in (f"/api/cases/{conv['case_id']}", f"/api/cases/{conv['case_id']}/worklogs", f"/api/exhibits/{ex['id']}/custody")]
    check("TC-11", all(st == 403 for st in blocked), f"requester cannot open the case, work logs or custody (HTTP {blocked})")

    print("\nTC-12 Court-ready expert reports (controlled document + public verification)")
    rev, _ = login("reviewer@cyberlab.local")
    _, reports, _ = call("GET", "/api/court-reports", mgr)
    issued = next(r for r in reports if r["status"] == "issued")
    draft = next(r for r in reports if r["status"] == "draft")
    s, pdf1, hdr = call("GET", f"/api/court-reports/{issued['id']}/pdf", mgr, raw=True)
    check("TC-12", s == 200 and pdf1[:4] == b"%PDF", f"issued report {issued['report_number']} v{issued['version']} downloads as stored PDF ({len(pdf1):,} B)")
    s, v = upload("/api/verify", "copy.pdf", pdf1)
    check("TC-12", s == 200 and v["match"] and v["current"], f"public verify of the issued file → {v.get('message', '')[:70]}")
    tampered = bytearray(pdf1); tampered[len(tampered) // 2] ^= 0x01
    s, v = upload("/api/verify", "tampered.pdf", bytes(tampered))
    check("TC-12", s == 200 and not v["match"], "one flipped byte → verification fails (no match)")
    s, d, _ = call("GET", f"/api/verify/{issued['report_number']}")
    check("TC-12", s == 200 and d["versions"][0]["sha256"], "public report-number lookup works without login")
    s, d, _ = call("PUT", f"/api/court-reports/{issued['id']}/content", mgr, {"content": {"findings": "edited after issue"}})
    check("TC-12", s == 409 and code(d) == "COURT_WORKFLOW", f"editing an issued report → HTTP {s} {code(d)}")
    s, d, _ = call("PUT", f"/api/court-reports/{draft['id']}/content", rev, {"content": {"findings": "reviewer edit"}})
    check("TC-12", s == 403, f"reviewer cannot edit the examiner's draft → HTTP {s}")
    s, d, _ = call("PUT", f"/api/court-reports/{draft['id']}/content", ama,
                   {"content": {"findings": "1. SMS templates recovered from E01.\n\n2. TC-12: E02 wallet addresses match victims' transfers.",
                                "opinion": "TC-12 opinion: findings support the SIM-swap allegation."}})
    check("TC-12", s == 200, f"author saves draft sections → HTTP {s}")
    s, d, _ = call("POST", f"/api/court-reports/{draft['id']}/submit", ama, {"reviewer_id": uid["REV-401"], "pin": "0000", "confirm_declaration": True})
    check("TC-12", s == 422 and code(d) == "PIN_FAILED", f"submit with wrong PIN → HTTP {s} {code(d)}")
    s, d, _ = call("POST", f"/api/court-reports/{draft['id']}/submit", ama, {"reviewer_id": uid["DES-301"], "pin": "3301", "confirm_declaration": True})
    check("TC-12", s == 409 and code(d) == "ISO17025_IMPARTIALITY", f"author as own reviewer → HTTP {s} {code(d)}")
    s, d, _ = call("POST", f"/api/court-reports/{draft['id']}/submit", ama, {"reviewer_id": uid["REV-401"], "pin": "3301", "confirm_declaration": True})
    check("TC-12", s == 200, f"examiner signs with PIN and submits to REV-401 → HTTP {s}")
    s, d, _ = call("PUT", f"/api/court-reports/{draft['id']}/content", ama, {"content": {"findings": "late change"}})
    check("TC-12", s == 409, f"content locked once submitted → HTTP {s}")
    s, d, _ = call("POST", f"/api/court-reports/{draft['id']}/review", rev, {"decision": "approve", "comments": "TC-12 verified.", "pin": "4401"})
    check("TC-12", s == 200, f"independent reviewer approves with PIN → HTTP {s}")
    s, d, _ = call("POST", f"/api/court-reports/{draft['id']}/issue", mgr, {"pin": "1001"})
    check("TC-12", s == 200 and len(d.get("sha256", "")) == 64, f"Lab Manager issues → SHA-256 {d.get('sha256', '')[:16]}… registered")
    s, pdf2, _ = call("GET", f"/api/court-reports/{draft['id']}/pdf", ama, raw=True)
    import hashlib as _h
    check("TC-12", _h.sha256(pdf2).hexdigest() == d.get("sha256"), "downloaded PDF is byte-identical to the registered hash")
    # Gates: expired certificate & open NCW
    s, k8, _ = call("POST", "/api/court-reports", kwame, {"case_id": by_num["0008"]["id"]})
    s, d, _ = call("PUT", f"/api/court-reports/{k8['id']}/content", kwame, {"content": {"findings": "x", "opinion": "y"}})
    s, d, _ = call("POST", f"/api/court-reports/{k8['id']}/submit", kwame, {"reviewer_id": uid["REV-401"], "pin": "3302", "confirm_declaration": True})
    check("TC-12", s == 409 and code(d) == "ISO17025_6_2", f"examiner with expired mobile cert cannot sign → HTTP {s} {code(d)}")
    s, m9, _ = call("POST", "/api/court-reports", mgr, {"case_id": by_num["0009"]["id"]})
    call("PUT", f"/api/court-reports/{m9['id']}/content", mgr, {"content": {"findings": "x", "opinion": "y"}})
    call("POST", f"/api/court-reports/{m9['id']}/submit", mgr, {"reviewer_id": uid["REV-401"], "pin": "1001", "confirm_declaration": True})
    call("POST", "/api/quality/ncw", mgr, {"case_id": by_num["0009"]["id"], "title": "TC-12 open NCW",   # TC-09 resolved the seeded one
                                           "description": "Raised to test the court-report NCW gate.", "clause": "7.10", "severity": "Major"})
    s, d, _ = call("POST", f"/api/court-reports/{m9['id']}/review", rev, {"decision": "approve", "comments": "TC-12 NCW gate check", "pin": "4401"})
    check("TC-12", s == 409 and code(d) == "ISO17025_7_10", f"approval blocked while case has open NCW → HTTP {s} {code(d)}")
    # Amendment: v2 supersedes v1, v1 stays verifiable but flagged
    s, v2, _ = call("POST", f"/api/court-reports/{issued['id']}/amend", ama, {"reason": "TC-12: corrected IP sign-in time in finding 2"})
    call("POST", f"/api/court-reports/{v2['id']}/submit", ama, {"reviewer_id": uid["REV-401"], "pin": "3301", "confirm_declaration": True})
    call("POST", f"/api/court-reports/{v2['id']}/review", rev, {"decision": "approve", "comments": "Amendment checked.", "pin": "4401"})
    s, d, _ = call("POST", f"/api/court-reports/{v2['id']}/issue", mgr, {"pin": "1001"})
    s2, v = upload("/api/verify", "old.pdf", pdf1)
    check("TC-12", s == 200 and v2["version"] == 2 and v["match"] and not v["current"] and v["report"]["status"] == "superseded",
          f"amended v2 issued; original v1 still verifies but is flagged SUPERSEDED")
    _, ev, _ = call("GET", f"/api/court-reports/{v2['id']}", mgr)
    acts = [e["action"] for e in ev["events"]]
    check("TC-12", acts[:1] == ["amended"] and "issued" in acts and all(e["pin_verified"] for e in ev["events"] if e["action"] in ("submitted", "approved", "issued")),
          f"append-only signature trail: {acts}")

    print("\nTC-13 Two officers on one case (team, work split, thread, presence)")
    nana, nana_u = login("des.nana@cyberlab.local")
    c8 = by_num["0008"]["id"]
    s, d, _ = call("POST", f"/api/cases/{c8}/team", kwame, {"user_id": uid["DES-304"], "reason": "TC-13 co-examiner without mobile cert"})
    check("TC-13", s == 409 and code(d) == "ISO17025_6_2", f"lead cannot add an examiner without a valid mobile cert → HTTP {s} {code(d)}")
    s, d, _ = call("POST", f"/api/cases/{c8}/team", kwame, {"user_id": uid["DES-303"], "reason": "TC-13 co-examiner"})
    check("TC-13", s == 200, f"lead officer adds a certified co-examiner (DES-303) themselves → HTTP {s}")
    s, d, _ = call("POST", f"/api/cases/{c8}/tasks", kwame, {"title": "Parse location-sharing app on E01", "assigned_to": uid["DES-301"]})
    check("TC-13", s == 409 and code(d) == "TEAM", f"task for an officer not on the team is refused by the database → HTTP {s} {code(d)}")
    s, t1, _ = call("POST", f"/api/cases/{c8}/tasks", kwame, {"title": "Parse location-sharing app on E01", "assigned_to": uid["DES-303"]})
    s2, t2, _ = call("POST", f"/api/cases/{c8}/tasks", kwame, {"title": "Write timeline of contact", "assigned_to": uid["DES-302"]})
    check("TC-13", s == 201 and s2 == 201, "lead splits the work: one task each")
    s, _, _ = call("PATCH", f"/api/tasks/{t1['id']}", nana, {"status": "in_progress", "note": "Started on E01"})
    s2, d, _ = call("PATCH", f"/api/tasks/{t2['id']}", nana, {"status": "done"})
    s3, _, _ = call("POST", f"/api/cases/{c8}/tasks", nana, {"title": "Something else", "assigned_to": uid["DES-303"]})
    check("TC-13", s == 200 and s2 == 403 and s3 == 403, f"co-examiner moves own task (HTTP {s}), not the lead's (HTTP {s2}), and cannot create tasks (HTTP {s3})")
    s, m, _ = call("POST", f"/api/cases/{c8}/messages", nana, {"kind": "handover", "body": "Handover: E01 parsed up to March. @DES-302 please take April onward."})
    _, mentions, _ = call("GET", "/api/me/mentions", kwame)
    check("TC-13", s == 201 and any(x["id"] == m["id"] for x in mentions), "handover with @DES-302 reaches the lead's mentions")
    s, d, _ = call("POST", f"/api/cases/{c8}/messages", ama, {"body": "not on this team"})
    check("TC-13", s == 403, f"officer outside the case team cannot post or read the thread → HTTP {s}")
    call("POST", f"/api/cases/{c8}/presence", nana)
    s, p, _ = call("POST", f"/api/cases/{c8}/presence", kwame)
    _, tm, _ = call("GET", f"/api/cases/{c8}/team", kwame)
    check("TC-13", any(x["badge_number"] == "DES-303" for x in p["present"]) and len(tm["members"]) == 2 and len(tm["tasks"]) == 2,
          f"lead sees co-examiner present now; team of {len(tm['members'])}, {len(tm['tasks'])} tasks")

    passed = sum(ok for _, ok, _ in results)
    tcs = sorted({tc for tc, _, _ in results})
    failed_tcs = sorted({tc for tc, ok, _ in results if not ok})
    print(f"\n{passed}/{len(results)} checks passed · test cases passed: {len(tcs) - len(failed_tcs)}/{len(tcs)}"
          + (f" · FAILED: {', '.join(failed_tcs)}" if failed_tcs else ""))
    print("Note: this run changed data (reassignments, handoffs, NCW resolved). Run scripts/reset.sh to restore the seed.")
    sys.exit(1 if failed_tcs else 0)


if __name__ == "__main__":
    main()
