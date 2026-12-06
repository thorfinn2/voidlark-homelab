#!/usr/bin/env python3
"""Valide la politique Tailscale HuJSON sans contacter l'API."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


REQUIRED_TAGS = ("tag:admin", "tag:server", "tag:linux")
SELF_DST = ["autogroup:self"]


def hujson_to_json(text: str) -> str:
    """Retire commentaires et virgules finales hors des chaînes."""
    if text.startswith("\ufeff"):
        text = text[1:]
    out: list[str] = []
    i = 0
    length = len(text)
    in_string = False
    escape = False
    while i < length:
        char = text[i]
        if in_string:
            out.append(char)
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            i += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            i += 1
            continue
        if char == "/" and i + 1 < length and text[i + 1] == "/":
            i += 2
            while i < length and text[i] != "\n":
                i += 1
            continue
        if char == "/" and i + 1 < length and text[i + 1] == "*":
            i += 2
            while i + 1 < length and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            if i + 1 >= length:
                raise ValueError("commentaire bloc non terminé")
            i += 2
            continue
        out.append(char)
        i += 1
    if in_string:
        raise ValueError("chaîne non terminée")
    raw = "".join(out)
    return _strip_trailing_commas(raw)


def _strip_trailing_commas(text: str) -> str:
    out: list[str] = []
    i = 0
    length = len(text)
    in_string = False
    escape = False
    while i < length:
        char = text[i]
        if in_string:
            out.append(char)
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            i += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            i += 1
            continue
        if char == ",":
            j = i + 1
            while j < length and text[j] in " \t\r\n":
                j += 1
            if j < length and text[j] in "}]":
                i += 1
                continue
        out.append(char)
        i += 1
    return "".join(out)


def hujson_loads(text: str) -> Any:
    return json.loads(hujson_to_json(text))


def validate_policy(policy: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(policy, dict):
        return ["la politique doit être un objet"]

    if "acls" in policy:
        errors.append("utiliser grants, pas la section acls")

    groups = policy.get("groups")
    if not isinstance(groups, dict) or not groups.get("group:admin"):
        errors.append("group:admin doit exister et contenir au moins un membre")
    elif not isinstance(groups["group:admin"], list):
        errors.append("group:admin doit être une liste")

    owners = policy.get("tagOwners")
    if not isinstance(owners, dict):
        errors.append("tagOwners manquant")
        owners = {}
    for tag in REQUIRED_TAGS:
        if tag not in owners:
            errors.append(f"{tag} absent de tagOwners")
    admin_owners = owners.get("tag:admin")
    if isinstance(admin_owners, list) and any(owner != "autogroup:owner" for owner in admin_owners):
        errors.append("tag:admin ne peut appartenir qu'à autogroup:owner")

    grants = policy.get("grants")
    if not isinstance(grants, list) or not grants:
        errors.append("grants manquant")
        grants = []
    for index, grant in enumerate(grants):
        errors.extend(_check_grant(index, grant))

    ssh_rules = policy.get("ssh")
    if not isinstance(ssh_rules, list) or not ssh_rules:
        errors.append("ssh manquant")
        ssh_rules = []
    saw_check = False
    saw_vl_admin = False
    for index, rule in enumerate(ssh_rules):
        rule_errors, flags = _check_ssh(index, rule)
        errors.extend(rule_errors)
        saw_check = saw_check or flags["check_admin"]
        saw_vl_admin = saw_vl_admin or flags["vl_admin"]
    if not saw_check:
        errors.append("aucune règle SSH check depuis group:admin")
    if not saw_vl_admin:
        errors.append("le compte Unix vl-admin doit être autorisé en SSH")

    if not policy.get("tests"):
        errors.append("tests manquant")
    if not policy.get("sshTests"):
        errors.append("sshTests manquant")

    node_attrs = policy.get("nodeAttrs") or []
    if isinstance(node_attrs, list):
        for attr in node_attrs:
            if isinstance(attr, dict) and "funnel" in (attr.get("attr") or []):
                errors.append("funnel est interdit")
    if "autoApprovers" in policy:
        errors.append("autoApprovers (exit node, routes) est interdit dans ce MVP")

    return errors


def _check_grant(index: int, grant: Any) -> list[str]:
    prefix = f"grants[{index}]"
    if not isinstance(grant, dict):
        return [f"{prefix} doit être un objet"]
    src = grant.get("src")
    dst = grant.get("dst")
    ip_caps = grant.get("ip")
    errors: list[str] = []
    if not isinstance(src, list) or not src:
        errors.append(f"{prefix}.src invalide")
        src = []
    if not isinstance(dst, list) or not dst:
        errors.append(f"{prefix}.dst invalide")
        dst = []
    if not isinstance(ip_caps, list) or not ip_caps:
        errors.append(f"{prefix}.ip invalide")
        ip_caps = []
    if "*" in src:
        errors.append(f"{prefix} src * interdit")
    if "*" in dst:
        errors.append(f"{prefix} dst * interdit")
    if "autogroup:internet" in src or "autogroup:internet" in dst:
        errors.append(f"{prefix} autogroup:internet interdit")
    if "*" in ip_caps and dst != SELF_DST:
        errors.append(f"{prefix} ip * réservé à autogroup:self")
    joined = " ".join(str(item) for item in ip_caps)
    if "3389" in joined:
        errors.append(f"{prefix} le port 3389 est interdit")
    return errors


def _check_ssh(index: int, rule: Any) -> tuple[list[str], dict[str, bool]]:
    prefix = f"ssh[{index}]"
    flags = {"check_admin": False, "vl_admin": False}
    if not isinstance(rule, dict):
        return [f"{prefix} doit être un objet"], flags
    errors: list[str] = []
    src = rule.get("src") if isinstance(rule.get("src"), list) else []
    users = rule.get("users") if isinstance(rule.get("users"), list) else []
    action = rule.get("action")
    if action not in {"accept", "check"}:
        errors.append(f"{prefix}.action invalide")
    if "*" in src:
        errors.append(f"{prefix} src * interdit")
    if "root" in users:
        errors.append(f"{prefix} root interdit")
    if "autogroup:nonroot" in users:
        errors.append(f"{prefix} autogroup:nonroot est trop large")
    if "vl-admin" in users:
        flags["vl_admin"] = True
    if action == "check" and "group:admin" in src:
        flags["check_admin"] = True
    if action == "check" and any(str(item).startswith("tag:") for item in src):
        errors.append(f"{prefix} un nœud tagué ne peut pas utiliser check")
    if not users:
        errors.append(f"{prefix}.users vide")
    return errors, flags


def validate_text(text: str) -> list[str]:
    try:
        policy = hujson_loads(text)
    except (ValueError, json.JSONDecodeError) as exc:
        return [f"HuJSON illisible : {exc}"]
    return validate_policy(policy)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: validate_policy.py policy.hujson", file=sys.stderr)
        return 2
    path = Path(argv[1])
    errors = validate_text(path.read_text(encoding="utf-8"))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print(f"politique valide : {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
