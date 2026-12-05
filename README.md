# CyberLab CIMS — Local PC Testing & Prototype Edition

Cybercrime Investigation & evidence Management System. It runs on a single PC with the same schema, triggers, RBAC and 7-module UI as the production lab specification. Enterprise hardware is replaced with local emulators: MinIO instead of the NAS, PIN entry instead of FIDO2, browser labels instead of the Zebra printer, and a "Simulate Scan" button instead of the HID scanner.

## Quick start (one command)

Prerequisite: Docker Desktop, or OrbStack or Colima. You need about 8 GB RAM and 10 GB of free disk.

```bash
docker compose up -d --build
```

| Service | URL |
|---|---|
| Web portal | http://localhost:3000 |
| REST API (OpenAPI docs) | http://localhost:8000/docs |
| MinIO console | http://localhost:9001 (`cimsminio` / `cimsminio-local`) |
| PostgreSQL 16 | `localhost:5432`, db `cyberlab` |

The API seeds the database on first start. To wipe it and reseed between QA runs:

```bash
./scripts/reset.sh
```

That's the same as `docker compose exec api python seed_local.py`. It drops and recreates all 13 tables, reapplies the append-only and hash-chain triggers, re-grants privileges and repopulates the synthetic dataset.

To stop the stack: `docker compose down`. Add `-v` to also delete the database and MinIO volumes.

## Test personas

All accounts use the password **`CyberLab!2026`** (set by `SEED_PASSWORD` in `.env.local`). In Test Mode you can also use the one-click persona buttons on the login page, or the **Switch role** dropdown in the yellow banner.

| Account | Role | Badge | Handoff PIN | Purpose |
|---|---|---|---|---|
| manager@cyberlab.local | Lab Manager | MGR-001 | 1001 | Command Centre, roster, reassignment, certs/calibration, NCW resolution |
| custodian@cyberlab.local | Evidence Custodian | CUS-101 | 1101 | Exhibit intake, vault, labels, CoC handoffs. Blocked from findings |
| defr.kofi@cyberlab.local | DEFR | DFR-201 | 2201 | Case intake, My Assigned Cases, field updates |
| des.ama@cyberlab.local | DES | DES-301 | 3301 | Valid certs. Acquisitions, exam notes, submit for review |
| des.kwame@cyberlab.local | DES | DES-302 | 3302 | **Expired mobile cert**, used to verify Clause 6.2 blocking |
| reviewer@cyberlab.local | Peer Reviewer | REV-401 | 4401 | Technical review. Cannot review own work |
| auditor@cyberlab.local | System Auditor | AUD-501 | 5501 | Read-only audit trails, hash verification, analytics |
| requester@cyberlab.local | Requesting Officer (external agency) | REQ-601 | 6601 | Agency request portal only: submits examination requests and tracks their own. No access to cases, custody or findings |
| des.nana@cyberlab.local | DES | DES-303 | 3303 | Mobile and cloud examiner (history and workload) |
| des.kojo@cyberlab.local | DES | DES-304 | 3304 | Computer and network examiner (history and workload) |
| defr.esi@cyberlab.local | DEFR | DFR-202 | 2202 | Second first responder (field updates in the history) |

## Demo data, images and live updates

The seed builds a working laboratory, not an empty one:

