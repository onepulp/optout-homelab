"""optout-homelab: Lightweight FastAPI web dashboard for f-ck_data_brokers."""

import base64
import html
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

ROOT_DIR = Path(__file__).resolve().parent.parent
UPSTREAM_SRC = ROOT_DIR / "upstream" / "src"
LOGO_PATH = ROOT_DIR / "docs" / "logo.png"
if str(UPSTREAM_SRC) not in sys.path:
    sys.path.insert(0, str(UPSTREAM_SRC))

from fuck_data_brokers import (  # noqa: E402
    errors,
    formcheck,
    laws,
    person,
    records,
    replies,
    roster,
    storage,
    tracker,
)

from . import VERSION as APP_VERSION  # noqa: E402

app = FastAPI(title="optout-homelab Dashboard")


@app.get("/logo.png")
@app.get("/favicon.ico")
def favicon() -> Response:
    """Serve the project logo as the dashboard favicon."""
    if LOGO_PATH.is_file():
        return Response(content=LOGO_PATH.read_bytes(), media_type="image/png")
    return Response(status_code=404)


@app.middleware("http")
async def _optional_basic_auth(request: Request, call_next):
    expected = os.environ.get("DASHBOARD_PASS", "").strip()
    if expected:
        auth = request.headers.get("authorization", "")
        ok = False
        if auth.lower().startswith("basic "):
            try:
                decoded = base64.b64decode(auth[6:].strip()).decode("utf-8", errors="replace")
                _, _, pwd = decoded.partition(":")
                ok = secrets.compare_digest(pwd, expected)
            except Exception:
                ok = False
        if not ok:
            return Response(
                content="Authentication required",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="optout-homelab"'},
            )
    return await call_next(request)

_UPDATE_CACHE = {"checked_at": 0.0, "info": None}
_UPDATE_TTL_SECONDS = 6 * 3600
_COMMIT_FILE = ROOT_DIR / ".upstream_commit"
_RAW_INIT_URL = "https://raw.githubusercontent.com/gary23w/f-ck_data_brokers/main/src/fuck_data_brokers/__init__.py"
_COMPARE_URL = "https://api.github.com/repos/gary23w/f-ck_data_brokers/compare/{base}...main"


def _esc(val: object) -> str:
    return html.escape(str(val or ""), quote=True)


_THEME_CSS = """
  :root {
    --bg: #0f172a; --card: #1e293b; --border: #334155; --text: #e2e8f0;
    --heading: #f8fafc; --muted: #94a3b8; --link: #38bdf8; --code-bg: #0f172a;
    --btn-sec: #475569; --btn-pri: #0284c7; --btn-danger: #b91c1c;
    --warn-bg: #78350f; --warn-border: #f59e0b; --warn-text: #fef3c7;
    --ok-bg: #064e3b; --ok-border: #10b981; --ok-text: #d1fae5;
  }
  html.light {
    --bg: #e2e8f0; --card: #f8fafc; --border: #94a3b8; --text: #0f172a;
    --heading: #0f172a; --muted: #475569; --link: #0369a1; --code-bg: #cbd5e1;
    --btn-sec: #475569; --btn-pri: #0284c7; --btn-danger: #dc2626;
    --warn-bg: #fef3c7; --warn-border: #d97706; --warn-text: #78350f;
    --ok-bg: #d1fae5; --ok-border: #059669; --ok-text: #064e3b;
  }
  body { font-family: system-ui, -apple-system, sans-serif; background:var(--bg); color:var(--text); max-width:960px; margin:24px auto; padding:0 16px; line-height:1.5; }
  h1,h2 { color:var(--heading); }
  .card, .item { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:14px; box-shadow:0 1px 2px rgba(15,23,42,0.08); }
  .muted { color:var(--muted); font-size:0.9rem; }
  a { color:var(--link); }
  code, pre { background:var(--code-bg); border-radius:4px; }
  code { padding:2px 6px; }
  button { background:var(--btn-pri); color:white; border:none; padding:7px 12px; border-radius:6px; cursor:pointer; }
  button.btn-secondary { background:var(--btn-sec); }
  button.btn-danger { background:var(--btn-danger); }
  table { width:100%; border-collapse:collapse; background:var(--card); border-radius:8px; overflow:hidden; margin-bottom:24px; }
  th, td { padding:8px 12px; border-bottom:1px solid var(--border); text-align:left; font-size:0.9rem; }
  th { background:var(--code-bg); color:var(--muted); }
"""

