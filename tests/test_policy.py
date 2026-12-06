#!/usr/bin/env python3
"""Contrôles locaux de la politique Tailscale et du scan de secrets."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import scan_secrets  # noqa: E402
import validate_policy  # noqa: E402

POLICY = ROOT / "policy" / "tailscale" / "policy.hujson"


class PolicyTests(unittest.TestCase):
    def test_real_policy_is_hujson_and_valid(self):
        text = POLICY.read_text(encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            json.loads(text)
        self.assertEqual(validate_policy.validate_text(text), [])

    def test_comments_strings_and_trailing_commas(self):
        text = """
        {
          // commentaire
          "groups": {"group:admin": ["voidlark@example.com"]},
          "note": "http://example.com/a",
          "values": ["a", "b",],
        }
        """
        loaded = validate_policy.hujson_loads(text)
        self.assertEqual(loaded["note"], "http://example.com/a")
        self.assertEqual(loaded["values"], ["a", "b"])

    def test_rejects_open_policy_and_root(self):
        policy = {
            "groups": {"group:admin": ["voidlark@example.com"]},
            "tagOwners": {"tag:admin": [], "tag:server": [], "tag:linux": []},
            "grants": [{"src": ["*"], "dst": ["tag:linux"], "ip": ["*"]}],
            "ssh": [
                {
                    "action": "accept",
                    "src": ["group:admin"],
                    "dst": ["tag:linux"],
                    "users": ["root"],
                }
            ],
            "tests": [{"src": "group:admin"}],
            "sshTests": [{"src": "group:admin"}],
        }
        errors = validate_policy.validate_policy(policy)
        self.assertTrue(any("src *" in item for item in errors))
        self.assertTrue(any("root" in item for item in errors))
        self.assertTrue(any("check" in item for item in errors))

    def test_tag_admin_is_owned_by_the_tailnet_owner_only(self):
        loaded = validate_policy.hujson_loads(POLICY.read_text(encoding="utf-8"))
        self.assertEqual(loaded["tagOwners"]["tag:admin"], ["autogroup:owner"])
        loaded["tagOwners"]["tag:admin"] = ["group:admin", "autogroup:admin"]
        errors = validate_policy.validate_policy(loaded)
        self.assertTrue(any("tag:admin" in item and "autogroup:owner" in item for item in errors))

    def test_repo_has_no_secrets(self):
        self.assertEqual(scan_secrets.scan_tree(ROOT), [])

    def test_scanner_flags_token_and_allows_cgnat_prefix(self):
        token = "ts" + "key-api-" + "0123456789abcdef"
        address = "100." + "64.1.2"
        magic = "station." + "ts.net"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bad.txt").write_text(token + "\n" + address + "\n" + magic + "\n", encoding="utf-8")
            (root / "ok.txt").write_text("ignoreip = 100.64.0.0/10\n", encoding="utf-8")
            findings = scan_secrets.scan_tree(root)
        self.assertTrue(any("bad.txt" in item and "secret" in item for item in findings))
        self.assertTrue(any("adresse Tailscale" in item for item in findings))
        self.assertTrue(any("MagicDNS" in item for item in findings))
        self.assertFalse(any("ok.txt" in item for item in findings))


if __name__ == "__main__":
    unittest.main()
