"""Notifications via Email (SMTP), ntfy, and Discord using stdlib only."""

import json
import os
import smtplib
import urllib.request
from email.message import EmailMessage
from typing import Optional


def send_email_alert(
    subject: str,
    body: str,
    sender_email: str,
    smtp_host: str,
    smtp_port: int,
    smtp_pass: str,
    recipient_email: str,
) -> None:
    """Send a plain-text action-needed alert email using SMTP."""
    if not (sender_email and smtp_host and smtp_pass and recipient_email):
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender_email
    msg["To"] = recipient_email
    msg.set_content(body)

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
            server.login(sender_email, smtp_pass)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.starttls()
            server.login(sender_email, smtp_pass)
            server.send_message(msg)


def send_notification(
    title: str,
    body: str,
    ntfy_url: Optional[str] = None,
    discord_url: Optional[str] = None,
    email_cfg: Optional[dict] = None,
) -> None:
    """Send a summary alert to configured Email, ntfy, and/or Discord."""
    dashboard_url = os.environ.get("DASHBOARD_URL", "").strip()
    full_body = f"{body}\n\nDashboard: {dashboard_url}" if dashboard_url else body

    recipient = os.environ.get("ALERT_EMAIL_TO", "").strip()
    if recipient and email_cfg:
        send_email_alert(
            subject=title,
            body=full_body,
            sender_email=email_cfg.get("sender_email", ""),
            smtp_host=email_cfg.get("smtp_host", ""),
            smtp_port=int(email_cfg.get("smtp_port", 587)),
            smtp_pass=email_cfg.get("smtp_pass", ""),
            recipient_email=recipient,
        )

    target_ntfy = ntfy_url if ntfy_url is not None else os.environ.get("NTFY_URL", "").strip()
    target_discord = (
        discord_url
        if discord_url is not None
        else os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    )
    target_ha = os.environ.get("HA_WEBHOOK_URL", "").strip()

    if target_ha:
        ha_payload = json.dumps({"title": title, "message": full_body}).encode("utf-8")
        req = urllib.request.Request(
            target_ha,
            data=ha_payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15):
            pass

    if target_ntfy:
        req = urllib.request.Request(
            target_ntfy,
            data=full_body.encode("utf-8"),
            headers={"Title": title, "Priority": "default"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15):
            pass

    if target_discord:
        payload = json.dumps({"content": f"**{title}**\n{full_body}"[:1950]}).encode("utf-8")
        req = urllib.request.Request(
            target_discord,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15):
            pass
