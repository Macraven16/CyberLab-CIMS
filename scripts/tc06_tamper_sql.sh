#!/usr/bin/env sh
# TC-06: try to UPDATE / DELETE chain_of_custody directly in psql as the application DB role.
# Both statements must fail (privilege revoked + BEFORE UPDATE/DELETE trigger).
cd "$(dirname "$0")/.."
echo "--- UPDATE as cims_app ---"
docker compose exec -T -e PGPASSWORD=cims_app_local db psql -U cims_app -d cyberlab -v ON_ERROR_STOP=0 \
  -c "UPDATE cims.chain_of_custody SET notes = 'tampered' WHERE id = 1;"
echo "--- DELETE as cims_app ---"
docker compose exec -T -e PGPASSWORD=cims_app_local db psql -U cims_app -d cyberlab -v ON_ERROR_STOP=0 \
  -c "DELETE FROM cims.chain_of_custody WHERE id = 1;"
echo "--- UPDATE as table OWNER (privileges allow it, the trigger still blocks it) ---"
docker compose exec -T db psql -U cims_owner -d cyberlab -v ON_ERROR_STOP=0 \
  -c "UPDATE cims.chain_of_custody SET notes = 'tampered' WHERE id = 1;"
