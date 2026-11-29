#!/bin/bash
# Preview container only: install + start PostgreSQL (data kept in /app/.pgdata so it
# survives container resets), create roles from backend/.env, migrate and seed.
set -e
PGBIN=/usr/lib/postgresql/15/bin
PGDATA=/app/.pgdata
if [ ! -x $PGBIN/postgres ]; then
  apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq postgresql >/dev/null
fi
set -a; . /app/backend/.env; set +a
FRESH=0
if [ ! -f $PGDATA/PG_VERSION ]; then
  mkdir -p $PGDATA && chown postgres:postgres $PGDATA && chmod 700 $PGDATA
  su postgres -c "$PGBIN/initdb -D $PGDATA --auth-local=trust --auth-host=scram-sha-256" >/dev/null
  FRESH=1
fi
cat > /etc/supervisor/conf.d/postgres.conf <<CONF
[program:postgres]
command=$PGBIN/postgres -D $PGDATA -c listen_addresses=localhost -c unix_socket_directories=/tmp
user=postgres
autostart=true
autorestart=true
priority=1
stderr_logfile=/var/log/supervisor/postgres.err.log
stdout_logfile=/var/log/supervisor/postgres.out.log
CONF
pgrep -x supervisord >/dev/null || supervisord -c /etc/supervisor/supervisord.conf
sleep 2; supervisorctl reread >/dev/null; supervisorctl update >/dev/null; supervisorctl start postgres >/dev/null 2>&1 || true
for i in $(seq 1 30); do su postgres -c "$PGBIN/pg_isready -h /tmp" >/dev/null 2>&1 && break; sleep 1; done
if [ $FRESH = 1 ]; then
  su postgres -c "psql -h /tmp -v ON_ERROR_STOP=1 -q" <<SQL
CREATE ROLE vf_owner LOGIN PASSWORD '$DB_PASSWORD';
CREATE ROLE vf_app LOGIN PASSWORD '$APP_DB_PASSWORD' NOSUPERUSER NOBYPASSRLS;
CREATE DATABASE voicefarma OWNER vf_owner;
SQL
fi
cd /app/backend && /root/.venv/bin/alembic upgrade head && /root/.venv/bin/python -m app.seed
supervisorctl restart backend >/dev/null
echo "postgres ready"
