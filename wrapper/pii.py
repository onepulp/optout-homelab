"""Deterministic local PII redaction before sending text to external LLMs."""

import re
from typing import Dict, List, Tuple


def _build_replacements(profile: Dict[str, str]) -> List[Tuple[str, str]]:
    """Build ordered (value, placeholder) pairs from an upstream profile dict."""
    pairs: List[Tuple[str, str]] = []
    if not profile:
        return pairs

    field_map = [
        ("name", "[USER_NAME]"),
        ("email", "[USER_EMAIL]"),
        ("city", "[USER_CITY]"),
        ("region", "[USER_REGION]"),
        ("country", "[USER_COUNTRY]"),
    ]
    for key, token in field_map:
        val = str(profile.get(key) or "").strip()
        if val:
            pairs.append((val, token))

    email2_raw = str(profile.get("email2") or "").strip()
    if email2_raw:
        for idx, addr in enumerate(
            [a.strip() for a in email2_raw.split(",") if a.strip()], start=2
        ):
            pairs.append((addr, f"[USER_EMAIL_{idx}]"))

    # Replace longest strings first so full name/email matches before substrings.
    pairs.sort(key=lambda item: len(item[0]), reverse=True)
    return pairs


def redact_profile_pii(text: str, profile: Dict[str, str]) -> Tuple[str, Dict[str, str]]:
    """Replace profile PII in text with placeholders; return (redacted_text, token_map)."""
    if not text:
        return "", {}

    redacted = text
    token_map: Dict[str, str] = {}
    for value, token in _build_replacements(profile):
        pattern = re.compile(re.escape(value), re.IGNORECASE)
        if pattern.search(redacted):
            redacted = pattern.sub(token, redacted)
            token_map[token] = value

    return redacted, token_map


def rehydrate(text: str, token_map: Dict[str, str]) -> str:
    """Restore placeholders in locally generated drafts using token_map."""
    if not text or not token_map:
        return text
    restored = text
    for token, value in token_map.items():
        restored = restored.replace(token, value)
    return restored
