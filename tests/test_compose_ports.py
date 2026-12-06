#!/usr/bin/env python3
"""Contrôles locaux du détecteur de ports Docker publiés."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_compose_ports  # noqa: E402


def check(text: str) -> list[str]:
    return check_compose_ports.check_text("compose.yaml", text)


class ComposePortsTests(unittest.TestCase):
    def test_repo_has_no_exposed_ports(self):
        self.assertEqual(check_compose_ports.scan_tree(ROOT), [])

    def test_accepts_loopback_and_no_ports(self):
        text = """
services:
  kuma:
    ports:
      - "127.0.0.1:3001:3001"
      - '[::1]:3002:3002'
      - "${KUMA_BIND:-127.0.0.1}:3003:3003"
  gitea:
    image: example
    expose:
      - "3000"
"""
        self.assertEqual(check(text), [])

    def test_rejects_published_on_all_interfaces(self):
        for item in ('"8080:80"', "8080:80", '"0.0.0.0:8080:80"', '"80"', '"${BIND}:8080:80"'):
            with self.subTest(item=item):
                text = f"services:\n  web:\n    ports:\n      - {item}\n"
                self.assertEqual(len(check(text)), 1)

    def test_long_syntax_requires_loopback_host_ip(self):
        bad = """
services:
  web:
    ports:
      - target: 80
        published: "8080"
"""
        good = bad + '        host_ip: "127.0.0.1"\n'
        self.assertEqual(len(check(bad)), 1)
        self.assertEqual(check(good), [])

    def test_host_network_and_pragma(self):
        self.assertEqual(len(check("services:\n  a:\n    network_mode: host\n")), 1)
        text = 'services:\n  a:\n    ports:\n      - "53:53/udp" # publie-ok: résolveur LAN relu\n'
        self.assertEqual(check(text), [])

    def test_comments_and_other_keys_are_ignored(self):
        text = """
services:
  a:
    # ports:
    #   - "8080:80"
    ports: []
    environment:
      PORTS: "8080:80"
"""
        self.assertEqual(check(text), [])

    def test_scan_tree_only_reads_compose_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "compose.yaml").write_text('services:\n  a:\n    ports:\n      - "1:1"\n', encoding="utf-8")
            (root / "notes.yaml").write_text('ports:\n  - "1:1"\n', encoding="utf-8")
            findings = check_compose_ports.scan_tree(root)
        self.assertEqual(len(findings), 1)
        self.assertIn("compose.yaml", findings[0])


if __name__ == "__main__":
    unittest.main()
