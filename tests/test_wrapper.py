"""Unit tests for the PII redactor, Gemini triage integration, and runner."""

import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from wrapper import pii


class PiiRedactionTests(unittest.TestCase):
    def test_redacts_and_rehydrates_profile_fields(self):
        profile = {
            "name": "Jane Doe",
            "email": "jane.privacy@example.com",
            "email2": "old.jane@example.org, work.jane@corp.test",
            "city": "Portland",
            "region": "Oregon",
            "country": "United States",
        }
        raw = (
            "Hello JANE DOE, we received your request from jane.privacy@example.com "
            "and checked old.jane@example.org in Portland, Oregon, United States."
        )
        redacted, token_map = pii.redact_profile_pii(raw, profile)

        self.assertNotIn("Jane Doe", redacted)
        self.assertNotIn("JANE DOE", redacted)
        self.assertNotIn("jane.privacy@example.com", redacted)
        self.assertNotIn("old.jane@example.org", redacted)
        self.assertNotIn("Portland", redacted)
        self.assertIn("[USER_NAME]", redacted)
        self.assertIn("[USER_EMAIL]", redacted)
        self.assertIn("[USER_EMAIL_2]", redacted)
        self.assertIn("[USER_CITY]", redacted)

        draft = "Dear Broker, please delete records for [USER_NAME] ([USER_EMAIL])."
        restored = pii.rehydrate(draft, token_map)
        self.assertIn("JANE DOE", restored.upper())
        self.assertIn("jane.privacy@example.com", restored)


class RunnerTriageTests(unittest.TestCase):
    def test_triage_unclear_replies_redacts_caches_and_formats(self):
        # Provide a lightweight stub if google-genai/pydantic are not installed locally.
        if "pydantic" not in sys.modules:
            fake_pydantic = types.ModuleType("pydantic")
            fake_pydantic.BaseModel = object
            fake_pydantic.Field = lambda **kwargs: None
            sys.modules["pydantic"] = fake_pydantic

        from wrapper import runner

        state = {
            "profile": {
                "name": "Alex Smith",
                "email": "alex@example.com",
                "city": "Austin",
                "place": "texas",
            },
            "brokers": {
                "b1": {"name": "PeopleFindersCo"},
                "b2": {"name": "AlreadyDoneCo"},
            },
            "requests": {
                "req-111": {
                    "broker": "b1",
                    "state": "unclear",
                    "last_reply": "Hi Alex Smith, we need your photo ID before deleting Austin records.",
                },
                "req-222": {
                    "broker": "b2",
                    "state": "done",
                    "last_reply": "Deleted.",
                },
            },
        }
        cache = {}
        seen_prompts = []

        def fake_classify(redacted_text, broker_name, jurisdiction="", model=None, client=None):
            seen_prompts.append(redacted_text)
            return SimpleNamespace(
                meaning="wants_id",
                confidence=0.95,
                summary="Broker demanded photo ID.",
                needs_human_action=True,
                verification_url=None,
                suggested_teach_phrase="need your photo id",
                draft_escalation="I, [USER_NAME], decline to provide photo ID under Texas law.",
            )

        with patch.object(runner.gemini_triage, "classify_reply", side_effect=fake_classify):
            triaged = runner.triage_unclear_replies(state, cache)

        self.assertEqual(len(triaged), 1)
        self.assertEqual(triaged[0]["meaning"], "wants_id")
        self.assertNotIn("Alex Smith", seen_prompts[0])
        self.assertNotIn("Austin", seen_prompts[0])
        self.assertIn("Alex Smith", triaged[0]["draft_escalation"])

        # Second run should hit cache and not call Gemini again.
        with patch.object(runner.gemini_triage, "classify_reply", side_effect=fake_classify):
            triaged_again = runner.triage_unclear_replies(state, cache)
        self.assertEqual(triaged_again, [])

        digest = runner.format_digest({"sent": ["b1"], "forms_waiting": 2}, triaged)
        self.assertIn("PeopleFindersCo (req-111): wants_id (95%) [ACTION NEEDED]", digest)


if __name__ == "__main__":
    unittest.main()
