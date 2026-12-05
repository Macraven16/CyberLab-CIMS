"""PostgreSQL access (psycopg 3) and translation of database gate errors to HTTP."""
import re
from contextlib import contextmanager

import psycopg
from fastapi import HTTPException
from psycopg import errors
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

pool: ConnectionPool | None = None


def init_pool() -> None:
    global pool
    pool = ConnectionPool(
        settings.DATABASE_URL,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row, "prepare_threshold": None, "options": "-c search_path=cims,public -c timezone=UTC"},
        open=True,
    )


def close_pool() -> None:
    if pool:
        pool.close()


_CODE_RE = re.compile(r"^(ISO17025_[0-9A-Z_]+|APPEND_ONLY|CASE_LOCKED|REVIEW_INCOMPLETE|RBAC|COURT_WORKFLOW|CUSTODY_INTEGRITY|REQUEST_CLOSED|REQUEST_STATE|TEAM):\s*(.*)$", re.S)


def _gate_error(exc: Exception) -> HTTPException:
    msg = (getattr(exc, "diag", None) and exc.diag.message_primary) or str(exc)
    m = _CODE_RE.match(msg or "")
    code, text = (m.group(1), m.group(2)) if m else ("DB_CONSTRAINT", msg)
    status = 403 if isinstance(exc, errors.InsufficientPrivilege) else 409
    return HTTPException(status_code=status, detail={"code": code, "message": text})


@contextmanager
def tx():
    """Yield a cursor inside a transaction; DB gate exceptions become HTTP 409/403."""
    assert pool is not None
    with pool.connection() as conn:
        try:
            with conn.transaction():
                with conn.cursor() as cur:
                    yield cur
        except (errors.CheckViolation, errors.InsufficientPrivilege, errors.RaiseException) as exc:
            raise _gate_error(exc) from exc
        except errors.UniqueViolation as exc:
            raise HTTPException(409, {"code": "DUPLICATE", "message": exc.diag.message_detail or str(exc)}) from exc
        except errors.ForeignKeyViolation as exc:
            raise HTTPException(422, {"code": "INVALID_REFERENCE", "message": exc.diag.message_detail or str(exc)}) from exc


def owner_connect() -> psycopg.Connection:
    """Owner connection — used ONLY by the seed script and TEST_MODE tamper simulation."""
    return psycopg.connect(settings.OWNER_DATABASE_URL, row_factory=dict_row,
                           options="-c search_path=cims,public -c timezone=UTC")
