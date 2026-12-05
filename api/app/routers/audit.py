"""Module 7 (Audit & Analytics) plus TEST_MODE-only QA helpers."""
import subprocess
import sys

from fastapi import APIRouter, Depends, HTTPException

from .. import db
from ..security import audit, require

router = APIRouter(prefix="/api", tags=["audit"])


@router.get("/audit/log")
def audit_log(action: str | None = None, outcome: str | None = None, limit: int = 300,
              user: dict = Depends(require("audit.read"))):
    sql = """SELECT a.id, a.at, a.badge_number, a.role, a.action, a.entity_type, a.entity_id, a.outcome, a.detail,
                    u.full_name FROM audit_log a LEFT JOIN users u ON u.id = a.user_id WHERE TRUE"""
    params: list = []
    if action:
        sql += " AND a.action ILIKE %s"
        params.append(f"%{action}%")
    if outcome:
        sql += " AND a.outcome = %s"
        params.append(outcome)
    with db.tx() as cur:
        cur.execute(sql + " ORDER BY a.id DESC LIMIT %s", [*params, min(limit, 1000)])
        return cur.fetchall()


@router.get("/audit/worklogs")
def worklog_trail(user: dict = Depends(require("audit.read"))):
    with db.tx() as cur:
        cur.execute("""SELECT w.id, w.created_at, w.badge_number, u.full_name, c.case_number, w.entry_type, w.hours, w.notes
                       FROM officer_work_logs w JOIN users u ON u.id = w.user_id JOIN cases c ON c.id = w.case_id
                       ORDER BY w.created_at DESC LIMIT 500""")
        return cur.fetchall()


@router.get("/analytics")
def analytics(user: dict = Depends(require("analytics.read"))):
    with db.tx() as cur:
        cur.execute("""SELECT case_number, discipline::text AS discipline,
                              round(extract(epoch FROM (closed_at - created_at)) / 86400.0, 1)::float AS days
                       FROM cases WHERE closed_at IS NOT NULL ORDER BY closed_at""")
        turnaround = cur.fetchall()
        cur.execute("SELECT category, count(*)::int AS n FROM exhibits GROUP BY category ORDER BY n DESC")
        devices = cur.fetchall()
        # hours and active cases computed separately (joining both multiplies the rows)
        cur.execute("""SELECT u.full_name, u.badge_number,
                              coalesce((SELECT sum(w.hours) FROM officer_work_logs w WHERE w.user_id = u.id), 0)::float AS hours,
                              coalesce((SELECT sum(w.hours) FROM officer_work_logs w WHERE w.user_id = u.id
                                         AND w.created_at > now() - interval '30 days'), 0)::float AS hours_30d,
                              (SELECT count(DISTINCT a.case_id) FROM case_assignments a JOIN cases c ON c.id = a.case_id
                                WHERE a.user_id = u.id AND a.ended_at IS NULL
                                  AND c.status NOT IN ('Completed','Released'))::int AS active_cases
                       FROM users u WHERE u.role IN ('DES','DEFR') AND u.active ORDER BY u.badge_number""")
        workload = cur.fetchall()
        cur.execute("SELECT status::text AS status, count(*)::int AS n FROM cases GROUP BY status")
        status = cur.fetchall()
        # 12-month throughput: cases received vs finished, and average turnaround of the cases finished that month
        cur.execute("""WITH m AS (SELECT generate_series(date_trunc('month', now()) - interval '11 months',
                                                         date_trunc('month', now()), interval '1 month') AS month)
                       SELECT to_char(m.month, 'Mon YY') AS label, m.month,
                              (SELECT count(*) FROM cases c WHERE date_trunc('month', c.created_at) = m.month)::int AS received,
                              (SELECT count(*) FROM cases c WHERE date_trunc('month', c.closed_at) = m.month)::int AS finished,
                              (SELECT round(avg(extract(epoch FROM (c.closed_at - c.created_at)) / 86400.0)::numeric, 1)
                                 FROM cases c WHERE date_trunc('month', c.closed_at) = m.month)::float AS avg_days,
                              (SELECT count(*) FROM exhibits e WHERE date_trunc('month', e.created_at) = m.month)::int AS exhibits
                       FROM m ORDER BY m.month""")
        monthly = cur.fetchall()
        cur.execute("""SELECT discipline::text AS discipline, count(*)::int AS cases,
                              round(avg(extract(epoch FROM (closed_at - created_at)) / 86400.0)
                                    FILTER (WHERE closed_at IS NOT NULL)::numeric, 1)::float AS avg_days
                       FROM cases GROUP BY discipline ORDER BY cases DESC""")
        by_discipline = cur.fetchall()
        cur.execute("""SELECT requesting_agency AS agency, count(*)::int AS n FROM cases
                       GROUP BY requesting_agency ORDER BY n DESC LIMIT 8""")
        agencies = cur.fetchall()
        cur.execute("""SELECT
                         (SELECT count(*) FROM cases)::int AS cases,
                         (SELECT count(*) FROM cases WHERE closed_at > now() - interval '365 days')::int AS finished_12m,
                         (SELECT count(*) FROM exhibits)::int AS exhibits,
                         (SELECT count(*) FROM chain_of_custody)::int AS custody_events,
                         (SELECT coalesce(sum(hours), 0) FROM officer_work_logs)::float AS hours,
                         (SELECT count(*) FROM court_reports WHERE status = 'issued')::int AS court_reports,
                         (SELECT count(*) FROM evidence_files WHERE content_type LIKE 'image/%%')::int AS images""")
        totals = cur.fetchone()
    avg = round(sum(t["days"] for t in turnaround) / len(turnaround), 1) if turnaround else None
    return {"turnaround": turnaround, "avg_turnaround_days": avg, "devices": devices, "workload": workload, "status": status,
            "monthly": monthly, "by_discipline": by_discipline, "agencies": agencies, "totals": totals}