_THEME_JS = """
<script>
(function() {
  if (localStorage.getItem('theme') === 'light') document.documentElement.classList.add('light');
})();
function toggleTheme() {
  const isLight = document.documentElement.classList.toggle('light');
  localStorage.setItem('theme', isLight ? 'light' : 'dark');
  const btn = document.getElementById('theme-btn');
  if (btn) btn.innerText = isLight ? 'Dark Mode' : 'Light Mode';
}
window.addEventListener('DOMContentLoaded', function() {
  const btn = document.getElementById('theme-btn');
  if (btn) btn.innerText = document.documentElement.classList.contains('light') ? 'Dark Mode' : 'Light Mode';
});
function copyText(id) {
  const el = document.getElementById(id);
  if (el) navigator.clipboard.writeText(el.innerText);
}
</script>
"""
_THEME_BTN = "<button type='button' id='theme-btn' class='btn-secondary' onclick='toggleTheme()' style='float:right;'>Light Mode</button>"


_APP_REPO = "onepulp/optout-homelab"
_RAW_VERSION_URL = f"https://raw.githubusercontent.com/{_APP_REPO}/main/wrapper/__init__.py"
_RELEASES_URL = f"https://api.github.com/repos/{_APP_REPO}/releases/latest"


def _ver_tuple(v: str) -> tuple:
    return tuple(int(p) for p in re.findall(r"\d+", v))


