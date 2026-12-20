#!/bin/bash
# Set up sign-in code emails. Sends a test email first and saves only if it works.
# Usage: bash scripts/setup-mail.sh [heroku-app]
set -euo pipefail
cd "$(dirname "$0")/.."
app="${1:-}"
[ -f .env ] || { echo "Create .env first. See README.md."; exit 1; }

echo "For Gmail, create an app password at https://myaccount.google.com/apppasswords"
read -rp "Email address that sends the codes: " SMTP_USER
read -rsp "App password (hidden while you type): " SMTP_PASSWORD
echo
SMTP_PASSWORD="${SMTP_PASSWORD// /}"
[ -n "$SMTP_USER" ] && [ -n "$SMTP_PASSWORD" ] || { echo "Both are required."; exit 1; }
export SMTP_USER SMTP_PASSWORD
export SMTP_HOST="${SMTP_HOST:-smtp.gmail.com}" SMTP_PORT="${SMTP_PORT:-587}"
export MAIL_FROM="$SMTP_USER"

echo "Sending a test email to ${SMTP_USER} ..."
python3 - <<'PY' || { echo "Nothing was saved."; exit 1; }
import os, smtplib, sys
from backend import mail
try:
    mail.send(os.environ["SMTP_USER"], "Follow-up test", "Sign-in code emails work.\n")
except smtplib.SMTPAuthenticationError:
    sys.exit("The mail server refused the sign-in. Use an app password, not your normal password.")
except Exception as exc:
    sys.exit(f"Could not send: {type(exc).__name__}: {exc}")
PY

python3 - <<'PY'
import os
from pathlib import Path
keys = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM")
env = Path(".env")
kept = [l for l in env.read_text().splitlines() if l.split("=")[0].strip() not in keys]
new = env.with_name(".env.new")
new.touch(mode=0o600)
new.write_text("\n".join(kept + [f"{k}={os.environ[k]}" for k in keys]) + "\n")
new.replace(env)
PY
echo "Test email sent. Saved to .env."

if [ -n "$app" ]; then
  heroku config:set SMTP_HOST="$SMTP_HOST" SMTP_PORT="$SMTP_PORT" SMTP_USER="$SMTP_USER" \
    SMTP_PASSWORD="$SMTP_PASSWORD" MAIL_FROM="$MAIL_FROM" -a "$app" > /dev/null
  echo "Saved to the Heroku app $app."
fi
echo "Check the inbox of $SMTP_USER, including spam."