# ---------------------------------------------------------------------------
# TEST MODE ONLY (mounted only when TEST_MODE=true)
# ---------------------------------------------------------------------------
test_router = APIRouter(prefix="/api/test", tags=["test-mode"])


@test_router.post("/tamper/{exhibit_id}")
def simulate_tamper(exhibit_id: str, user: dict = Depends(require("command.read", "audit.read"))):
    """Simulates an attacker with DB-owner rights editing a custody row behind the app's back,
    so testers can see the 'Tamper Detected' banner. The app role itself cannot do this (TC-06)."""
    with db.owner_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM chain_of_custody WHERE exhibit_id = %s ORDER BY id LIMIT 1", (exhibit_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, {"code": "NOT_FOUND", "message": "No custody rows"})
        cur.execute("ALTER TABLE chain_of_custody DISABLE TRIGGER coc_no_update")
        cur.execute("UPDATE chain_of_custody SET notes = notes || ' [EDITED OUTSIDE APP]' WHERE id = %s", (row["id"],))
        cur.execute("ALTER TABLE chain_of_custody ENABLE TRIGGER coc_no_update")
        conn.commit()
    with db.tx() as cur:
        audit(cur, user, "test.simulate_tamper", "exhibit", exhibit_id, coc_id=row["id"])
    return {"ok": True, "tampered_row": row["id"]}


@test_router.post("/immutability-probe")
def immutability_probe(user: dict = Depends(require("command.read", "audit.read"))):
    """TC-06: attempt UPDATE and DELETE on chain_of_custody as the application DB role and report the rejection."""
    results = []
    for label, sql in (("UPDATE", "UPDATE chain_of_custody SET notes = 'tamper' WHERE id = (SELECT min(id) FROM chain_of_custody)"),
                       ("DELETE", "DELETE FROM chain_of_custody WHERE id = (SELECT min(id) FROM chain_of_custody)"),
                       ("TRUNCATE", "TRUNCATE chain_of_custody")):
        try:
            with db.pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT current_user AS u")
                    who = cur.fetchone()["u"]
                    cur.execute(sql)
                conn.rollback()
            results.append({"operation": label, "db_user": who, "rejected": False, "error": None})
        except Exception as exc:  # noqa: BLE001 — we want the DB's message
            results.append({"operation": label, "db_user": "cims_app", "rejected": True,
                            "sqlstate": getattr(exc, "sqlstate", None), "error": str(exc).splitlines()[0]})
    with db.tx() as cur:
        audit(cur, user, "test.immutability_probe", results=results)
    return {"all_rejected": all(r["rejected"] for r in results), "results": results}


@test_router.post("/reset")
def reset(user: dict = Depends(require("command.read"))):
    db.close_pool()
    proc = subprocess.run([sys.executable, "seed_local.py"], capture_output=True, text=True, timeout=120)
    db.init_pool()
    if proc.returncode != 0:
        raise HTTPException(500, {"code": "RESET_FAILED", "message": proc.stderr[-800:]})
    return {"ok": True, "log": proc.stdout[-800:]}
