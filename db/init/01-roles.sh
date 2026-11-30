# db/init/01-roles.sh
#!/bin/sh
# Runs once on first database start. Creates the non-owner runtime role used by
# the API so PostgreSQL Row-Level Security policies always apply to it.
set -e
DB_TO_USE="${POSTGRES_DB:-vf_db}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$DB_TO_USE" <<EOSQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vf_app') THEN
    CREATE ROLE vf_app LOGIN PASSWORD '${APP_DB_PASSWORD:-vf_app_local}' NOSUPERUSER NOBYPASSRLS;
  ELSE
    ALTER ROLE vf_app WITH PASSWORD '${APP_DB_PASSWORD:-vf_app_local}';
  END IF;
END \$\$;
GRANT CONNECT ON DATABASE "$DB_TO_USE" TO vf_app;
EOSQL
