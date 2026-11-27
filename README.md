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

## Reports (every officer)

Every logged-in officer has a **Reports** module, and each case page has a **Generate report** button. All reports are branded PDFs with the Ghana Police Service Cybercrime Unit letterhead, a unique reference (`GPS-CCU-<type>-<UTC>-<badge>`), the classification marking, "Page X of Y" and signature blocks. Every report generated is written to the audit log.

| Report | Who can generate it | Contents |
|---|---|---|
| Case report | Anyone who can see the case | Choose any of 8 sections: summary, officers and history, entities, exhibits, custody integrity, work log, evidence file hashes, peer review and NCW. Roles without access to findings (the custodian) get a *Case Status Report* with those sections removed. |
| Officer activity report | Every officer, for themselves. The Lab Manager and Auditor can pick any officer. | Hours by case and by type, work-log entries, active assignments, custody events and certifications, for a chosen date range. |
| Lab management summary | Lab Manager and Auditor | Caseload, officer workload, stale cases, calibration, certification expiry, open NCW, custody-chain integrity. |
| Chain of custody record | Anyone with custody access | Court-ready per-exhibit SHA-256 chain, on the existing export. |

To change the logo, drop the official crest at `api/brand/logo.png`. See `api/brand/README.md` for details.

## Acceptance suite (PRD §7)

Run all 10 test cases automatically against the running stack. The script needs only the Python standard library.

```bash
python3 scripts/acceptance_test.py
```

The script resets the database first. Use `--no-reset` to run against the current data instead. For the TC-06 check at the SQL level using `psql` as the app role:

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

**Seeing tamper detection:** sign in as Lab Manager or Auditor, open an exhibit under *Chain of Custody*, and click **Simulate tamper** (Test Mode only). This edits a row as the database owner, bypassing the app, and the banner flips to **Tamper Detected**. Run `./scripts/reset.sh` to restore.

## Architecture

```
web (React + Vite + Tailwind, nginx :3000) ──/api──▶ api (FastAPI :8000) ──▶ PostgreSQL 16 + pgcrypto
                                                         └──────────────▶ MinIO :9000 (or ./local_evidence_store)
```

- **`db/schema.sql`**: the 13 tables (`users`, `certifications`, `cases`, `case_assignments`, `case_entities`, `lab_equipment`, `exhibits`, `chain_of_custody`, `officer_work_logs`, `evidence_files`, `peer_reviews`, `nonconforming_work`, `audit_log`), plus the triggers, the `coc_verification` view and the grants. The ISO gates live in the database, so no client can bypass them.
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