- **Twelve months of history** (`api/seed_history.py`): about 70 finished cases with exhibits, hash-chained custody (intake, check-out, check-in, release), examiner work logs, approved two-stage reviews, resolved NCWs, CID agency requests that were converted or rejected, and issued court reports. Seven more cases are in progress. Case, request and court-report numbers follow the date of receipt and restart each year, as the live system does. The audit log is rebuilt from that history, so the Audit page reads like a year of real use. It's all generated relative to today and is the same on every reset.
- **The 12 scenario cases** that the acceptance tests exercise sit on top of the history (SIM-swap syndicate, broken-seal defacement case, insider theft in peer review, and so on). Find them by title; their numbers depend on the date.
- **Images on every case.** Each exhibit has an intake photograph: a real photo of that kind of device from Wikimedia Commons, with the evidence label and scale bar laid over it. Examined exhibits also have an extraction-tool summary page (UFED, AXIOM, XRY, FTK Imager…), and many cases have a decoded-chat screenshot or a scene photograph. Sources and licences are in `api/brand/stock/CREDITS.md`. Every image is stamped *synthetic demo record*.
- **Officers add images** from the case page (*Images & extraction screenshots → Add images*) or while creating a case. They pick the tool or source, the exhibit and a caption. Images are hashed (SHA-256/MD5) on the server and are append-only, like other evidence files, and closed cases refuse new images.
- **Live updates.** The app checks `/api/live` every 5 seconds. When anything changes on any desk (a handoff, a work log, a review, an image, a status change), every open page refreshes its data without a reload. The sidebar shows **Live**, when it last synced, and the latest action.
- **Two (or more) officers on one case.** The case page has a *Case team — who is doing what* panel:
  - **Team cards** show each officer's hours, open and done tasks, and last log on this case.
  - **Add co-examiner:** the lead officer can add one without asking the Lab Manager. The ISO 17025 Clause 6.2 certification check still applies.
  - **Work split:** the lead assigns tasks per exhibit or line of enquiry (to do, in progress, blocked, done), and each officer moves their own. The database refuses a task for anyone not on the case team.
  - **Team thread:** append-only notes, **handovers** and questions with `@BADGE` mentions, kept with the case record.
  - **Presence:** a banner shows who else has the case open right now.
  - *My Assigned Cases* lists each officer's open tasks and recent mentions.
  - The seed shows this on the crypto-fraud case (DES-302 and DES-301), the SIM-swap case (DES-301 and DFR-201) and the defacement case (DFR-201 and DES-301). Acceptance test TC-13 checks the rules.
- **Analytics.** The Command Centre has a 12-month throughput chart (received vs finished, average turnaround) and lab totals. *Audit & Analytics → Analytics* breaks it down by month, discipline, device type, requesting agency and examiner workload.

## Agency request portal

Investigating officers from outside agencies don't get case access. They get an **Agency Requests** module instead:

1. **Submit.** The requester (`requester@cyberlab.local`) fills in the agency, officer contact, offence, urgency, type of examination, legal authority (warrant or court order reference), the examinations wanted, persons and identifiers of interest, and a list of the items they will deliver. Each request gets a `REQ-<year>-NNNN` number.
2. **Triage.** The Lab Manager works the **request inbox**. The first comment on a new request moves it to *triaged*. Comments can be marked *internal*, which the requester never sees. Requests can be accepted, or rejected with a reason that the requester does see.
3. **Convert to case** (two clicks: **Convert to case** on the inbox row, then **Create case**). This creates a `CYB-<year>-NNNN` case in *Intake* through `next_case_number()`, copies the agency, offence and declared persons/identifiers into `case_entities`, optionally assigns a lead (the Clause 6.2 competence gate still applies), and writes `case.create` and `request.convert` to the audit log.
4. **Receive.** Declared items are not exhibits until they physically arrive. When the custodian registers an exhibit for that case, the intake form offers the request's declared items, prefills the device details, and links the new exhibit to the declared item. Chain of custody starts at that intake, as before.
5. **Track.** The requester's view shows a status stepper and, per declared item: the exhibit number, then *Awaiting delivery to lab*, *Received — in secure vault*, *Under examination* or *Released / returned*. For the case it shows the number and the status group (Pending / Ongoing / Finished) only. Findings are never exposed.

The portal adds two tables (`service_requests`, `request_items`) in front of the 13-table core without changing how the core behaves. The `gate_request_status` trigger enforces the lifecycle (`submitted → triaged → accepted/rejected → converted`; rejected and converted are final; a rejection needs a reason), and requests can't be deleted. The seed includes three requests: one *submitted*, one *triaged* with a comment thread, and one *converted* that feeds the SIM-swap scenario case with its three exhibits linked. The history adds more past requests from CID Financial Crimes, both converted and rejected.

## Reports (every officer)

Every logged-in officer has a **Reports** module, and each case page has a **Generate report** button. All reports are branded PDFs with the Ghana Police Service Cybercrime Unit letterhead, a unique reference (`GPS-CCU-<type>-<UTC>-<badge>`), the classification marking, "Page X of Y" and signature blocks. Every report generated is written to the audit log.

