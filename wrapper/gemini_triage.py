"""AI structured triage for unclear or complex data-broker replies (Gemini or OpenAI-compatible/Ollama)."""

import json
import os
import urllib.request
from typing import Literal, Optional

from pydantic import BaseModel, Field

MeaningKind = Literal[
    "done",
    "no_record",
    "click_link",
    "wants_id",
    "use_form",
    "wants_details",
    "refused",
    "received",
    "bounced",
    "moved",
    "unclear",
]


class ReplyClassification(BaseModel):
    """Structured classification returned by the AI model for a redacted broker reply."""

    meaning: MeaningKind
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str
    needs_human_action: bool
    verification_url: Optional[str] = None
    suggested_teach_phrase: Optional[str] = None
    draft_escalation: Optional[str] = None


SYSTEM_PROMPT = """You are a privacy-rights assistant triaging data-broker email replies.
The reply text has user PII redacted into placeholders like [USER_NAME], [USER_EMAIL], [USER_CITY].
Classify the reply into one of the exact upstream meanings:
- done: Broker confirms deletion/removal/opt-out is complete.
- no_record: Broker says they hold no records/data on the user.
- click_link: Broker requires clicking a verification link (set needs_human_action=true and extract verification_url if present).
- wants_id: Broker demands government ID, photo ID, or notarized proof (set needs_human_action=true and draft a polite data-minimization refusal).
- use_form: Broker refuses email and demands using a web form (set needs_human_action=true and draft a brief pushback or note the form).
- wants_details: Broker asks for more personal details like DOB or street address (draft a data-minimization refusal).
- refused: Broker explicitly denies/refuses the request (draft a firm statutory escalation).
- received: Automated acknowledgement/ticket receipt only.
- bounced: Delivery failure / dead address.
- moved: Redirects to a different privacy email address.
- unclear: Cannot determine safely (set needs_human_action=true).

For suggested_teach_phrase: if meaning is clear and not 'unclear', optionally provide 2 to 12 plain words copied verbatim from the reply that carry the meaning, with NO placeholders, names, numbers, or URLs.
For draft_escalation: keep placeholders like [USER_NAME] intact; never invent personal details."""


def _classify_openai_compatible(
    prompt: str,
    model: str,
    base_url: str,
    api_key: str,
) -> ReplyClassification:
    """Call an OpenAI-compatible /chat/completions endpoint (Ollama, OpenAI, OpenRouter, etc.)."""
    url = base_url.rstrip("/") + "/chat/completions"
    schema_hint = (
        "\n\nRespond ONLY with valid JSON matching keys: "
        "meaning, confidence (0-1), summary, needs_human_action (bool), "
        "verification_url (str|null), suggested_teach_phrase (str|null), draft_escalation (str|null)."
    )
    payload = json.dumps(
        {
            "model": model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT + schema_hint},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    return ReplyClassification.model_validate_json(content)


def classify_reply(
    redacted_text: str,
    broker_name: str,
    jurisdiction: str = "",
    model: Optional[str] = None,
    client=None,
) -> ReplyClassification:
    """Classify a PII-redacted broker reply using Gemini or an OpenAI-compatible model."""
    provider = os.environ.get("AI_PROVIDER", "gemini").strip().lower()
    prompt = (
        f"Broker: {broker_name}\n"
        f"Jurisdiction: {jurisdiction or 'unspecified'}\n\n"
        f"Redacted Reply:\n{redacted_text}"
    )

    if provider in ("openai", "ollama", "openai_compatible") and client is None:
        target_model = model or os.environ.get("AI_MODEL", "llama3.1")
        base_url = os.environ.get("AI_BASE_URL", "http://localhost:11434/v1")
        api_key = os.environ.get("AI_API_KEY", "")
        return _classify_openai_compatible(prompt, target_model, base_url, api_key)

    if client is None:
        from google import genai

        api_key = os.environ.get("AI_API_KEY") or os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("AI_API_KEY / GEMINI_API_KEY is not set.")
        client = genai.Client(api_key=api_key)

    from google.genai import types

    target_model = model or os.environ.get("AI_MODEL") or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    response = client.models.generate_content(
        model=target_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=ReplyClassification,
            temperature=0.1,
        ),
    )
    if getattr(response, "parsed", None) is not None:
        return response.parsed
    return ReplyClassification.model_validate_json(response.text)
