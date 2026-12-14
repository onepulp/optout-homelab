"""Scheduled runner: executes upstream routine + Gemini unclear-reply triage."""

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
UPSTREAM_SRC = ROOT_DIR / "upstream" / "src"
if str(UPSTREAM_SRC) not in sys.path:
    sys.path.insert(0, str(UPSTREAM_SRC))

from . import gemini_triage, notify, pii  # noqa: E402


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def triage_unclear_replies(
    state: Dict[str, Any],
    ai_cache: Dict[str, Any],
    client=None,
) -> List[Dict[str, Any]]:
    """Find requests with 'unclear' replies not yet triaged by Gemini and classify them."""
    profile = state.get("profile") or {}
    jurisdiction = str(profile.get("place") or "")
    results: List[Dict[str, Any]] = []

    for ref, req in (state.get("requests") or {}).items():
        if req.get("state") != "unclear":
            continue
        reply_text = str(req.get("last_reply") or "").strip()
        if not reply_text:
            continue
        cache_key = f"{ref}:{hash(reply_text)}"
        if cache_key in ai_cache:
            continue

        broker = (state.get("brokers") or {}).get(req.get("broker", ""), {})
        broker_name = str(broker.get("name") or req.get("broker") or "Unknown Broker")

        redacted_text, token_map = pii.redact_profile_pii(reply_text, profile)
        classification = gemini_triage.classify_reply(
            redacted_text=redacted_text,
            broker_name=broker_name,
            jurisdiction=jurisdiction,
            client=client,
        )
        entry = {
            "ref": ref,
            "broker": broker_name,
            "meaning": classification.meaning,
            "confidence": classification.confidence,
            "summary": classification.summary,
            "needs_human_action": classification.needs_human_action,
            "verification_url": classification.verification_url,
            "suggested_teach_phrase": classification.suggested_teach_phrase,
            "draft_escalation": pii.rehydrate(
                classification.draft_escalation or "", token_map
            ),
        }
        ai_cache[cache_key] = {
            "ref": ref,
            "broker": broker_name,
            "meaning": entry["meaning"],
            "confidence": entry["confidence"],
            "summary": entry["summary"],
            "needs_human_action": entry["needs_human_action"],
            "verification_url": entry["verification_url"],
            "suggested_teach_phrase": entry["suggested_teach_phrase"],
            "draft_escalation": entry["draft_escalation"],
            "dismissed": False,
        }
        results.append(entry)

    return results


def format_digest(done: Dict[str, Any], triaged: List[Dict[str, Any]]) -> str:
    """Build a concise human-readable digest without leaking raw PII."""
    lines = [
        f"New brokers: {done.get('new_brokers', 0)}",
        f"Letters written: {done.get('letters_written', 0)}",
        f"Sent: {len(done.get('sent', []))}",
        f"Reminders written: {done.get('reminders_written', 0)}",
        f"Forms waiting (Manual Web Queue): {done.get('forms_waiting', 0)}",
    ]
    if triaged:
        lines.append(f"\nGemini AI Triaged ({len(triaged)} unclear replies):")
        for item in triaged:
            action = " [ACTION NEEDED]" if item["needs_human_action"] else ""
            lines.append(
                f"- {item['broker']} ({item['ref']}): {item['meaning']} "
                f"({item['confidence']:.0%}){action} — {item['summary']}"
            )
            if item.get("verification_url"):
                lines.append(f"  Link: {item['verification_url']}")
    if done.get("notes"):
        lines.append("\nNotes:\n" + "\n".join(f"- {n}" for n in done["notes"]))
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run f-ck_data_brokers + Gemini triage.")
    parser.add_argument("--limit", type=int, default=int(os.environ.get("FDB_AUTO_LIMIT", "20")))
    parser.add_argument("--dry-run", action="store_true", help="Do not send mail or save state.")
    args = parser.parse_args(argv)

    from fuck_data_brokers import outbound, storage, tracker  # noqa: E402

    send_mail = False if args.dry_run else _env_bool("FDB_AUTO_SEND", True)
    read_inbox = _env_bool("FDB_AUTO_INBOX", True)

    email_cfg = None
    with storage.one_at_a_time():
        state = storage.load()
        done = tracker.routine(state, limit=args.limit, send=send_mail, read=read_inbox)
        ai_cache = state.setdefault("_gemini_triage_cache", {})
        triaged = []
        if os.environ.get("GEMINI_API_KEY") or os.environ.get("AI_API_KEY") or os.environ.get("AI_PROVIDER", "").strip().lower() in ("ollama", "openai", "openai_compatible"):
            triaged = triage_unclear_replies(state, ai_cache)
        profile = state.get("profile") or {}
        if profile.get("email") and os.environ.get("FDB_SMTP_PASS"):
            email_cfg = {
                "sender_email": os.environ.get("FDB_SMTP_USER") or profile["email"],
                "smtp_host": outbound.smtp_host(profile),
                "smtp_port": os.environ.get("FDB_SMTP_PORT") or "587",
                "smtp_pass": os.environ.get("FDB_SMTP_PASS"),
            }
        if not args.dry_run:
            now_ts = time.time()
            state["_last_run_at"] = now_ts
            history = state.setdefault("_run_history", [])
            history.append({
                "ts": now_ts,
                "new_brokers": done.get("new_brokers", 0),
                "letters_written": done.get("letters_written", 0),
                "sent": len(done.get("sent", [])),
                "reminders_written": done.get("reminders_written", 0),
                "forms_waiting": done.get("forms_waiting", 0),
                "triaged": len(triaged),
                "notes": done.get("notes", []),
            })
            if len(history) > 100:
                del history[:-100]
            storage.save(state)

    digest = format_digest(done, triaged)
    print(digest)
    needs_action = bool(done.get("forms_waiting") or triaged or done.get("complaints_ready"))
    if not args.dry_run and needs_action:
        notify.send_notification(
            "f-ck_data_brokers: Action Needed",
            digest,
            email_cfg=email_cfg,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
