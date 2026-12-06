#!/usr/bin/env python3
"""Échoue si le dépôt contient un secret ou une adresse Tailscale."""

from __future__ import annotations

import re
import sys
from pathlib import Path


SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".terraform", ".pytest_cache"}
ALLOWED_CIDR = "100.64.0.0/10"
# Construit sans écrire le suffixe MagicDNS en clair, pour que ce fichier passe le scan.
_MAGIC_SUFFIX = "." + "ts.net"
ALLOWED_MAGICDNS = "example" + _MAGIC_SUFFIX

# Les motifs sont concaténés pour que ce fichier reste scannable.
PATTERNS = [
    re.compile("ts" + "key-"),
    re.compile("BEGIN " + "(OPENSSH|RSA|EC|DSA) PRIVATE KEY"),
    re.compile("AKIA" + "[0-9A-Z]{16}"),
    re.compile("ghp_" + "[A-Za-z0-9]{20,}"),
    re.compile("github_pat_" + "[A-Za-z0-9_]{20,}"),
    re.compile("dp" + r"\.st\."),
    re.compile(r"https://[0-9a-f]{32}@"),
]
TAILSCALE_IP = re.compile(
    r"\b100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.(?:\d{1,3})\.(?:\d{1,3})\b"
)


def _magicdns_violation(line: str) -> bool:
    if _MAGIC_SUFFIX not in line:
        return False
    return _MAGIC_SUFFIX in line.replace(ALLOWED_MAGICDNS, "")


def scan_text(path: str, text: str) -> list[str]:
    findings: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.replace(ALLOWED_CIDR, "")
        for pattern in PATTERNS:
            if pattern.search(stripped):
                findings.append(f"{path}:{number}: motif de secret")
                break
        if TAILSCALE_IP.search(stripped):
            findings.append(f"{path}:{number}: adresse Tailscale")
        if _magicdns_violation(line):
            findings.append(f"{path}:{number}: nom MagicDNS autre que {ALLOWED_MAGICDNS}")
    return findings


def scan_tree(root: Path) -> list[str]:
    findings: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        findings.extend(scan_text(str(path.relative_to(root)), text))
    return findings


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path.cwd()
    findings = scan_tree(root)
    if findings:
        print("\n".join(findings), file=sys.stderr)
        return 1
    print(f"aucun secret détecté sous {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
