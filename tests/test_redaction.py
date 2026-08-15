import json
import unittest
from pathlib import Path

from ladderctl.evidence import build_manifest
from ladderctl.redaction import REDACTED, REDACTED_URL, redact_data, redact_json, redact_text


class RedactionTests(unittest.TestCase):
    def test_redacts_proxy_urls_bearer_tokens_and_assignments(self):
        proxy_url = "vless" + "://user:password@example.invalid:443/path"
        bearer = "Bearer" + " abc.def.ghi"
        password_assignment = "password" + "=topsecret"
        raw = f"{proxy_url} {bearer} {password_assignment} error=connect_timeout"
        result = redact_text(raw)

        self.assertNotIn("vless" + "://", result)
        self.assertNotIn("topsecret", result)
        self.assertNotIn("abc.def.ghi", result)
        self.assertIn(REDACTED_URL, result)
        self.assertIn(REDACTED, result)
        self.assertIn("connect_timeout", result)

    def test_redacts_sensitive_mapping_keys_recursively(self):
        raw = {
            "target": "public-egress",
            "credentials": {"token": "abc", "user": "maintenance"},
            "details": ["authorization: Bearer xyz", "tcp_timeout"],
        }
        result = redact_data(raw)

        self.assertEqual(result["credentials"], REDACTED)
        self.assertIn(REDACTED, result["details"][0])
        self.assertEqual(result["details"][1], "tcp_timeout")

    def test_redact_json_is_deterministic_and_json_compatible(self):
        result = redact_json({"b": "safe", "secret": "hidden", "a": 1})

        self.assertEqual(result, '{"a":1,"b":"safe","secret":"[REDACTED]"}')
        self.assertEqual(json.loads(result)["secret"], REDACTED)

    def test_manifest_is_relative_sorted_and_does_not_embed_content(self):
        root = Path(__file__).resolve().parent
        manifest = build_manifest(
            root,
            [root / "test_state_machine.py", Path("__init__.py")],
            "2026-08-15T00:00:00+00:00",
        )

        self.assertEqual(
            [item["path"] for item in manifest["files"]],
            ["__init__.py", "test_state_machine.py"],
        )
        self.assertNotIn("class StateMachineTests", str(manifest))
        self.assertEqual(manifest["schema_version"], 1)

    def test_manifest_rejects_paths_outside_root(self):
        root = Path(__file__).resolve().parent
        outside = root.parent / "README.md"
        with self.assertRaises(ValueError):
            build_manifest(root, [outside], "2026-08-15T00:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
