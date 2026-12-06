"""Sondes de la page de statut. Aucune adresse Tailscale n'est codée en dur."""

from __future__ import annotations

import ipaddress
import socket
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Callable

BLOCKED_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "metadata",
    "metadata.google.internal",
    "metadata.google.com",
}
MAX_SERVICES = 12
DEFAULT_SERVICES = [
    {
        "name": "Poste Windows",
        "kind": "none",
        "note": "Hors périmètre du durcissement Linux",
    },
    {
        "name": "Station Linux",
        "kind": "none",
        "note": "Linux, compte Unix vl-admin",
    },
    {
        "name": "Portable Linux",
        "kind": "none",
        "note": "Portable Linux, hors tailnet depuis Heroku",
    },
]


class ProbeError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ProbeError("redirection refusée")


def is_safe_probe_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return bool(address.is_global)


def assert_probe_host(host: str) -> None:
    cleaned = host.strip().rstrip(".").lower()
    if cleaned in BLOCKED_HOSTS or cleaned.endswith(".localhost"):
        raise ProbeError("hôte interdit")
    try:
        ipaddress.ip_address(cleaned)
    except ValueError:
        literal_ip = False
    else:
        literal_ip = True
    if literal_ip:
        if not is_safe_probe_ip(cleaned):
            raise ProbeError("adresse non publique")
        return
    try:
        infos = socket.getaddrinfo(cleaned, None)
    except socket.gaierror as exc:
        raise ProbeError("résolution impossible") from exc
    addresses = {item[4][0] for item in infos}
    if not addresses or any(not is_safe_probe_ip(addr) for addr in addresses):
        raise ProbeError("résolution vers une adresse non publique")


def parse_services(raw: str | None) -> tuple[list[dict], str | None]:
    if raw is None or raw.strip() == "":
        return [dict(item) for item in DEFAULT_SERVICES], None
    import json

    try:
        loaded = json.loads(raw)
    except json.JSONDecodeError:
        return [], "HOMELAB_SERVICES n'est pas du JSON"
    if not isinstance(loaded, list):
        return [], "HOMELAB_SERVICES doit être une liste"
    if len(loaded) > MAX_SERVICES:
        return [], f"trop de services (maximum {MAX_SERVICES})"
    services: list[dict] = []
    for index, item in enumerate(loaded):
        try:
            services.append(_normalize_service(item))
        except ProbeError as exc:
            return [], f"service {index} : {exc}"
    return services, None


def _normalize_service(item: object) -> dict:
    if not isinstance(item, dict):
        raise ProbeError("entrée invalide")
    name = str(item.get("name", "")).strip()
    kind = str(item.get("kind", "none")).strip()
    if not name or len(name) > 64 or any(ord(char) < 32 for char in name):
        raise ProbeError("nom invalide")
    if kind not in {"none", "heartbeat", "tcp", "http"}:
        raise ProbeError("kind invalide")
    note = str(item.get("note", "")).strip()
    if len(note) > 160:
        raise ProbeError("note trop longue")
    service = {"name": name, "kind": kind, "note": note}
    if kind == "http":
        url = str(item.get("url", "")).strip()
        _validate_http_url(url)
        service["url"] = url
    if kind == "tcp":
        host = str(item.get("host", "")).strip()
        port = item.get("port")
        if not host or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ProbeError("host ou port tcp invalide")
        assert_probe_host(host)
        service["host"] = host
        service["port"] = port
    return service


def _validate_http_url(url: str) -> None:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ProbeError("url http(s) requise")
    if parsed.username or parsed.password:
        raise ProbeError("url avec identifiants refusée")
    assert_probe_host(parsed.hostname)


def sanitize_detail(value: object) -> str:
    text = str(value or "")
    cleaned = "".join(char for char in text if ord(char) >= 32 or char in "\t")
    return cleaned[:200]


def record_heartbeat(store: dict, services: list[dict], name: str, ok: object, detail: object, now: datetime) -> None:
    known = {item["name"] for item in services if item["kind"] == "heartbeat"}
    if name not in known:
        raise ProbeError("service inconnu")
    if not isinstance(ok, bool):
        raise ProbeError("ok doit être un booléen")
    store[name] = {"ok": ok, "detail": sanitize_detail(detail), "at": now}


def probe_tcp(host: str, port: int, timeout: float) -> tuple[bool, str]:
    assert_probe_host(host)
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, "tcp ouvert"
    except OSError:
        return False, "tcp fermé ou injoignable"


def probe_http(url: str, timeout: float) -> tuple[bool, str]:
    _validate_http_url(url)
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": "voidlark-homelab-status/0"})
    try:
        with opener.open(request, timeout=timeout) as response:
            code = getattr(response, "status", None) or response.getcode()
    except ProbeError:
        raise
    except urllib.error.HTTPError as exc:
        return False, f"http {exc.code}"
    except urllib.error.URLError:
        return False, "http injoignable"
    if 200 <= int(code) < 400:
        return True, f"http {code}"
    return False, f"http {code}"


def evaluate(
    services: list[dict],
    heartbeats: dict,
    now: datetime | None = None,
    stale_seconds: int = 900,
    timeout: float = 2.0,
    tcp_probe: Callable[..., tuple[bool, str]] = probe_tcp,
    http_probe: Callable[..., tuple[bool, str]] = probe_http,
) -> dict:
    moment = now or datetime.now(timezone.utc)
    rows = []
    for service in services:
        rows.append(_evaluate_one(service, heartbeats, moment, stale_seconds, timeout, tcp_probe, http_probe))
    return {
        "checked_at": _iso(moment),
        "overall": _overall(rows),
        "services": rows,
    }


def _evaluate_one(service, heartbeats, moment, stale_seconds, timeout, tcp_probe, http_probe) -> dict:
    kind = service["kind"]
    base = {
        "name": service["name"],
        "kind": kind,
        "note": service.get("note", ""),
        "checked_at": _iso(moment),
    }
    if kind == "none":
        return {**base, "state": "unknown", "label": "non sondé", "detail": service.get("note") or "aucune sonde"}
    if kind == "heartbeat":
        beat = heartbeats.get(service["name"])
        if not beat:
            return {**base, "state": "unknown", "label": "en attente", "detail": "aucun signal de vie"}
        age = (moment - beat["at"]).total_seconds()
        if age > stale_seconds:
            return {**base, "state": "stale", "label": "périmé", "detail": beat["detail"] or "signal trop ancien"}
        if beat["ok"]:
            return {**base, "state": "ok", "label": "nominal", "detail": beat["detail"] or "signal récent"}
        return {**base, "state": "down", "label": "incident", "detail": beat["detail"] or "signal négatif"}
    try:
        if kind == "tcp":
            ok, detail = tcp_probe(service["host"], service["port"], timeout)
        else:
            ok, detail = http_probe(service["url"], timeout)
    except ProbeError as exc:
        return {**base, "state": "error", "label": "refusé", "detail": str(exc)}
    if ok:
        return {**base, "state": "ok", "label": "nominal", "detail": detail}
    return {**base, "state": "down", "label": "incident", "detail": detail}


def _overall(rows: list[dict]) -> dict:
    states = {row["state"] for row in rows}
    if not rows:
        return {"state": "unknown", "label": "aucun service"}
    if "down" in states or "error" in states:
        return {"state": "down", "label": "incident"}
    if "stale" in states:
        return {"state": "stale", "label": "dégradé"}
    if states <= {"ok"}:
        return {"state": "ok", "label": "nominal"}
    if "ok" in states:
        return {"state": "unknown", "label": "partiel"}
    return {"state": "unknown", "label": "non sondé"}


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

