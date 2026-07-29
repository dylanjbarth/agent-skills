"""Tests for load-balance usage probe."""

import json
import unittest
from pathlib import Path
from unittest import mock

import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import usage  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


class UsageProbeTests(unittest.TestCase):
    def test_claude_parse_from_fixture(self):
        payload = json.loads((FIXTURES / "claude_usage.json").read_text())
        with mock.patch.object(usage, "_read_claude_credential", return_value=("token", None)):
            with mock.patch.object(usage, "_http_json", return_value=(payload, None)):
                agent = usage._probe_claude()
        self.assertEqual(agent["status"], "ok")
        self.assertEqual(agent["used_percent"], 18.0)
        keys = [item["key"] for item in agent["limits"]]
        self.assertIn("seven_day_fable", keys)
        fable = next(item for item in agent["limits"] if item["key"] == "seven_day_fable")
        self.assertEqual(fable["used_percent"], 81.0)
        self.assertEqual(fable["model"], "Fable")
        self.assertTrue(fable["active"])

    def test_codex_parse_from_fixture(self):
        payload = json.loads((FIXTURES / "codex_usage.json").read_text())
        with mock.patch.object(usage, "_read_codex_token", return_value=("token", None)):
            with mock.patch.object(usage, "_http_json", return_value=(payload, None)):
                agent = usage._probe_codex()
        self.assertEqual(agent["status"], "ok")
        keys = [item["key"] for item in agent["limits"]]
        self.assertIn("five_hour", keys)
        self.assertIn("seven_day", keys)
        self.assertIn("code_review_seven_day", keys)

    def test_cursor_parse_from_fixture(self):
        payload = json.loads((FIXTURES / "cursor_limits.json").read_text())
        with mock.patch.object(usage, "_resolve_cursor_cookie", return_value=("user::jwt", None)):
            with mock.patch.object(usage, "_http_json", return_value=(payload, None)):
                agent = usage._probe_cursor()
        self.assertEqual(agent["status"], "ok")
        self.assertEqual(agent["primary_window"], "composer_auto")
        self.assertEqual(len(agent["limits"]), 2)

    def test_recommendation_uses_min_window(self):
        agents = [
            {
                "name": "cursor",
                "status": "ok",
                "limits": [
                    {"used_percent": 58.0},
                    {"used_percent": 100.0},
                ],
            },
            {
                "name": "claude",
                "status": "ok",
                "limits": [
                    {"used_percent": 18.0},
                    {"used_percent": 42.0},
                    {"used_percent": 81.0},
                ],
            },
        ]
        self.assertEqual(usage._pick_recommended(agents), "claude")

    def test_recommendation_null_when_all_unknown(self):
        agents = [
            {"name": "cursor", "status": "unknown", "limits": []},
            {"name": "codex", "status": "unknown", "limits": []},
        ]
        self.assertIsNone(usage._pick_recommended(agents))


if __name__ == "__main__":
    unittest.main()