def check_upstream_update() -> dict:
    """Check GitHub for a newer optout-homelab VERSION (cached 6h)."""
    now = time.time()
    if _UPDATE_CACHE["info"] is not None and (now - _UPDATE_CACHE["checked_at"]) < _UPDATE_TTL_SECONDS:
        return _UPDATE_CACHE["info"]

    info = {
        "current": APP_VERSION,
        "latest": APP_VERSION,
        "update_available": False,
        "changes": [],
        "error": "",
    }
    try:
        req = urllib.request.Request(
            _RELEASES_URL,
            headers={"User-Agent": f"optout-homelab/{APP_VERSION}", "Accept": "application/vnd.github+json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                rel = json.loads(resp.read(256 * 1024))
            remote_ver = str(rel.get("tag_name") or "").lstrip("v")
            if remote_ver:
                info["latest"] = remote_ver
                info["update_available"] = _ver_tuple(remote_ver) > _ver_tuple(APP_VERSION)
                if info["update_available"] and rel.get("body"):
                    info["changes"] = [line.strip("-* ") for line in rel["body"].splitlines() if line.strip()][:8]
        except Exception:
            raw_req = urllib.request.Request(
                _RAW_VERSION_URL,
                headers={"User-Agent": f"optout-homelab/{APP_VERSION}"},
            )
            with urllib.request.urlopen(raw_req, timeout=5) as resp:
                body = resp.read(32 * 1024).decode("utf-8", errors="replace")
            match = re.search(r"^VERSION\s*=\s*['\"]([^'\"]+)['\"]", body, re.MULTILINE)
            if match:
                remote_ver = match.group(1)
                info["latest"] = remote_ver
                info["update_available"] = _ver_tuple(remote_ver) > _ver_tuple(APP_VERSION)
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
            <form method='post' action='/mark-sent' style='display:inline'>
              <input type='hidden' name='ref' value='{_esc(r['ref'])}'>
              <button type='submit'>Mark Form Sent</button>
            </form>
            <form method='post' action='/not-relevant' style='display:inline'>
              <input type='hidden' name='ref' value='{_esc(r['ref'])}'>
              <button type='submit' class='btn-secondary'>Not Relevant</button>
            </form>
            <form method='post' action='/demands-id' style='display:inline'>
              <input type='hidden' name='ref' value='{_esc(r['ref'])}'>
              <button type='submit' class='btn-danger'>Requests Sensitive Info</button>
            </form>
          </div>
        </div>"""
    if not forms_html:
        forms_html = "<p class='muted'>No web forms waiting right now.</p>"

    upd = check_upstream_update()
    repo_link = f"<a href='https://github.com/{_APP_REPO}' target='_blank' rel='noopener'>{_APP_REPO}</a>"
    if upd.get("update_available"):
        changes_list = "".join(f"<li>{_esc(c)}</li>" for c in upd.get("changes") or [])
        changes_html = f"<ul style='margin:6px 0 0 18px'>{changes_list}</ul>" if changes_list else ""
        upd_html = (
            f"<div class='banner-warn'>{repo_link} update available: "
            f"<strong>v{_esc(upd['latest'])}</strong> (running v{_esc(upd['current'])})"
            f"{changes_html}</div>"
        )
    elif upd.get("error"):
        upd_html = f"<span class='muted'>{repo_link} v{_esc(upd['current'])}</span>"
    else:
        upd_html = f"<span class='muted'>{repo_link} v{_esc(upd['current'])} (up to date)</span>"

    msg_html = f"<div class='banner-ok'>{_esc(msg)}</div>" if msg else ""
    last_ts = state.get("_last_run_at")
    last_run_str = (
        datetime.fromtimestamp(float(last_ts), tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        if last_ts
        else "Pending first scheduled run"
    )

    adblock_url = os.environ.get("ADBLOCK_URL", "").strip()
    adblock_label = (
        f"<a href='{_esc(adblock_url)}' target='_blank' rel='noopener'>AdGuard Home / Pi-hole</a>"
        if adblock_url
        else "your AdGuard Home / Pi-hole"
    )

    return f"""<!doctype html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<link rel='icon' type='image/png' href='/logo.png'>
<title>optout-homelab Dashboard</title>
<style>
{_THEME_CSS}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:12px; margin:16px 0 24px; }}
  .item {{ margin-bottom:12px; }}
  .banner-warn {{ background:var(--warn-bg); border:1px solid var(--warn-border); color:var(--warn-text); padding:10px 14px; border-radius:8px; margin:10px 0 16px; }}
  .banner-ok {{ background:var(--ok-bg); border:1px solid var(--ok-border); color:var(--ok-text); padding:10px 14px; border-radius:8px; margin:10px 0 16px; }}
  .num {{ font-size:1.8rem; font-weight:700; color:var(--link); }}
  .lbl {{ font-size:0.85rem; color:var(--muted); }}
  .item-head {{ display:flex; gap:10px; align-items:center; flex-wrap:wrap; }}
  .actions {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:10px; }}
  .badge {{ background:#0369a1; color:#e0f2fe; padding:2px 8px; border-radius:999px; font-size:0.8rem; }}
  pre {{ padding:10px; border-radius:6px; overflow-x:auto; white-space:pre-wrap; }}
</style>
{_THEME_JS}
</head>
<body>
  {_THEME_BTN}
  <h1>optout-homelab</h1>
  <p class='muted'>
    <a href='/'>Overview</a> &middot; <a href='/details'>My Details</a> &middot; <a href='/logs'>Activity Logs</a> &middot; <a href='/guide'>Guide</a> &middot; <a href='/setup'>Setup</a> &middot;
    Profile: {_esc(summary.get('you') or 'Not configured — visit Setup')} &middot;
    Last daily run: {_esc(last_run_str)} &middot; {upd_html}
  </p>
  {msg_html}
  <div class='grid'>{stat_cards}</div>
  <h2>Gemini Triaged Replies (Action Needed)</h2>
  {triage_html}
  {triage_history_html}
  <h2>Manual Web Queue ({len(form_reqs)} forms waiting)</h2>
  <p class='muted'>Tip: You might need to temporarily pause {adblock_label}, or any browser ad blockers, to access some of these forms. <a href='/details'>Open My Details (Copy/Paste)</a></p>
  {forms_html}
  <h2>Breakdown by Status</h2>
  <table>{state_rows or '<tr><td class="muted">No requests yet.</td></tr>'}</table>
</body>
</html>"""


def _redirect_msg(msg: str) -> RedirectResponse:
    return RedirectResponse("/?msg=" + urllib.parse.quote(msg), status_code=303)


@app.get("/api/status", response_class=JSONResponse)
def api_status() -> JSONResponse:
    with storage.one_at_a_time():
        state = storage.load()
    summary = tracker.status(state)
    reqs = list((state.get("requests") or {}).values())
    return JSONResponse({
        "brokers_known": summary.get("brokers_known", 0),
        "requests": summary.get("requests", 0),
        "overdue": summary.get("overdue", 0),
        "forms_waiting": sum(1 for r in reqs if records.form_waiting(r)),
        "deleted_or_no_record": sum(1 for r in reqs if r.get("state") in ("done", "no_record")),
        "sent_waiting": sum(1 for r in reqs if r.get("state") in ("sent", "acknowledged", "answered")),
        "not_relevant": sum(1 for r in reqs if r.get("_not_relevant")),
        "ai_triaged": len([v for v in (state.get("_gemini_triage_cache") or {}).values() if isinstance(v, dict) and v.get("ref") and not v.get("dismissed")]),
        "last_run_at": state.get("_last_run_at"),
    })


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
        ("Not Relevant", sum(1 for r in requests_vals if r.get("_not_relevant"))),
        ("AI Triaged", len([v for v in (state.get("_gemini_triage_cache") or {}).values() if isinstance(v, dict) and v.get("ref")])),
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

    not_rel_rows = ""
    for ref, req in (state.get("requests") or {}).items():
        if req.get("_not_relevant"):
            b_name = (brokers.get(req.get("broker", "")) or {}).get("name", req.get("broker", ""))
            not_rel_rows += (
                f"<tr><td><strong>{_esc(b_name)}</strong> <code>{_esc(ref)}</code></td>"
                f"<td><form method='post' action='/restore-form' style='display:inline'>"
                f"<input type='hidden' name='ref' value='{_esc(ref)}'>"
                f"<button type='submit'>Restore to Queue</button></form></td></tr>"
            )

    return f"""<!doctype html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<link rel='icon' type='image/png' href='/logo.png'>
<title>Activity Logs — f-ck_data_brokers</title>
<style>
{_THEME_CSS}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(130px,1fr)); gap:12px; margin:16px 0 24px; }}
  .num {{ font-size:1.7rem; font-weight:700; color:var(--link); }}
  .lbl {{ font-size:0.85rem; color:var(--muted); }}
