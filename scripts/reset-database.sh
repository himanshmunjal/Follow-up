#!/bin/sh
# Explicit, one-time reset of this project's PostgreSQL interview data.
set -eu
cd "$(dirname "$0")/.."
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U postgres -d interviews <<'SQL'
BEGIN;
SET LOCAL lock_timeout = '10s';
TRUNCATE TABLE public.interviews, public.sessions, public.turns, public.jobs, public.evidence, public.reviews;
SELECT (SELECT count(*) FROM interviews) AS interviews,
       (SELECT count(*) FROM sessions) AS sessions,
       (SELECT count(*) FROM turns) AS turns,
       (SELECT count(*) FROM jobs) AS jobs,
       (SELECT count(*) FROM evidence) AS evidence,
       (SELECT count(*) FROM reviews) AS reviews;
COMMIT;
SQL
