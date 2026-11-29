#!/bin/sh
# Runs once on first database start. Creates the non-owner runtime role used by
# the API so PostgreSQL Row-Level Security policies always apply to it.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "vf_db" <<EOSQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vf_app') THEN
    CREATE ROLE vf_app LOGIN PASSWORD '${APP_DB_PASSWORD}' NOSUPERUSER NOBYPASSRLS;
  END IF;
END \$\$;
GRANT CONNECT ON DATABASE vf_db TO vf_app;
EOSQL
