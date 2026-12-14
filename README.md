# optout-homelab

A self-hosted **Web Dashboard**, **daily automation runner**, **action-needed email/webhook notifier**, and **PII-redacting Gemini AI triage** companion for [`gary23w/f-ck_data_brokers`](https://github.com/gary23w/f-ck_data_brokers).

## What It Does
- **Proactive Opt-Outs (No Web Scraping):** Uses `gary23w/f-ck_data_brokers` (~960+ registered brokers) to send legal deletion requests daily (20 emails + 20 web forms/day by default), track 30/45-day deadlines, and follow up automatically.
- **Web Dashboard (FastAPI):**
  - `/` — Overview stats, Gemini-triaged replies, Manual Web Queue, and Breakdown by Status.
  - `/setup` — Browser-based profile onboarding (no SSH required).
  - `/details` — One-click copy/paste buttons for your minimal opt-out details.
  - `/logs` — Action tally cards, daily runner history, and recent broker events.
  - `/guide` — Built-in field guide for handling broker edge cases.
- **PII-Safe Gemini AI Triage:** When the built-in deterministic classifier marks a reply as `unclear`, `wrapper/pii.py` strips your name, email, and location into placeholders (`[USER_NAME]`, etc.) before calling the Gemini API to classify the reply, extract verification links, and draft legal pushbacks.
- **Action-Needed Alerts:** Emails you (or posts to ntfy/Discord) with a link to your dashboard only when human action is needed.

---

## Security & Privacy Notes
- **Data Minimization:** Only shares your name, email, and optional city/region/country—never street addresses, DOB, SSN, or photo IDs.
- **Protect Your Dashboard:** The dashboard displays your name/email and lets you manage requests. **Do not expose port `8080` publicly without authentication.** Set `DASHBOARD_PASS` in `.env` and/or place it behind **Cloudflare Access**, **Tailscale**, or an authenticated reverse proxy.

---

## Quick Start: Docker Compose
1. Clone with the upstream submodule:
   ```bash
   git clone --recurse-submodules https://github.com/onepulp/optout-homelab.git
   cd optout-homelab
   ```
2. Create and edit `.env`:
   ```bash
   cp .env.example .env
   nano .env
   ```
   Set `FDB_SMTP_PASS` (your email App Password), `GEMINI_API_KEY`, `ALERT_EMAIL_TO`, and `DASHBOARD_PASS`.
3. Start the stack:
   ```bash
   docker compose up -d --build
   ```
4. Open `http://localhost:8080/setup` in your browser to save your profile.

---

## Quick Start: Proxmox VE (Debian 12 LXC)
1. Create an unprivileged Debian 12 LXC (`1 vCPU`, `1 GB RAM`, `8 GB disk`).
2. Inside the LXC:
   ```bash
   git clone --recurse-submodules https://github.com/onepulp/optout-homelab.git /opt/fuck-db
   bash /opt/fuck-db/deploy/setup_lxc.sh
   nano /opt/fuck-db/.env
   ```
3. Restart the dashboard after editing `.env`:
   ```bash
   systemctl restart fdb-dashboard.service
   ```
4. Open `http://<lxc-ip>:8080/setup` (or your reverse proxy / Cloudflare Tunnel URL) to configure your profile.

---

## Credits & License
- Core opt-out engine & broker registry: [`gary23w/f-ck_data_brokers`](https://github.com/gary23w/f-ck_data_brokers) (MIT License).
- Wrapper, dashboard, and deployment scripts: MIT License (see [LICENSE](LICENSE)).
