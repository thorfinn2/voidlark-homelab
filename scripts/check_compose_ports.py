#!/usr/bin/env python3
"""Échoue si un fichier compose publie un port ailleurs que sur la boucle locale.

Docker écrit ses propres règles iptables : un `ports: "3000:3000"` reste joignable
depuis le réseau même quand ufw refuse tout. Les services du homelab doivent donc
rester sur 127.0.0.1 et passer par `tailscale serve`. Voir docs/services-tailnet.md.

Une exception relue se déclare par un commentaire `# publie-ok: raison` sur la ligne.
Lecture sans dépendance : analyse par indentation, suffisante pour les fichiers du dépôt.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".terraform", ".pytest_cache", "node_modules"}
NAME = re.compile(r"^(docker-)?compose([.-].+)?\.ya?ml$")
LOOPBACK_SHORT = re.compile(
    r"^(127\.0\.0\.1|\[::1\]|\$\{[A-Za-z_][A-Za-z0-9_]*:-(127\.0\.0\.1|\[::1\])\}):"
)
PRAGMA = "publie-ok:"


def _strip(line: str) -> tuple[str, bool]:
    """Retire le commentaire de fin de ligne. Indique si le pragma est présent."""
    allowed = PRAGMA in line
    in_single = in_double = False
    for index, char in enumerate(line):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif char == "#" and not in_single and not in_double:
            if index == 0 or line[index - 1] in " \t":
                return line[:index].rstrip(), allowed
    return line.rstrip(), allowed


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _is_loopback_host_ip(value: str) -> bool:
    value = _unquote(value)
    return value in {"127.0.0.1", "::1"} or bool(
        re.fullmatch(r"\$\{[A-Za-z_][A-Za-z0-9_]*:-(127\.0\.0\.1|::1)\}", value)
    )


def check_text(path: str, text: str) -> list[str]:
    findings: list[str] = []
    raw = text.splitlines()
    lines = [(number, *_strip(line)) for number, line in enumerate(raw, start=1)]
    index = 0
    while index < len(lines):
        number, line, allowed = lines[index]
        stripped = line.strip()
        if stripped.startswith("network_mode:") and _unquote(stripped.split(":", 1)[1]) == "host":
            if not allowed:
                findings.append(f"{path}:{number}: network_mode host contourne le pare-feu")
        if stripped == "ports:":
            base = _indent(line)
            index += 1
            item_start = None
            item_lines: list[tuple[int, str, bool]] = []

            def flush() -> None:
                if not item_lines:
                    return
                first_number, first, first_allowed = item_lines[0]
                body = first.strip()[1:].strip()
                if re.match(r"^[A-Za-z_]+:(\s|$)", body):
                    keys = {}
                    for _, text_line, _ in item_lines:
                        content = text_line.strip().lstrip("-").strip()
                        if ":" in content:
                            key, value = content.split(":", 1)
                            keys[key.strip()] = value.strip()
                    if any(allowed_flag for _, _, allowed_flag in item_lines):
                        return
                    if "published" in keys or "target" in keys:
                        if not _is_loopback_host_ip(keys.get("host_ip", "")):
                            findings.append(
                                f"{path}:{first_number}: port publié sans host_ip loopback"
                            )
                else:
                    value = _unquote(body)
                    if not first_allowed and not LOOPBACK_SHORT.match(value):
                        findings.append(
                            f"{path}:{first_number}: port publié hors boucle locale ({value})"
                        )

            while index < len(lines):
                number, line, allowed = lines[index]
                stripped = line.strip()
                if not stripped:
                    index += 1
                    continue
                if _indent(line) < base or (_indent(line) == base and not stripped.startswith("- ")):
                    break
                if stripped.startswith("- ") and (item_start is None or _indent(line) <= item_start):
                    flush()
                    item_lines = []
                    item_start = _indent(line)
                item_lines.append((number, line, allowed))
                index += 1
            flush()
            continue
        index += 1
    return findings


def scan_tree(root: Path) -> list[str]:
    findings: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or not NAME.match(path.name):
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        findings.extend(check_text(str(path.relative_to(root)), text))
    return findings


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path.cwd()
    findings = scan_tree(root)
    if findings:
        print("\n".join(findings), file=sys.stderr)
        print("Publier sur 127.0.0.1 puis `tailscale serve` : docs/services-tailnet.md", file=sys.stderr)
        return 1
    print(f"aucun port publié hors boucle locale sous {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