</style>
{_THEME_JS}
</head>
<body>
  {_THEME_BTN}
  <h1>Activity Logs</h1>
  <p class='muted'><a href='/'>&larr; Overview</a> &middot; <a href='/details'>My Details</a> &middot; <a href='/guide'>Guide</a> &middot; <a href='/logs'>Refresh Logs</a></p>
  <div class='grid'>{tally_cards}</div>
  <h2>Daily Runner History</h2>
  <table>
    <tr><th>Time</th><th>Written</th><th>Sent</th><th>Reminders</th><th>Forms</th><th>Gemini</th><th>Notes</th></tr>
    {run_rows or '<tr><td colspan="7" class="muted">No scheduled runs recorded yet (future runs will appear here).</td></tr>'}
  </table>
  <h2>Not Relevant / No Record (Restorable)</h2>
  <table>
    <tr><th>Broker</th><th>Action</th></tr>
    {not_rel_rows or '<tr><td colspan="2" class="muted">None marked as not relevant yet.</td></tr>'}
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
<link rel='icon' type='image/png' href='/logo.png'>
<title>My Details — f-ck_data_brokers</title>
<style>
{_THEME_CSS}
  pre {{ display:none; }}
</style>
{_THEME_JS}
</head>
<body>
  {_THEME_BTN}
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
    html_body = f"""<!doctype html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<link rel='icon' type='image/png' href='/logo.png'>
<title>Guide — f-ck_data_brokers</title>
<style>
{_THEME_CSS}
  .card {{ padding:14px 18px; margin-bottom:14px; }}
</style>
{_THEME_JS}
</head>
<body>
  {_THEME_BTN}
  <h1>Field Guide: Handling Data Brokers</h1>
  <p class='muted'><a href='/'>&larr; Overview</a> &middot; <a href='/details'>My Details</a> &middot; <a href='/logs'>Activity Logs</a></p>

  <div class='card'>
    <strong>What This App Does</strong>
    <p><strong>Proactive Opt-Outs (No Web Scraping):</strong> Runs <a href='https://github.com/gary23w/f-ck_data_brokers' target='_blank' rel='noopener'>gary23w/f-ck_data_brokers</a> (962 data brokers) daily in your container / homelab server. It does <strong>not</strong> search or scrape the web for your data first—instead, it proactively sends legal deletion requests across registered brokers (covering both public people-search sites and behind-the-scenes brokers), tracks 30/45-day deadlines, and follows up automatically.</p>
    <p><strong>Data Minimization:</strong> Only shares your name, email, city, and state—never your street address, phone number, DOB, SSN, or photo ID.</p>
    <p><strong>AI Triage (Bring Your Own Model):</strong> Checks your mailbox (Gmail, Outlook, Yahoo, iCloud, or custom IMAP) for broker replies and uses your configured AI model (Gemini, Ollama, OpenAI, or any OpenAI-compatible endpoint—with personal details redacted locally first) to summarize unclear replies, surface verification links, and draft legal pushbacks.</p>
    <p><strong>Web Dashboard &amp; Alerts:</strong> Emails or notifies you when human action is needed so you can work web-only forms, copy your minimal details (<a href='/details'>My Details</a>), and review activity (<a href='/logs'>Activity Logs</a>).</p>
  </div>

  <div class='card'>
    <strong>1. Most Brokers Are Automated (~91%) — Why ~20 at a Time</strong>
    <p>Out of the ~830 US-applicable brokers in the registry, <strong>~753 are handled automatically by email</strong> (at 20/day) and only <strong>~77 are form-only</strong> upfront (plus any email brokers that reply asking you to use their web form). That's why your <strong>Total Requests</strong> count includes both the emails sent automatically and the forms waiting in your <strong>Manual Web Queue</strong>.</p>
    <p>The daily runner limits each run to <strong>20 new email requests</strong> and <strong>20 new web forms</strong> so your mailbox isn't flagged for bulk sending and your queue stays manageable. Brokers come from state registries without searching for you first—if a form is for another state's residents (e.g. Colorado) or has no record on you, click <strong>Not Relevant</strong> to clear it (you can always restore it later from <a href='/logs'>Activity Logs</a>).</p>
  </div>

  <div class='card'>
    <strong>2. Broker form link won't load when clicked</strong>
    <p><strong>What to check:</strong> Network-wide DNS blockers (AdGuard Home, Pi-hole) and browser blockers often block ad-tech/data-broker domains so the page times out or fails to connect.</p>
    <p><strong>How to get around it:</strong> (1) Temporarily pause AdGuard Home / Pi-hole for 5–15 minutes (or allowlist that domain), (2) disable browser extensions like uBlock Origin / Brave Shields for that tab, (3) enable <strong>Secure DNS (DoH — DNS over HTTPS)</strong> in your browser settings (DoH sends DNS lookups directly to a public resolver like <code>1.1.1.1</code> instead of your home AdGuard/Pi-hole, bypassing blocks for just that browser without affecting the rest of your network), or (4) test the link on cellular data.</p>
  </div>

  <div class='card'>
    <strong>3. Cloudflare challenge loop (<code>?__cf_chl_rt_tk=...</code>) or "Sorry, you've been blocked"</strong>
    <p>Strip <code>?__cf_chl_rt_tk=...</code> and reload the clean URL. Turn off browser blockers (uBlock Origin, Brave Shields), VPN, or iCloud Private Relay for that tab and allow cookies. If a site still says <em>"Sorry, you've been blocked"</em>, click <strong>Requests Sensitive Info</strong> to move it out of your Manual Web Queue.</p>
  </div>

  <div class='card'>
    <strong>4. Form asks for a "Page / Listing URL to redact"</strong>
    <p>Search your name directly on that broker's website. If a listing appears, copy its URL from the address bar and paste it into the form. If <strong>no listing appears</strong>, they have no public record on you—click <strong>Not Relevant</strong>.</p>
  </div>

  <div class='card'>
    <strong>5. Form says "Check your email to verify"</strong>
    <p>Check your <strong><code>DataBroker</code></strong> folder/label in your mailbox right away (many verification links expire in 1–24 hours). Only click the link if it points to that broker's own website.</p>
    <p class='muted'><strong>Inbox Filter Tip:</strong> To keep broker replies out of your main inbox, create a mail filter matching <code>"req-" OR "optout@" OR "privacy@" OR "datasubject.com" OR "Data Rights Request"</code> that skips the inbox and applies a <code>DataBroker</code> folder/label, then set <code>FDB_IMAP_FOLDERS=INBOX,DataBroker</code> in <code>.env</code>.</p>
  </div>

  <div class='card'>
    <strong>6. Form demands Photo ID, SSN, DOB, phone number, or street address</strong>
    <p>Never upload an ID or enter extra sensitive details—close the tab and click <strong>Requests Sensitive Info</strong> on the dashboard.</p>
    <p class='muted'><strong>What clicking Requests Sensitive Info does:</strong> If the broker has an email address, the tool automatically writes a deletion letter stating you refuse to hand over ID or sensitive details and sends it on the next daily run. If they have no email address, it marks the request as <code>their only form demands ID</code> in <strong>Breakdown by Status</strong> and flags it for regulator complaint routes.</p>
  </div>
</body>
</html>"""
    return HTMLResponse(html_body)