| Report | Who can generate it | Contents |
|---|---|---|
| Case report | Anyone who can see the case | Choose any of 8 sections: summary, officers and history, entities, exhibits, custody integrity, work log, evidence file hashes, peer review and NCW. Roles without access to findings (the custodian) get a *Case Status Report* with those sections removed. |
| Officer activity report | Every officer, for themselves. The Lab Manager and Auditor can pick any officer. | Hours by case and by type, work-log entries, active assignments, custody events and certifications, for a chosen date range. |
| Lab management summary | Lab Manager and Auditor | Caseload, officer workload, stale cases, calibration, certification expiry, open NCW, custody-chain integrity. |
| Chain of custody record | Anyone with custody access | Court-ready per-exhibit SHA-256 chain, on the existing export. |

To change the logo, drop the official crest at `api/brand/logo.png`. See `api/brand/README.md` for details.

## Court-ready expert reports

**Court Reports** (sidebar) produces controlled expert reports intended to be tendered in court. Each case page also has a **Court report** button.

1. **Draft:** the examiner writes the instructions, background, methodology, findings, opinion and limitations. The system fills in, and later freezes, everything it already knows:
   - the legal authority from the agency request;
   - exhibits and seal condition, with custody-chain integrity;
   - acquisitions, with the write-blocker or tool used and its calibration;
   - evidence file hashes;
   - the examiner's certifications.

   Drafts print with a "DRAFT — NOT FOR COURT USE" watermark.
2. **Sign and submit:** the examiner confirms the declaration of duty to the court and signs with their PIN. The database rejects the signature if the examiner's certification for that discipline has expired (Clause 6.2). Content locks at this point.
3. **Technical review:** an independent reviewer approves or returns the report, signing with their PIN. The database rejects anyone who worked on the case, and the author.
4. **Authorise and issue:** the Lab Manager signs with their PIN. Issue is blocked while the case has open NCW or any custody chain fails verification. On issue:
   - system facts are snapshotted;
   - the final PDF is stored byte-for-byte;
   - its **SHA-256 is registered**, and every page carries a QR code to the public verification page.
5. **Verify, with no login:** `http://localhost:3000/verify`. Upload a PDF to see one of three results: *Authentic and current*, *Authentic but superseded or withdrawn*, or *Not verified* (any change, even one byte).
6. **Amend or withdraw:** issued reports are never edited. An amendment creates version 2 with a printed reason and supersedes version 1, which stays on record and still verifies, flagged *superseded*. Withdrawal requires a reason and a PIN.

Every action is written to the append-only `court_report_events` signature trail and the system audit log. The seed includes past issued reports from the history, one issued report on the business-email-compromise scenario case and one draft on the SIM-swap case.

> The report template follows common expert-evidence practice and ISO/IEC 17025 §7.8 reporting requirements. Have the declaration wording and format reviewed by the Attorney-General's Department or your prosecutors before relying on it in proceedings. In production, set `PUBLIC_BASE_URL` to the lab's real verification address so the QR codes resolve.

## Acceptance suite (PRD §7)

Run all 10 PRD test cases, plus TC-11 for the agency request portal, automatically against the running stack. The script needs only the Python standard library.

```bash
python3 scripts/acceptance_test.py
```

The script resets the database first. Use `--no-reset` to run against the current data instead, and `CIMS_API=http://host:port` to point it at a different API. For the TC-06 check at the SQL level using `psql` as the app role:

```bash
./scripts/tc06_tamper_sql.sh
```

| TC | What it proves | Where it's enforced |
|---|---|---|
| TC-01 | Live Finished/Ongoing/Pending counts (4/5/3), officer roster, latest log, stale alerts | `/api/command/summary` |
| TC-02 | Custodian navigation hides restricted modules; direct API access returns **403** and is audited | `rbac.py` + `require()` |
| TC-03 | Work log stamped with badge + UTC by a DB trigger; shows in Command Centre | `gate_work_log` trigger |
| TC-04 | Lead reassignment needs a reason; old and new rows kept in `case_assignments` | `guard_assignment_history` trigger |
| TC-05 | Dual-PIN handoff with scan confirmation; new row's `prev_row_hash` = prior `row_hash` | `coc_hash_chain` trigger |
| TC-06 | `UPDATE`/`DELETE`/`TRUNCATE` on `chain_of_custody` rejected for the app DB role | `REVOKE` + `forbid_mutation` trigger |
| TC-07 | Expired-cert examiner blocked from assignment, exam notes and report submission | `has_valid_cert` gates |
| TC-08 | Acquisition with expired WB-004 blocked; calibrated tool accepted | `gate_work_log` trigger |
| TC-09 | Self-review blocked; closure blocked while NCW open, allowed once resolved | `gate_peer_review`, `gate_case_status` |
| TC-10 | Court-ready CoC PDF with metadata, custody table and SHA-256 hashes | `pdf.py` (ReportLab) |
| TC-11 | Requester submits a request and is blocked from cases, exhibits, custody and audit; Lab Manager triages (internal note hidden from requester), converts to a CYB case with entities copied and audited; a second convert is refused; custodian intake links a declared item and the requester sees its progress | `routers/requests.py` + `gate_request_status` trigger |

