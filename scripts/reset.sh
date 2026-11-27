#!/usr/bin/env sh
# One-click reset: drop + recreate all 13 tables, triggers and grants, then reseed synthetic data.
set -e
cd "$(dirname "$0")/.."
docker compose exec api python seed_local.py