_ENV_PATH = Path(os.environ.get("FDB_ENV_FILE") or (ROOT_DIR / ".env"))


def _read_env_file(path: Path) -> dict:
    data = {}
    if not path.exists():
        return data
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        data[k.strip()] = v.strip()
    return data


def _write_env_file(path: Path, updates: dict) -> None:
    existing = _read_env_file(path)
    existing.update(updates)
    lines = [f"{k}={v}" for k, v in existing.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    for k, v in updates.items():
        os.environ[k] = v


@app.get("/setup", response_class=HTMLResponse)
def setup_page() -> HTMLResponse:
    with storage.one_at_a_time():
        state = storage.load()
    profile = state.get("profile") or {}
    current_place = profile.get("place", "us_other")
    options = "".join(
        f"<option value='{_esc(code)}' {'selected' if code == current_place else ''}>{_esc(label)}</option>"
        for code, (label, _) in laws.PLACES.items()
    )
    env_vals = _read_env_file(_ENV_PATH)
    cur_provider = (env_vals.get("AI_PROVIDER") or os.environ.get("AI_PROVIDER") or "gemini").strip().lower()
    provider_opts = "".join(
        f"<option value='{p}' {'selected' if p == cur_provider else ''}>{lbl}</option>"
        for p, lbl in [("gemini", "Google Gemini"), ("ollama", "Ollama (Local)"), ("openai", "OpenAI / OpenRouter / Custom")]
    )
    smtp_set = bool(env_vals.get("FDB_SMTP_PASS") or os.environ.get("FDB_SMTP_PASS"))
    ai_key_set = bool(env_vals.get("GEMINI_API_KEY") or env_vals.get("AI_API_KEY") or os.environ.get("GEMINI_API_KEY") or os.environ.get("AI_API_KEY"))
    dash_pass_set = bool(env_vals.get("DASHBOARD_PASS") or os.environ.get("DASHBOARD_PASS"))

    return HTMLResponse(f"""<!doctype html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<link rel='icon' type='image/png' href='/logo.png'>
<title>Setup — optout-homelab</title>
<style>
{_THEME_CSS}
  body {{ max-width:640px; }}
  .card {{ padding:18px; margin-bottom:18px; }}
  label {{ display:block; margin:12px 0 4px; font-weight:600; font-size:0.9rem; }}
  input, select {{ width:100%; box-sizing:border-box; background:var(--code-bg); color:var(--text); border:1px solid var(--border); padding:8px 10px; border-radius:6px; }}
  button[type=submit] {{ margin-top:16px; padding:9px 16px; font-size:1rem; }}
</style>
{_THEME_JS}
</head>
<body>
  {_THEME_BTN}
  <h1>Profile &amp; Settings</h1>
  <p class='muted'><a href='/'>&larr; Overview</a> &middot; Minimal details only (never enter street address, DOB, SSN, or ID).</p>
  <form class='card' method='post' action='/setup'>
    <h2 style='margin-top:0'>1. Your Minimal Profile</h2>
    <label>Full Legal Name *</label>
    <input type='text' name='name' value='{_esc(profile.get("name", ""))}' required>
    <label>Email Address * (for sending &amp; broker replies)</label>
    <input type='email' name='email' value='{_esc(profile.get("email", ""))}' required>
    <label>Legal Jurisdiction *</label>
    <select name='place'>{options}</select>
    <label>City / Town (optional)</label>
    <input type='text' name='city' value='{_esc(profile.get("city", ""))}'>
    <label>State / Province / Region (optional)</label>
    <input type='text' name='region' value='{_esc(profile.get("region", ""))}'>
    <label>Country (optional)</label>
    <input type='text' name='country' value='{_esc(profile.get("country", ""))}'>
    <button type='submit'>Save Profile</button>
  </form>

  <form class='card' method='post' action='/setup-env'>
    <h2 style='margin-top:0'>2. Email Password, AI Model &amp; Alerts</h2>
    <p class='muted'>Existing secrets are never shown—leave a password field blank to keep its current value.</p>
    <label>Email App Password (<code>FDB_SMTP_PASS</code>) &mdash; {'Configured' if smtp_set else 'Not set'}</label>
    <input type='password' name='smtp_pass' placeholder='Leave blank to keep current'>
    <label>AI Provider</label>
    <select name='ai_provider'>{provider_opts}</select>
    <label>AI / Gemini API Key &mdash; {'Configured' if ai_key_set else 'Not set'}</label>
    <input type='password' name='ai_api_key' placeholder='Leave blank to keep current'>
    <label>AI Model (optional, e.g. <code>gemini-3.5-flash-lite</code> or <code>llama3.1</code>)</label>
    <input type='text' name='ai_model' value='{_esc(env_vals.get("AI_MODEL") or env_vals.get("GEMINI_MODEL") or "")}'>
    <label>AI Base URL (only for Ollama / OpenAI-compatible, e.g. <code>http://localhost:11434/v1</code>)</label>
    <input type='text' name='ai_base_url' value='{_esc(env_vals.get("AI_BASE_URL") or "")}'>
    <label>Alert Email To (optional)</label>
    <input type='email' name='alert_email_to' value='{_esc(env_vals.get("ALERT_EMAIL_TO") or "")}'>
    <label>Dashboard URL (used in alert emails)</label>
    <input type='text' name='dashboard_url' value='{_esc(env_vals.get("DASHBOARD_URL") or "http://localhost:8080")}'>
    <label>AdGuard / Pi-hole URL (optional quick link)</label>
    <input type='text' name='adblock_url' value='{_esc(env_vals.get("ADBLOCK_URL") or "")}'>
    <label>Dashboard Password (<code>DASHBOARD_PASS</code>, optional) &mdash; {'Configured' if dash_pass_set else 'Not set'}</label>
    <input type='password' name='dashboard_pass' placeholder='Leave blank to keep current'>
    <button type='submit'>Save Credentials &amp; Settings</button>
  </form>
</body>
</html>""")


@app.post("/setup-env")
def save_setup_env(
    smtp_pass: str = Form(default=""),
    ai_provider: str = Form(default="gemini"),
    ai_api_key: str = Form(default=""),
    ai_model: str = Form(default=""),
    ai_base_url: str = Form(default=""),
    alert_email_to: str = Form(default=""),
    dashboard_url: str = Form(default=""),
    adblock_url: str = Form(default=""),
    dashboard_pass: str = Form(default=""),
) -> RedirectResponse:
    updates = {
        "AI_PROVIDER": ai_provider.strip().lower() or "gemini",
        "ALERT_EMAIL_TO": alert_email_to.strip(),
        "DASHBOARD_URL": dashboard_url.strip(),
        "ADBLOCK_URL": adblock_url.strip(),
    }
    if smtp_pass.strip():
        updates["FDB_SMTP_PASS"] = smtp_pass.strip()
    if ai_api_key.strip():
        if updates["AI_PROVIDER"] == "gemini":
            updates["GEMINI_API_KEY"] = ai_api_key.strip()
        else:
            updates["AI_API_KEY"] = ai_api_key.strip()
    if ai_model.strip():
        if updates["AI_PROVIDER"] == "gemini":
            updates["GEMINI_MODEL"] = ai_model.strip()
        else:
            updates["AI_MODEL"] = ai_model.strip()
    if ai_base_url.strip():
        updates["AI_BASE_URL"] = ai_base_url.strip()
    if dashboard_pass.strip():
        updates["DASHBOARD_PASS"] = dashboard_pass.strip()
    _write_env_file(_ENV_PATH, updates)
    return _redirect_msg("Credentials and settings saved to .env.")


@app.post("/setup")
def save_setup(
    name: str = Form(...),
    email: str = Form(...),
    place: str = Form(...),
    city: str = Form(default=""),
    region: str = Form(default=""),
    country: str = Form(default=""),
) -> RedirectResponse:
    try:
        with storage.one_at_a_time():
            state = storage.load()
            person.set_profile(state, name, email, city, region, country, place)
            tracker.redraft(state)
            storage.save(state)
        return _redirect_msg("Profile saved.")
    except errors.Oops as exc:
        return _redirect_msg(f"Setup error: {exc}")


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


@app.post("/not-relevant")
def not_relevant(ref: str = Form(...)) -> RedirectResponse:
    try:
        with storage.one_at_a_time():
            state = storage.load()
            req = (state.get("requests") or {}).get(ref.strip())
            if req:
                req["state"] = "no_record"
                req["_not_relevant"] = True
                records.log(req, "Marked as not relevant / no record.")
                storage.save(state)
        return _redirect_msg(f"Marked {ref.strip()} as not relevant (restorable from Activity Logs).")
    except errors.Oops as exc:
        return _redirect_msg(f"Notice: {exc}")


@app.post("/restore-form")
def restore_form(ref: str = Form(...)) -> RedirectResponse:
    try:
        with storage.one_at_a_time():
            state = storage.load()
            req = (state.get("requests") or {}).get(ref.strip())
            if req:
                req["state"] = "form"
                req.pop("_not_relevant", None)
                records.log(req, "Restored to Manual Web Queue.")
                storage.save(state)
        return _redirect_msg(f"Restored {ref.strip()} back to Manual Web Queue.")
    except errors.Oops as exc:
        return _redirect_msg(f"Notice: {exc}")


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
