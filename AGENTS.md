# AGENTS.md

Guidance for AI coding assistants helping users set up or customize `optout-homelab`.

## Repository Layout
- `upstream/`: Git submodule for `gary23w/f-ck_data_brokers`. **Do not edit files inside `upstream/`** so users can pull upstream broker updates cleanly.
- `wrapper/`: FastAPI dashboard (`dashboard.py`), scheduled runner (`runner.py`), PII redactor (`pii.py`), BYO AI triage (`gemini_triage.py`), and notifications (`notify.py`).
- `deploy/`: Proxmox Debian/Ubuntu LXC setup script (`setup_lxc.sh`) and `systemd` units (`fdb-runner.service`, `fdb-runner.timer`, `fdb-dashboard.service`).
- `Dockerfile` & `docker-compose.yml`: Containerized deployment.

## Setup & Deployment
- **Docker**: Copy `.env.example` to `.env`, then run `docker compose up -d --build`. Direct the user to `http://<host>:8080/setup` to configure their profile, email App Password, and AI settings in the browser.
- **Proxmox LXC**: Clone with `--recurse-submodules` to `/opt/fuck-db` inside a Debian 12 / Ubuntu 24.04 LXC, then run `bash /opt/fuck-db/deploy/setup_lxc.sh`.

## Privacy & Security Guardrails
- **Never commit** `.env`, `state.json`, or any personal identifiers.
- **Never bypass** `wrapper/pii.py` (`redact_profile_pii`) before sending reply text to an external AI provider.
- **Protect port `8080`**: Remind users to set `DASHBOARD_PASS` or place the dashboard behind Tailscale, Cloudflare Access, or an authenticated reverse proxy—never expose it unauthenticated on the public internet.

## Verification
- Run unit tests: `python3 -m unittest discover -s tests -v`
- Test runner without sending mail: `python -m wrapper.runner --dry-run`
