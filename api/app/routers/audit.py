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
        cur.execute("""SELECT u.full_name, u.badge_number,
                              coalesce(sum(w.hours), 0)::float AS hours,
                              count(DISTINCT a.case_id) FILTER (WHERE a.ended_at IS NULL)::int AS active_cases
                       FROM users u LEFT JOIN officer_work_logs w ON w.user_id = u.id
                       LEFT JOIN case_assignments a ON a.user_id = u.id
                       WHERE u.role IN ('DES','DEFR') GROUP BY u.id ORDER BY u.badge_number""")
        workload = cur.fetchall()
        cur.execute("SELECT status::text AS status, count(*)::int AS n FROM cases GROUP BY status")
        status = cur.fetchall()
    avg = round(sum(t["days"] for t in turnaround) / len(turnaround), 1) if turnaround else None
    return {"turnaround": turnaround, "avg_turnaround_days": avg, "devices": devices, "workload": workload, "status": status}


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
