"""Lightweight webhook notifications (ntfy and Discord) using stdlib only."""

import json
import os
import urllib.request
from typing import Optional


def send_notification(
    title: str,
    body: str,
    ntfy_url: Optional[str] = None,
    discord_url: Optional[str] = None,
) -> None:
    """Send a summary alert to configured ntfy and/or Discord webhooks."""
    target_ntfy = ntfy_url if ntfy_url is not None else os.environ.get("NTFY_URL", "").strip()
    target_discord = (
        discord_url
        if discord_url is not None
        else os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    )

    if target_ntfy:
        req = urllib.request.Request(
            target_ntfy,
            data=body.encode("utf-8"),
            headers={"Title": title, "Priority": "default"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15):
            pass

    if target_discord:
        payload = json.dumps({"content": f"**{title}**\n{body}"[:1950]}).encode("utf-8")
        req = urllib.request.Request(
            target_discord,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15):
            pass
