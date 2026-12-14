"""Lightweight FastAPI web dashboard for reviewing Gemini triage, forms, and broker actions."""

import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse

ROOT_DIR = Path(__file__).resolve().parent.parent
UPSTREAM_SRC = ROOT_DIR / "upstream" / "src"
if str(UPSTREAM_SRC) not in sys.path:
    sys.path.insert(0, str(UPSTREAM_SRC))

from fuck_data_brokers import (  # noqa: E402
    VERSION,
    commands,
    errors,
    formcheck,
    person,
    records,
    replies,
    roster,
    storage,
    tracker,
)

app = FastAPI(title="f-ck_data_brokers Dashboard")

_UPDATE_CACHE = {"checked_at": 0.0, "info": None}
_UPDATE_TTL_SECONDS = 6 * 3600
_COMMIT_FILE = ROOT_DIR / ".upstream_commit"
_RAW_INIT_URL = "https://raw.githubusercontent.com/gary23w/f-ck_data_brokers/main/src/fuck_data_brokers/__init__.py"
_COMPARE_URL = "https://api.github.com/repos/gary23w/f-ck_data_brokers/compare/{base}...main"


def _esc(val: object) -> str:
    return html.escape(str(val or ""), quote=True)


def _local_upstream_commit() -> str:
    if _COMMIT_FILE.exists():
        return _COMMIT_FILE.read_text(encoding="utf-8").strip()[:7]
    return ""


