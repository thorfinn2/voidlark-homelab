"""Page de statut du homelab. Configuration uniquement par variables d'environnement."""

from __future__ import annotations

import hmac
import json
import os
import threading
import time
from datetime import datetime, timezone

import sentry_sdk
from flask import Flask, jsonify, render_template, request

from probes import ProbeError, evaluate, parse_services, record_heartbeat

MAX_BODY = 2048


def scrub_sentry_event(event, hint):
    request_info = event.get("request") or {}
    headers = request_info.get("headers")
    if isinstance(headers, dict):
        for key in list(headers):
            if key.lower() in {"authorization", "cookie", "x-heartbeat-token"}:
                headers[key] = "[redacted]"
    return event


def _sentry_dsn() -> str:
    return os.environ.get("SENTRY_DSN", "").strip()


def _init_sentry() -> None:
    dsn = _sentry_dsn()
    if not (dsn.startswith("https://") and "@" in dsn):
        return
    sentry_sdk.init(
        dsn=dsn,
        environment=os.environ.get("SENTRY_ENVIRONMENT", "production"),
        send_default_pii=False,
        traces_sample_rate=0.0,
        include_local_variables=False,
        before_send=scrub_sentry_event,
    )


def _int_env(name: str, default: int, upper: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(1, min(value, upper))


def _bearer() -> str:
    header = request.headers.get("Authorization", "")
    prefix = "Bearer "
    if not header.startswith(prefix):
        return ""
    return header[len(prefix) :].strip()


def _token_ok(provided: str, expected: str) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def create_app() -> Flask:
    flask_app = Flask(__name__)
    flask_app.config["HEARTBEATS"] = {}
    status_cache: dict = {"value": None, "raw": None, "at": 0.0}
    status_lock = threading.Lock()
    flask_app.config["TITLE"] = os.environ.get("STATUS_TITLE", "Homelab Void Lark").strip() or "Homelab Void Lark"
    _init_sentry()

    @flask_app.after_request
    def _headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; base-uri 'none'"
        response.headers["Cache-Control"] = "no-store"
        return response

    @flask_app.get("/healthz")
    def healthz():
        return jsonify(status="ok")

    @flask_app.get("/")
    def index():
        payload, error = _status_payload()
        return render_template(
            "index.html",
            title=flask_app.config["TITLE"],
            error=error,
            overall=payload["overall"],
            services=payload["services"],
            checked_at=payload["checked_at"],
        )

    @flask_app.get("/api/status")
    def api_status():
        payload, error = _status_payload()
        body = dict(payload)
        if error:
            body["error"] = error
            return jsonify(body), 200
        return jsonify(body)

    @flask_app.post("/api/heartbeat")
    def heartbeat():
        expected = os.environ.get("HEARTBEAT_TOKEN", "").strip()
        if not expected:
            return jsonify(error="heartbeat non configuré"), 503
        if not _token_ok(_bearer(), expected):
            return jsonify(error="non autorisé"), 401
        raw = request.get_data(cache=False) or b""
        if len(raw) > MAX_BODY:
            return jsonify(error="corps trop grand"), 413
        try:
            data = json.loads(raw.decode("utf-8")) if raw else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = None
        if not isinstance(data, dict):
            return jsonify(error="json objet requis"), 400
        services, error = parse_services(os.environ.get("HOMELAB_SERVICES"))
        if error:
            return jsonify(error=error), 400
        try:
            record_heartbeat(
                flask_app.config["HEARTBEATS"],
                services,
                str(data.get("name", "")).strip(),
                data.get("ok"),
                data.get("detail", ""),
                datetime.now(timezone.utc),
            )
        except ProbeError as exc:
            status = 404 if str(exc) == "service inconnu" else 400
            return jsonify(error=str(exc)), status
        with status_lock:
            status_cache["value"] = None
        return jsonify(status="ok")

    def _compute_status(raw: str | None) -> tuple[dict, str | None]:
        services, error = parse_services(raw)
        if error:
            empty = evaluate([], {})
            return empty, error
        stale = _int_env("HEARTBEAT_STALE_SECONDS", 900, 86400)
        timeout = min(5.0, float(_int_env("PROBE_TIMEOUT_SECONDS", 2, 5)))
        return evaluate(services, flask_app.config["HEARTBEATS"], stale_seconds=stale, timeout=timeout), None

    def _status_payload() -> tuple[dict, str | None]:
        # Les sondes ne partent pas à chaque visite : un instantané sert tous les
        # visiteurs pendant STATUS_CACHE_SECONDS (15 s par défaut, 300 s au plus).
        # Le verrou évite que des requêtes simultanées relancent les sondes.
        raw = os.environ.get("HOMELAB_SERVICES")
        ttl = _int_env("STATUS_CACHE_SECONDS", 15, 300)
        with status_lock:
            cached = status_cache["value"]
            fresh = time.monotonic() - status_cache["at"] < ttl
            if cached is not None and status_cache["raw"] == raw and fresh:
                return cached
            result = _compute_status(raw)
            status_cache.update(value=result, raw=raw, at=time.monotonic())
            return result

    return flask_app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
