#!/usr/bin/env bash
# Native (Homebrew) runner — no Docker. Postgres 16 runs on port 5433 because
# another PostgreSQL install already owns 5432 on this Mac.
#   ./scripts/native.sh start   → API :8000 + web :3000 (logs in ./.logs)
#   ./scripts/native.sh reset   → drop + recreate schema, reseed synthetic data
#   ./scripts/native.sh stop
set -e
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/opt/postgresql@16/bin:/opt/homebrew/bin:$PATH"
mkdir -p .logs
load_env() { set -a; . ./.env.native; set +a; }
case "${1:-start}" in
  start)
    brew services start postgresql@16 >/dev/null
    until pg_isready -h localhost -p 5433 -q; do sleep 1; done
    load_env
    (cd api && ../.venv/bin/python seed_local.py --if-empty)
    (cd api && nohup ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 > ../.logs/api.log 2>&1 & echo $! > ../.logs/api.pid)
    (cd web && nohup npx vite --port 3000 --host 127.0.0.1 > ../.logs/web.log 2>&1 & echo $! > ../.logs/web.pid)
    echo "CyberLab CIMS → http://localhost:3000  (API docs http://localhost:8000/docs)";;
  reset)
    load_env; (cd api && ../.venv/bin/python seed_local.py);;
  stop)
    for p in api web; do [ -f .logs/$p.pid ] && kill "$(cat .logs/$p.pid)" 2>/dev/null; rm -f .logs/$p.pid; done
    echo "stopped (PostgreSQL left running: brew services stop postgresql@16)";;
esac