**Seeing tamper detection:** sign in as Lab Manager or Auditor, open an exhibit under *Chain of Custody*, and click **Simulate tamper** (Test Mode only). This edits a row as the database owner, bypassing the app, and the banner flips to **Tamper Detected**. Run `./scripts/reset.sh` to restore.

## Architecture

```
web (React + Vite + Tailwind, nginx :3000) ──/api──▶ api (FastAPI :8000) ──▶ PostgreSQL 16 + pgcrypto
                                                         └──────────────▶ MinIO :9000 (or ./local_evidence_store)
```

- **`db/schema.sql`**: the 13 core tables (`users`, `certifications`, `cases`, `case_assignments`, `case_entities`, `lab_equipment`, `exhibits`, `chain_of_custody`, `officer_work_logs`, `evidence_files`, `peer_reviews`, `nonconforming_work`, `audit_log`) and the two request-portal tables (`service_requests`, `request_items`), plus the triggers, the `coc_verification` view and the grants. The ISO gates live in the database, so no client can bypass them.
- **Two DB roles.** `cims_owner` runs the schema and seed. The API connects as `cims_app`, which has no `UPDATE`/`DELETE`/`TRUNCATE` on the evidentiary tables.
- **Hash chain.** Each custody row stores `row_hash = SHA-256(id | exhibit | action | parties | location | notes | PIN flags | recorder | UTC time | prev_row_hash)`. Genesis rows link to 64 zeros. Verification recomputes every row inside PostgreSQL.
- **Evidence uploads** are hashed (SHA-256 + MD5) server-side while streaming. The upload limit is 100 MB in local mode.

## Production safeguard and promotion path

- `TEST_MODE=true` is the only thing that mounts `/api/test/*`: the role switcher, persona login, tamper simulator, immutability probe and reset. The yellow banner also only appears in Test Mode. Set `TEST_MODE=false` and all of it disappears from both the API and the UI.
- Moving to the lab requires no code changes:
  1. Point `DATABASE_URL`/`OWNER_DATABASE_URL` at the hardened PostgreSQL server.
  2. Point `MINIO_*` at the encrypted NAS/MinIO cluster.
  3. Replace local JWT login with the AD/Keycloak IdP (FIDO2).
  4. Add TLS 1.3 PKI, NTP and Zebra ZPL templates, then run the production deployment checklist.

## Running natively with Homebrew (no Docker), as set up on this Mac

Homebrew provides PostgreSQL 16 (on **port 5433**, because a separate PostgreSQL 19 install already uses 5432) and Node. The API uses a Python 3.12 virtualenv in `.venv`, its settings are in `.env.native`, and evidence files go to `./local_evidence_store`.

```bash
./scripts/native.sh start
```

Reset to a clean seed with `./scripts/native.sh reset`, and stop the API and web with `./scripts/native.sh stop`. Run the acceptance suite with `.venv/bin/python scripts/acceptance_test.py`.

## Running without Docker on another PC

You need PostgreSQL 16, Python 3.11+ and Node 20+.

1. Create the database `cyberlab` owned by `cims_owner`.
2. Set the variables from `.env.local` with hosts changed to `localhost`, and set `STORAGE_BACKEND=filesystem`.
3. Start the API:

```bash
cd api && pip install -r requirements.txt && python seed_local.py && uvicorn app.main:app --port 8000
```

4. Start the web portal (it proxies `/api` to port 8000):

```bash
cd web && npm install && npm run dev
```

All data is synthetic. Do not load real case material into the local edition.
