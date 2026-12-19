#!/bin/bash
# Next.js takes Heroku's public port and forwards /api to FastAPI.
uvicorn backend.api:app --host 127.0.0.1 --port 8000 --no-access-log --timeout-keep-alive 75 &
(cd frontend && exec node node_modules/next/dist/bin/next start -p "$PORT") &
# If either one stops, exit so Heroku restarts the dyno.
wait -n
exit 1
