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


class NotifyEmailTests(unittest.TestCase):
    def test_send_notification_sends_email_with_dashboard_url(self):
        from wrapper import notify

        sent_messages = []

        class FakeSMTP:
            def __init__(self, host, port, timeout=20):
                self.host = host
                self.port = port

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def starttls(self):
                pass

            def login(self, user, pwd):
                pass

            def send_message(self, msg):
                sent_messages.append(msg)

        with patch.dict(
            "os.environ",
            {"ALERT_EMAIL_TO": "owner@example.com", "DASHBOARD_URL": "https://fdb.onepulp.org"},
            clear=False,
        ), patch("smtplib.SMTP", FakeSMTP):
            notify.send_notification(
                "Action Needed",
                "2 forms waiting",
                ntfy_url="",
                discord_url="",
                email_cfg={
                    "sender_email": "burner@example.com",
                    "smtp_host": "smtp.example.com",
                    "smtp_port": 587,
                    "smtp_pass": "secret",
                },
            )

        self.assertEqual(len(sent_messages), 1)
        self.assertEqual(sent_messages[0]["To"], "owner@example.com")
        self.assertIn("https://fdb.onepulp.org", sent_messages[0].get_content())


class EnvWriterTests(unittest.TestCase):
    def test_write_env_file_preserves_existing_and_updates_keys(self):
        import tempfile
        from pathlib import Path
        from wrapper import dashboard

        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("FDB_SMTP_PASS=oldpass\nGEMINI_API_KEY=oldkey\n", encoding="utf-8")
            dashboard._write_env_file(env_path, {"GEMINI_API_KEY": "newkey", "AI_PROVIDER": "gemini"})
            saved = dashboard._read_env_file(env_path)
            self.assertEqual(saved["FDB_SMTP_PASS"], "oldpass")
            self.assertEqual(saved["GEMINI_API_KEY"], "newkey")
            self.assertEqual(saved["AI_PROVIDER"], "gemini")


if __name__ == "__main__":
    unittest.main()
