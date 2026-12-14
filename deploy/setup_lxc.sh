#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/opt/fuck-db"

apt-get update
apt-get install -y python3 python3-venv python3-pip git

mkdir -p "$APP_DIR"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" submodule update --init --recursive
fi
if [ ! -d "$APP_DIR/.venv" ]; then
  python3 -m venv "$APP_DIR/.venv"
fi

"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

if [ ! -f "$APP_DIR/.env" ] && [ -f "$APP_DIR/.env.example" ]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  chmod 600 "$APP_DIR/.env"
  echo "Created $APP_DIR/.env — edit it with your FDB_SMTP_PASS and GEMINI_API_KEY."
fi

cp "$APP_DIR/deploy/fdb-runner.service" /etc/systemd/system/fdb-runner.service
cp "$APP_DIR/deploy/fdb-runner.timer" /etc/systemd/system/fdb-runner.timer
cp "$APP_DIR/deploy/fdb-dashboard.service" /etc/systemd/system/fdb-dashboard.service
systemctl daemon-reload
systemctl enable --now fdb-runner.timer
systemctl enable --now fdb-dashboard.service

echo "Setup complete. Next:"
echo "  1. Edit $APP_DIR/.env"
echo "  2. Run initial profile setup: $APP_DIR/.venv/bin/python $APP_DIR/upstream/fuck_data_brokers.py setup"
echo "  3. Test a dry run: $APP_DIR/.venv/bin/python -m wrapper.runner --dry-run"
