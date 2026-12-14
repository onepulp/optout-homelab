"""Gemini API structured triage for unclear or complex data-broker replies."""

import os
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
    """Structured classification returned by Gemini for a redacted broker reply."""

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


def classify_reply(
    redacted_text: str,
    broker_name: str,
    jurisdiction: str = "",
    model: Optional[str] = None,
    client=None,
) -> ReplyClassification:
    """Classify a PII-redacted broker reply using Gemini structured JSON output."""
    if client is None:
        from google import genai

        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set.")
        client = genai.Client(api_key=api_key)

    from google.genai import types

    target_model = model or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    prompt = (
        f"Broker: {broker_name}\n"
        f"Jurisdiction: {jurisdiction or 'unspecified'}\n\n"
        f"Redacted Reply:\n{redacted_text}"
    )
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
