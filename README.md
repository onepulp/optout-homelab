<p align="center">
  <img src="docs/logo.png" alt="optout-homelab logo" width="120" />
</p>

# optout-homelab

A self-hosted **Web Dashboard**, **daily automation runner**, **action-needed notifier**, and **PII-safe Bring-Your-Own-AI triage** companion for [`gary23w/f-ck_data_brokers`](https://github.com/gary23w/f-ck_data_brokers).

[`gary23w/f-ck_data_brokers`](https://github.com/gary23w/f-ck_data_brokers) is an open-source, zero-dependency Python tool that helps take your personal information off data broker lists. Rather than scraping the web first, it **proactively sends automated legal deletion and opt-out emails** across ~960+ registered data brokers (handling ~91% automatically by email at 20/day, queuing only form-only brokers for manual submission, and sending automatic follow-ups) while sharing only minimal identifiers.

**`optout-homelab`** wraps that engine for **homelabs, Docker, Linux, and Proxmox** so you can run it hands-off 24/7.

![optout-homelab Dashboard](docs/screenshot.png)

## What `optout-homelab` Adds
- **Web Dashboard:**
  - **Overview:** Stats, AI-triaged replies, Manual Web Queue (`Mark Form Sent`, `Not Relevant`, `Requests Sensitive Info`), and Breakdown by Status.
  - **Setup:** Browser-based profile onboarding, email password, and AI model settings (no SSH required).
  - **My Details:** One-click copy/paste buttons (plus **Copy All**) for your minimal opt-out details.
  - **Activity Logs:** Action tally cards, daily runner history, restorable Not Relevant items, and recent broker events.
  - **Guide:** Built-in field guide for handling broker edge cases.
- **PII-Safe Bring-Your-Own-AI Triage:** When the built-in deterministic classifier marks a reply as `unclear`, `wrapper/pii.py` strips your name, email, and location into placeholders (`[USER_NAME]`, etc.) before calling your chosen model (**Google Gemini**, **Ollama**, **OpenAI**, **OpenRouter**, or any OpenAI-compatible endpoint) to classify the reply, extract verification links, and draft legal pushbacks.
- **Unattended Daily Runs & Alerts:** Runs daily via `systemd` (Proxmox LXC) or Docker Compose, polling your mailbox (Gmail, Outlook, Yahoo, iCloud, or custom IMAP) and emailing or notifying you (ntfy/Discord) with a link to your dashboard only when human action is needed.

---

## Requirements
- **Your Own Email Account (SMTP + IMAP):** Required to send deletion requests and read broker replies automatically. Works with **Gmail, Outlook, Yahoo, iCloud, or any custom IMAP/SMTP server** using an **App Password** (`FDB_SMTP_PASS`). *(A dedicated/burner email address is recommended so broker replies stay separate from your main inbox.)*
- **Optional AI Model (Bring Your Own):** A **Google Gemini** API key, local **Ollama**, or any **OpenAI-compatible** endpoint to triage `unclear` replies.
- **Host:** Docker / Docker Compose, Linux, or Proxmox LXC (`Python 3.8+`) — runs alongside Home Assistant and integrates via REST sensors & webhooks.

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
   Set `FDB_SMTP_PASS` (your email App Password), `AI_PROVIDER` (`gemini`, `ollama`, or `openai`), your API key/model, `ALERT_EMAIL_TO`, and `DASHBOARD_PASS`.
3. Start the stack (pulls the prebuilt multi-arch `ghcr.io/onepulp/optout-homelab:latest` image):
   ```bash
   docker compose up -d
   ```
4. Open `http://localhost:8080/setup` in your browser to save your profile.

---

## Quick Start: Proxmox VE (Debian 12 LXC)
**One-line install** (run on your Proxmox host shell):
```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/onepulp/optout-homelab/main/deploy/create_lxc.sh)"
```
Or manually inside an existing Debian 12 LXC:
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

## Optional: Keep Your Inbox Clean (Email Filter Setup)
If you use your main email instead of a burner address, broker replies can fill your inbox quickly. Set up a mail filter before your first run:
1. Create a folder/label named **`DataBroker`**.
2. Create a filter matching **Has the words**:
   ```text
   "req-" OR "optout@" OR "privacy@" OR "datasubject.com" OR "Data Rights Request"
   ```
   Set it to **Skip the Inbox (Archive)** and apply **`DataBroker`**.
3. Set `FDB_IMAP_FOLDERS=INBOX,DataBroker` in `.env` so the runner still reads all replies from that folder while keeping your main inbox clean.

---

## Home Assistant Integration
- **Dashboard Embed:** Add `http://<host-ip>:8080` as a Home Assistant **Webpage Card** or **Sidebar Panel**.
- **Sensors (`/api/status`):** Add a REST sensor to `configuration.yaml` to track `forms_waiting`, `requests`, `deleted_or_no_record`, and `ai_triaged`:
  ```yaml
  rest:
    - resource: http://<host-ip>:8080/api/status
      scan_interval: 300
      sensor:
        - name: "OptOut Forms Waiting"
          value_template: "{{ value_json.forms_waiting }}"
        - name: "OptOut Deleted"
          value_template: "{{ value_json.deleted_or_no_record }}"
  ```
- **Push Alerts:** Create a Webhook-triggered automation in Home Assistant and set `HA_WEBHOOK_URL` in `.env` to receive mobile push notifications when action is needed.

---

## Credits & License
- Core opt-out engine & broker registry: [`gary23w/f-ck_data_brokers`](https://github.com/gary23w/f-ck_data_brokers) (MIT License).
- Wrapper, dashboard, and deployment scripts: MIT License (see [LICENSE](LICENSE)).