def check_upstream_update() -> dict:
    """Check GitHub for a newer upstream VERSION number and summarize changes (cached 6h)."""
    now = time.time()
    if _UPDATE_CACHE["info"] is not None and (now - _UPDATE_CACHE["checked_at"]) < _UPDATE_TTL_SECONDS:
        return _UPDATE_CACHE["info"]

    local_sha = _local_upstream_commit()
    info = {
        "current": VERSION,
        "latest": VERSION,
        "update_available": False,
        "changes": [],
        "error": "",
    }
    try:
        req = urllib.request.Request(
            _RAW_INIT_URL,
            headers={"User-Agent": f"fuck_data_brokers/{VERSION}"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = resp.read(64 * 1024).decode("utf-8", errors="replace")
        match = re.search(r"^VERSION\s*=\s*['\"]([^'\"]+)['\"]", body, re.MULTILINE)
        if match:
            remote_ver = match.group(1)
            info["latest"] = remote_ver
            info["update_available"] = bool(commands.newer(VERSION, remote_ver))

        if info["update_available"] and local_sha:
            cmp_req = urllib.request.Request(
                _COMPARE_URL.format(base=local_sha),
                headers={
                    "User-Agent": f"fuck_data_brokers/{VERSION}",
                    "Accept": "application/vnd.github+json",
                },
            )
            with urllib.request.urlopen(cmp_req, timeout=5) as cmp_resp:
                cmp_data = json.loads(cmp_resp.read(512 * 1024))
            info["changes"] = [
                c["commit"]["message"].splitlines()[0]
                for c in (cmp_data.get("commits") or [])[-10:]
            ]
    except Exception as exc:
        info["error"] = str(exc)

    _UPDATE_CACHE["checked_at"] = now
    _UPDATE_CACHE["info"] = info
    return info


def _render_dashboard(state: dict, q: str = "", msg: str = "") -> str:
    summary = tracker.status(state)
    profile = state.get("profile") or {}
    triage_items = [
        (key, item)
        for key, item in (state.get("_gemini_triage_cache") or {}).items()
        if isinstance(item, dict) and not item.get("dismissed") and item.get("ref")
    ]
    triage_history = [
        item
        for item in (state.get("_gemini_triage_cache") or {}).values()
        if isinstance(item, dict) and item.get("ref")
    ]
    form_reqs = [r for r in (state.get("requests") or {}).values() if records.form_waiting(r)]

    stat_cards = "".join(
        f"<div class='card'><div class='num'>{_esc(v)}</div><div class='lbl'>{_esc(k)}</div></div>"
        for k, v in [
            ("Brokers Known", summary.get("brokers_known", 0)),
            ("Total Requests", summary.get("requests", 0)),
            ("Overdue", summary.get("overdue", 0)),
            ("Forms Waiting", len(form_reqs)),
            ("AI Triaged", len(triage_items)),
        ]
    )

    state_rows = "".join(
        f"<tr><td>{_esc(k)}</td><td><strong>{_esc(v)}</strong></td></tr>"
        for k, v in (summary.get("by_state") or {}).items()
    )

    triage_html = ""
    for key, item in triage_items:
        url_html = (
            f"<p><strong>Verification Link:</strong> <a href='{_esc(item['verification_url'])}' target='_blank' rel='noopener'>{_esc(item['verification_url'])}</a></p>"
            if item.get("verification_url")
            else ""
        )
        draft_html = ""
        if item.get("draft_escalation"):
            draft_html = (
                f"<details><summary>Gemini Draft Escalation</summary>"
                f"<pre id='draft-{_esc(item['ref'])}'>{_esc(item['draft_escalation'])}</pre>"
                f"<button type='button' onclick=\"copyText('draft-{_esc(item['ref'])}')\">Copy Draft</button>"
                f"</details>"
            )
        teach_html = ""
        if item.get("suggested_teach_phrase") and item.get("meaning") != "unclear":
            teach_html = (
                f"<form method='post' action='/teach-rule' style='display:inline'>"
                f"<input type='hidden' name='kind' value='{_esc(item['meaning'])}'>"
                f"<input type='hidden' name='phrase' value='{_esc(item['suggested_teach_phrase'])}'>"
                f"<button type='submit' class='btn-secondary'>Teach: \"{_esc(item['suggested_teach_phrase'])}\"</button>"
                f"</form>"
            )
        triage_html += f"""
        <div class='item'>
          <div class='item-head'>
            <strong>{_esc(item.get('broker'))}</strong> <code>{_esc(item.get('ref'))}</code>
            <span class='badge'>{_esc(item.get('meaning'))} ({int(float(item.get('confidence', 0)) * 100)}%)</span>
          </div>
          <p>{_esc(item.get('summary'))}</p>
          {url_html}
          {draft_html}
          <div class='actions'>
            {teach_html}
            <form method='post' action='/dismiss-triage' style='display:inline'>
              <input type='hidden' name='cache_key' value='{_esc(key)}'>
              <button type='submit' class='btn-secondary'>Mark Reviewed</button>
            </form>
          </div>
        </div>"""
    if not triage_html:
        triage_html = "<p class='muted'>No pending Gemini-triaged replies.</p>"

    if triage_history:
        hist_rows = "".join(
            f"<li><strong>{_esc(h.get('broker'))}</strong> (<code>{_esc(h.get('ref'))}</code>) &rarr; "
            f"<span class='badge'>{_esc(h.get('meaning'))} ({int(float(h.get('confidence', 0)) * 100)}%)</span> "
            f"{_esc(h.get('summary'))}</li>"
            for h in triage_history
        )
        triage_history_html = (
            f"<details style='margin:8px 0 18px'><summary class='muted'>Gemini History ({len(triage_history)} triaged total)</summary>"
            f"<ul style='margin:8px 0 0 18px'>{hist_rows}</ul></details>"
        )
    else:
        triage_history_html = (
            "<p class='muted'>Gemini History: 0 replies triaged yet "
            "(Gemini only runs when a broker reply is marked <code>unclear</code> by the built-in classifier).</p>"
        )

    forms_html = ""
    for r in form_reqs[:50]:
        broker_name = (state.get("brokers") or {}).get(r["broker"], {}).get("name", r["broker"])
        form_url = formcheck.request_form(state, r)
        emails = ", ".join(person.lookup_emails(profile)) if profile else ""
        fc = r.get("form_check") or {}
        fc_html = (
            f"<p class='muted'>Form check: {_esc(fc.get('meaning', ''))}</p>"
            if fc.get("meaning")
            else ""
        )
        forms_html += f"""
        <div class='item'>
          <div class='item-head'>
            <strong>{_esc(broker_name)}</strong> <code>{_esc(r['ref'])}</code>
          </div>
          <p>Form: <a href='{_esc(form_url)}' target='_blank' rel='noopener'>{_esc(form_url)}</a></p>
          <p class='muted'>Use: {_esc(profile.get('name', ''))} | {_esc(emails)} | {_esc(profile.get('city', ''))} {_esc(profile.get('region', ''))}</p>
          {fc_html}
          <div class='actions'>
            <form method='post' action='/check-form' style='display:inline'>
              <input type='hidden' name='ref' value='{_esc(r['ref'])}'>
              <button type='submit' class='btn-secondary'>Check Form Fields</button>
            </form>
            <form method='post' action='/mark-sent' style='display:inline'>
              <input type='hidden' name='ref' value='{_esc(r['ref'])}'>
              <button type='submit'>Mark Form Sent</button>
            </form>
            <form method='post' action='/demands-id' style='display:inline'>
              <input type='hidden' name='ref' value='{_esc(r['ref'])}'>
              <button type='submit' class='btn-danger'>Demands ID</button>
            </form>
          </div>
        </div>"""
    if not forms_html:
        forms_html = "<p class='muted'>No web forms waiting right now.</p>"

    upd = check_upstream_update()
    repo_link = "<a href='https://github.com/gary23w/f-ck_data_brokers' target='_blank' rel='noopener'>gary23w/f-ck_data_brokers</a>"
    if upd.get("update_available"):
        changes_list = "".join(f"<li>{_esc(c)}</li>" for c in upd.get("changes") or [])
        changes_html = f"<ul style='margin:6px 0 0 18px'>{changes_list}</ul>" if changes_list else ""
        upd_html = (
            f"<div class='banner-warn'>{repo_link} update available: "
            f"<strong>v{_esc(upd['latest'])}</strong> (running v{_esc(upd['current'])})"
            f"{changes_html}</div>"
        )
    elif upd.get("error"):
        upd_html = f"<span class='muted'>{repo_link} v{_esc(upd['current'])} (update check unavailable)</span>"
    else:
        upd_html = f"<span class='muted'>{repo_link} v{_esc(upd['current'])} (up to date)</span>"

    msg_html = f"<div class='banner-ok'>{_esc(msg)}</div>" if msg else ""
    last_ts = state.get("_last_run_at")
    last_run_str = (
        datetime.fromtimestamp(float(last_ts), tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        if last_ts
        else "Pending first scheduled run"
    )

    return f"""<!doctype html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>f-ck_data_brokers Dashboard</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background:#0f172a; color:#e2e8f0; max-width:960px; margin:24px auto; padding:0 16px; }}
  h1,h2 {{ color:#f8fafc; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:12px; margin:16px 0 24px; }}
  .card, .item {{ background:#1e293b; border:1px solid #334155; border-radius:8px; padding:14px; }}
  .item {{ margin-bottom:12px; }}
  .banner-warn {{ background:#78350f; border:1px solid #f59e0b; color:#fef3c7; padding:10px 14px; border-radius:8px; margin:10px 0 16px; }}
  .banner-ok {{ background:#064e3b; border:1px solid #10b981; color:#d1fae5; padding:10px 14px; border-radius:8px; margin:10px 0 16px; }}
  .num {{ font-size:1.8rem; font-weight:700; color:#38bdf8; }}
  .lbl {{ font-size:0.85rem; color:#94a3b8; }}
  .item-head {{ display:flex; gap:10px; align-items:center; flex-wrap:wrap; }}
  .actions {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:10px; }}
  .toolbar {{ display:flex; gap:10px; flex-wrap:wrap; align-items:center; margin:12px 0 18px; }}
  input[type=text] {{ background:#1e293b; color:#e2e8f0; border:1px solid #475569; padding:8px 12px; border-radius:6px; min-width:220px; }}
  .badge {{ background:#0369a1; color:#e0f2fe; padding:2px 8px; border-radius:999px; font-size:0.8rem; }}
  .muted {{ color:#94a3b8; font-size:0.9rem; }}
  a {{ color:#38bdf8; }}
  pre {{ background:#0f172a; padding:10px; border-radius:6px; overflow-x:auto; white-space:pre-wrap; }}
  button {{ background:#0284c7; color:white; border:none; padding:7px 12px; border-radius:6px; cursor:pointer; }}
  button.btn-secondary {{ background:#475569; }}
  button.btn-danger {{ background:#b91c1c; }}
  table {{ width:100%; border-collapse:collapse; background:#1e293b; border-radius:8px; overflow:hidden; }}
  td {{ padding:8px 12px; border-bottom:1px solid #334155; }}
</style>
<script>
function copyText(id) {{
  const el = document.getElementById(id);
  if (el) navigator.clipboard.writeText(el.innerText);
}}
</script>
</head>
<body>
  <h1>f-ck_data_brokers Dashboard</h1>
  <p class='muted'>
    <a href='/'>Overview</a> &middot; <a href='/details'>My Details</a> &middot; <a href='/logs'>Activity Logs</a> &middot; <a href='/guide'>Guide</a> &middot;
    Profile: {_esc(summary.get('you') or 'Not configured — run setup')} &middot;
    Last daily run: {_esc(last_run_str)} &middot; {upd_html}
  </p>
  {msg_html}
  <div class='grid'>{stat_cards}</div>
  <h2>Gemini Triaged Replies (Action Needed)</h2>
  {triage_html}
  {triage_history_html}
  <h2>Manual Web Queue ({len(form_reqs)} forms waiting)</h2>
  <p class='muted'>Tip: You might need to temporarily pause <a href='http://10.0.0.223' target='_blank' rel='noopener'>AdGuard Home (10.0.0.223)</a>, Pi-hole, or any browser ad blockers to access some of these forms. <a href='/details'>Open My Details (Copy/Paste)</a></p>
  {forms_html}
  <h2>Breakdown by State</h2>
  <table>{state_rows or '<tr><td class="muted">No requests yet.</td></tr>'}</table>
</body>
</html>"""


def _redirect_msg(msg: str) -> RedirectResponse:
    return RedirectResponse("/?msg=" + urllib.parse.quote(msg), status_code=303)


@app.get("/", response_class=HTMLResponse)
def index(q: str = Query(default=""), msg: str = Query(default="")) -> HTMLResponse:
    with storage.one_at_a_time():
        state = storage.load()
    return HTMLResponse(_render_dashboard(state, q=q, msg=msg))


def _render_logs(state: dict) -> str:
    requests_vals = list((state.get("requests") or {}).values())
    tally_counts = [
        ("Total Requests", len(requests_vals)),
        (
            "Letters Sent",
            sum(
                1
                for r in requests_vals
                if r.get("sent_at") or r.get("state") in ("sent", "acknowledged", "answered", "done", "no_record", "refused", "bounced")
            ),
        ),
        ("Deleted / No Record", sum(1 for r in requests_vals if r.get("state") in ("done", "no_record"))),
        ("Waiting Reply", sum(1 for r in requests_vals if r.get("state") in ("sent", "acknowledged", "answered"))),
        ("Forms Waiting", sum(1 for r in requests_vals if records.form_waiting(r))),
        ("Gemini Triaged", len([v for v in (state.get("_gemini_triage_cache") or {}).values() if isinstance(v, dict) and v.get("ref")])),
    ]
    tally_cards = "".join(
        f"<div class='card'><div class='num'>{_esc(v)}</div><div class='lbl'>{_esc(k)}</div></div>"
        for k, v in tally_counts
    )

    run_history = list(reversed(state.get("_run_history") or []))
    run_rows = ""
    for run in run_history[:50]:
        ts = datetime.fromtimestamp(float(run.get("ts", 0)), tz=timezone.utc).strftime(
            "%Y-%m-%d %H:%M UTC"
        )
        notes = "; ".join(run.get("notes") or [])
        run_rows += (
            f"<tr><td>{_esc(ts)}</td><td>{_esc(run.get('letters_written', 0))}</td>"
            f"<td>{_esc(run.get('sent', 0))}</td><td>{_esc(run.get('reminders_written', 0))}</td>"
            f"<td>{_esc(run.get('forms_waiting', 0))}</td><td>{_esc(run.get('triaged', 0))}</td>"
            f"<td class='muted'>{_esc(notes)}</td></tr>"
        )

    events = []
    brokers = state.get("brokers") or {}
    for ref, req in (state.get("requests") or {}).items():
        b_name = (brokers.get(req.get("broker", "")) or {}).get("name", req.get("broker", ""))
        for entry in req.get("log") or []:
            if isinstance(entry, dict):
                events.append((float(entry.get("at") or 0), b_name, ref, str(entry.get("what") or "")))
            elif isinstance(entry, str):
                events.append((float(req.get("sent_at") or 0), b_name, ref, entry))
    events.sort(key=lambda e: e[0], reverse=True)

    event_rows = ""
    for at, b_name, ref, what in events[:100]:
        ts = datetime.fromtimestamp(at, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if at else "-"
        event_rows += (
            f"<tr><td>{_esc(ts)}</td><td><strong>{_esc(b_name)}</strong> <code>{_esc(ref)}</code></td>"
            f"<td>{_esc(what)}</td></tr>"
        )

    return f"""<!doctype html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>Activity Logs — f-ck_data_brokers</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background:#0f172a; color:#e2e8f0; max-width:960px; margin:24px auto; padding:0 16px; }}
  h1,h2 {{ color:#f8fafc; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(130px,1fr)); gap:12px; margin:16px 0 24px; }}
  .card {{ background:#1e293b; border:1px solid #334155; border-radius:8px; padding:14px; }}
  .num {{ font-size:1.7rem; font-weight:700; color:#38bdf8; }}
  .lbl {{ font-size:0.85rem; color:#94a3b8; }}
  .muted {{ color:#94a3b8; font-size:0.9rem; }}
  a {{ color:#38bdf8; }}
  table {{ width:100%; border-collapse:collapse; background:#1e293b; border-radius:8px; overflow:hidden; margin-bottom:24px; }}
  th, td {{ padding:8px 12px; border-bottom:1px solid #334155; text-align:left; font-size:0.9rem; }}
  th {{ background:#0f172a; color:#94a3b8; }}
</style>
</head>
<body>
  <h1>Activity Logs</h1>
  <p class='muted'><a href='/'>&larr; Overview</a> &middot; <a href='/details'>My Details</a> &middot; <a href='/guide'>Guide</a> &middot; <a href='/logs'>Refresh Logs</a></p>
  <div class='grid'>{tally_cards}</div>
  <h2>Daily Runner History</h2>
  <table>
    <tr><th>Time</th><th>Written</th><th>Sent</th><th>Reminders</th><th>Forms</th><th>Gemini</th><th>Notes</th></tr>
    {run_rows or '<tr><td colspan="7" class="muted">No scheduled runs recorded yet (future runs will appear here).</td></tr>'}
  </table>
  <h2>Recent Broker Activity (Latest 100 Events)</h2>
  <table>
    <tr><th>Time</th><th>Broker</th><th>Event</th></tr>
    {event_rows or '<tr><td colspan="3" class="muted">No broker events recorded yet.</td></tr>'}
  </table>
</body>
</html>"""


@app.get("/logs", response_class=HTMLResponse)
def logs_page() -> HTMLResponse:
    with storage.one_at_a_time():
        state = storage.load()
    return HTMLResponse(_render_logs(state))


def _render_details(state: dict) -> str:
    profile = state.get("profile") or {}
    emails = ", ".join(person.lookup_emails(profile)) if profile else ""
    req_text = (
        f"Please delete all personal information you hold about {profile.get('name', '')} "
        f"({profile.get('email', '')}, {profile.get('city', '')}, {profile.get('region', '')}) "
        f"and opt me out of any sale or sharing of my data."
    )
    fields = [
        ("Full Name", profile.get("name", "")),
        ("Email", emails),
        ("City", profile.get("city", "")),
        ("State / Region", profile.get("region", "")),
        ("Country", profile.get("country", "")),
        ("Jurisdiction", profile.get("place", "")),
        ("Standard Request Text", req_text),
    ]
    rows = ""
    all_lines = []
    for idx, (lbl, val) in enumerate(fields):
        if not val:
            continue
        all_lines.append(f"{lbl}: {val}")
        rows += (
            f"<tr><td><strong>{_esc(lbl)}</strong></td>"
            f"<td id='det-{idx}'>{_esc(val)}</td>"
            f"<td style='width:90px'><button type='button' onclick=\"copyText('det-{idx}')\">Copy</button></td></tr>"
        )
    all_block = "\n".join(all_lines)

    return f"""<!doctype html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>My Details — f-ck_data_brokers</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background:#0f172a; color:#e2e8f0; max-width:960px; margin:24px auto; padding:0 16px; }}
  h1 {{ color:#f8fafc; }}
  .muted {{ color:#94a3b8; font-size:0.9rem; }}
  a {{ color:#38bdf8; }}
  table {{ width:100%; border-collapse:collapse; background:#1e293b; border-radius:8px; overflow:hidden; margin:16px 0; }}
  td {{ padding:10px 12px; border-bottom:1px solid #334155; vertical-align:top; }}
  button {{ background:#0284c7; color:white; border:none; padding:7px 12px; border-radius:6px; cursor:pointer; }}
  pre {{ display:none; }}
</style>
<script>
function copyText(id) {{
  const el = document.getElementById(id);
  if (el) navigator.clipboard.writeText(el.innerText);
}}
</script>
</head>
<body>
  <h1>My Details (Minimal Opt-Out Info)</h1>
  <p class='muted'><a href='/'>&larr; Overview</a> &middot; <a href='/logs'>Activity Logs</a> &middot; <a href='/guide'>Guide</a></p>
  <p><button type='button' onclick="copyText('det-all')">Copy All</button></p>
  <pre id='det-all'>{_esc(all_block)}</pre>
  <table>{rows or '<tr><td class="muted">No profile configured.</td></tr>'}</table>
</body>
</html>"""


@app.get("/details", response_class=HTMLResponse)
def details_page() -> HTMLResponse:
    with storage.one_at_a_time():
        state = storage.load()
    return HTMLResponse(_render_details(state))


@app.get("/guide", response_class=HTMLResponse)
def guide_page() -> HTMLResponse:
    html_body = """<!doctype html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>Guide — f-ck_data_brokers</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; background:#0f172a; color:#e2e8f0; max-width:960px; margin:24px auto; padding:0 16px; line-height:1.5; }
  h1,h2 { color:#f8fafc; }
  .card { background:#1e293b; border:1px solid #334155; border-radius:8px; padding:14px 18px; margin-bottom:14px; }
  .muted { color:#94a3b8; font-size:0.9rem; }
  a { color:#38bdf8; }
  code { background:#0f172a; padding:2px 6px; border-radius:4px; }
</style>
</head>
<body>
  <h1>Field Guide: Handling Data Brokers</h1>
  <p class='muted'><a href='/'>&larr; Overview</a> &middot; <a href='/details'>My Details</a> &middot; <a href='/logs'>Activity Logs</a></p>

  <div class='card'>
    <strong>What This App Does</strong>
    <p><strong>Proactive Opt-Outs (No Web Scraping):</strong> Runs <a href='https://github.com/gary23w/f-ck_data_brokers' target='_blank' rel='noopener'>gary23w/f-ck_data_brokers</a> (962 data brokers) daily on your Proxmox server. It does <strong>not</strong> search or scrape the web for your data first—instead, it proactively sends legal deletion requests across registered brokers (covering both public people-search sites and behind-the-scenes brokers), tracks 30/45-day deadlines, and follows up automatically.</p>
    <p><strong>Data Minimization:</strong> Only shares your name, email, city, and state—never your street address, phone number, DOB, SSN, or photo ID.</p>
    <p><strong>Gemini AI Triage:</strong> Checks your Gmail for broker replies and uses Gemini (with your personal details redacted locally first) to summarize unclear replies, surface verification links, and draft legal pushbacks.</p>
    <p><strong>Web Dashboard &amp; Alerts:</strong> Emails you when human action is needed so you can work web-only forms, copy your minimal details (<a href='/details'>My Details</a>), and review activity (<a href='/logs'>Activity Logs</a>).</p>
  </div>

  <div class='card'>
    <strong>1. Why only ~20 letters &amp; ~20 forms at a time (out of 962 brokers)</strong>
    <p>The daily runner limits each run to <strong>20 new email requests</strong> and <strong>20 new web forms</strong> so Gmail isn't flagged for bulk sending and your Manual Web Queue stays manageable. Brokers come from state registries without searching for you first—if a form is for another state's residents (e.g. Colorado) or has no record on you, click <strong>Mark Form Sent</strong> to clear it.</p>
  </div>

  <div class='card'>
    <strong>2. Site won't load on home Wi-Fi</strong>
    <p><a href='http://10.0.0.223' target='_blank' rel='noopener'>AdGuard Home (10.0.0.223)</a> or Pi-hole blocks many ad-tech and data-broker domains. Pause AdGuard for 5–15 minutes or temporarily enable <strong>Secure DNS (DoH)</strong> in your browser while working forms.</p>
  </div>

  <div class='card'>
    <strong>3. Cloudflare challenge loop (<code>?__cf_chl_rt_tk=...</code>) or "Sorry, you've been blocked"</strong>
    <p>Strip <code>?__cf_chl_rt_tk=...</code> and reload the clean URL. Turn off browser blockers (uBlock Origin, Brave Shields), VPN, or iCloud Private Relay for that tab and allow cookies. If a site still says <em>"Sorry, you've been blocked"</em>, click <strong>Demands ID</strong> to move it out of your Manual Web Queue.</p>
  </div>

  <div class='card'>
    <strong>4. Form asks for a "Page / Listing URL to redact"</strong>
    <p>Search your name directly on that broker's website. If a listing appears, copy its URL from the address bar and paste it into the form. If <strong>no listing appears</strong>, they have no public record on you—click <strong>Mark Form Sent</strong>.</p>
  </div>

  <div class='card'>
    <strong>5. Form says "Check your email to verify"</strong>
    <p>Check your <strong><code>DataBroker</code></strong> label in Gmail right away (many verification links expire in 1–24 hours). Only click the link if it points to that broker's own website.</p>
  </div>

  <div class='card'>
    <strong>6. Form demands Photo ID, SSN, DOB, phone number, or street address</strong>
    <p>Never upload an ID or enter extra sensitive details—close the tab and click <strong>Demands ID</strong> on the dashboard.</p>
  </div>

  <div class='card'>
    <strong>7. "Check Form Fields" says <code>403 Forbidden</code></strong>
    <p>Expected for WAF-protected broker forms; open the form link directly in your browser.</p>
  </div>
</body>
</html>"""
    return HTMLResponse(html_body)


@app.post("/mark-sent")
def mark_sent(ref: str = Form(...)) -> RedirectResponse:
    try:
        with storage.one_at_a_time():
            state = storage.load()
            tracker.record_sent(state, [ref.strip()])
            storage.save(state)
        return _redirect_msg(f"Marked {ref.strip()} as sent.")
    except errors.Oops as exc:
        return _redirect_msg(f"Notice: {exc}")


@app.post("/check-form")
def check_form(ref: str = Form(...)) -> RedirectResponse:
    try:
        with storage.one_at_a_time():
            state = storage.load()
            res = formcheck.form_check(state, ref.strip(), "")
            storage.save(state)
        return _redirect_msg(f"Checked form for {res.get('broker', ref)}: {res.get('meaning', 'done')}")
    except errors.Oops as exc:
        return _redirect_msg(f"Could not auto-check form ({exc}) — open the form link directly in your browser.")


@app.post("/demands-id")
def demands_id(ref: str = Form(...)) -> RedirectResponse:
    try:
        with storage.one_at_a_time():
            state = storage.load()
            tracker.form_demands_id(state, ref.strip())
            storage.save(state)
        return _redirect_msg(f"Flagged {ref.strip()} as demanding ID (moved to email/complaint flow).")
    except errors.Oops as exc:
        return _redirect_msg(f"Notice: {exc}")


@app.post("/run-chase")
def run_chase() -> RedirectResponse:
    with storage.one_at_a_time():
        state = storage.load()
        out = tracker.chase(state)
        storage.save(state)
    return _redirect_msg(
        f"Chase complete: {len(out.get('reminders', []))} reminders written, "
        f"{len(out.get('complaints', []))} complaints ready."
    )


@app.post("/skip-broker")
def skip_broker(text: str = Form(...), undo: str = Form(default="no")) -> RedirectResponse:
    with storage.one_at_a_time():
        state = storage.load()
        roster.skip_brokers(state, text.strip(), undo.strip().lower() == "yes")
        storage.save(state)
    action = "Unskipped" if undo.strip().lower() == "yes" else "Skipped"
    return _redirect_msg(f"{action} brokers matching '{text.strip()}'.")


@app.post("/write-letter")
def write_letter(match: str = Form(...)) -> RedirectResponse:
    with storage.one_at_a_time():
        state = storage.load()
        made = tracker.prepare(state, 10, match.strip())
        storage.save(state)
    return _redirect_msg(f"Wrote {len(made)} draft letter(s) matching '{match.strip()}'.")


@app.post("/teach-rule")
def teach_rule(kind: str = Form(...), phrase: str = Form(...)) -> RedirectResponse:
    with storage.one_at_a_time():
        state = storage.load()
        res = replies.teach(state, kind.strip(), phrase.strip())
        storage.save(state)
    return _redirect_msg(f"Taught rule '{phrase.strip()}' -> {kind.strip()} (total: {res.get('rules_you_taught')}).")


@app.post("/dismiss-triage")
def dismiss_triage(cache_key: str = Form(...)) -> RedirectResponse:
    with storage.one_at_a_time():
        state = storage.load()
        item = (state.get("_gemini_triage_cache") or {}).get(cache_key)
        if isinstance(item, dict):
            item["dismissed"] = True
            storage.save(state)
    return RedirectResponse("/", status_code=303)
