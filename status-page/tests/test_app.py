import json
from datetime import datetime, timedelta, timezone

import pytest

import app as app_module
from app import create_app, scrub_sentry_event
from probes import ProbeError, assert_probe_host, evaluate, parse_services


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("HOMELAB_SERVICES", raising=False)
    monkeypatch.delenv("HEARTBEAT_TOKEN", raising=False)
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    return create_app().test_client()


def test_default_page_lists_roles_without_tailscale_addresses(client):
    response = client.get("/")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Void Lark" in body
    assert "Station Linux" in body
    assert "Portable Linux" in body
    assert "non sondé" in body
    assert "100.64." not in body
    assert "example.ts.net" not in body


def test_healthz_and_security_headers(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "no-store" in response.headers["Cache-Control"]


def test_invalid_service_config(monkeypatch):
    monkeypatch.setenv("HOMELAB_SERVICES", "{")
    client = create_app().test_client()
    response = client.get("/")
    assert "JSON" in response.get_data(as_text=True)
    api = client.get("/api/status")
    assert "error" in api.get_json()


def test_heartbeat_requires_token_and_known_service(monkeypatch):
    monkeypatch.delenv("HEARTBEAT_TOKEN", raising=False)
    unconfigured = create_app().test_client()
    assert unconfigured.post("/api/heartbeat", data=b"{}").status_code == 503

    monkeypatch.setenv("HEARTBEAT_TOKEN", "test-token-value")
    monkeypatch.setenv(
        "HOMELAB_SERVICES",
        json.dumps([{"name": "station", "kind": "heartbeat"}]),
    )
    client = create_app().test_client()
    denied = client.post("/api/heartbeat", data=b'{"name":"station","ok":true}')
    assert denied.status_code == 401

    ok = client.post(
        "/api/heartbeat",
        data=b'{"name":"station","ok":true,"detail":"sshd"}',
        headers={"Authorization": "Bearer test-token-value"},
    )
    assert ok.status_code == 200
    page = client.get("/").get_data(as_text=True)
    assert "nominal" in page
    assert "sshd" in page

    unknown = client.post(
        "/api/heartbeat",
        data=b'{"name":"autre","ok":true}',
        headers={"Authorization": "Bearer test-token-value"},
    )
    assert unknown.status_code == 404

    fuzzy = client.post(
        "/api/heartbeat",
        data=b'{"name":"station","ok":"false"}',
        headers={"Authorization": "Bearer test-token-value"},
    )
    assert fuzzy.status_code == 400


def test_heartbeat_detail_is_escaped(monkeypatch):
    monkeypatch.setenv("HEARTBEAT_TOKEN", "test-token-value")
    monkeypatch.setenv(
        "HOMELAB_SERVICES",
        json.dumps([{"name": "station", "kind": "heartbeat"}]),
    )
    client = create_app().test_client()
    client.post(
        "/api/heartbeat",
        data=b'{"name":"station","ok":false,"detail":"<script>alert(1)</script>"}',
        headers={"Authorization": "Bearer test-token-value"},
    )
    body = client.get("/").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;" in body


def test_blocked_probe_targets():
    for host in ("127.0.0.1", "169.254.169.254", "localhost", "metadata.google.internal", "100." + "64.1.2"):
        with pytest.raises(ProbeError):
            assert_probe_host(host)
    services, error = parse_services(
        json.dumps([{"name": "meta", "kind": "http", "url": "http://169.254.169.254/"}])
    )
    assert services == []
    assert error


def test_evaluate_uses_injected_probes_only():
    services = [
        {"name": "web", "kind": "http", "url": "https://example.com/health", "note": ""},
    ]
    called = {}

    def fake_http(url, timeout):
        called["url"] = url
        return False, "http 503"

    report = evaluate(services, {}, http_probe=fake_http, tcp_probe=lambda *args: (_ for _ in ()).throw(AssertionError))
    assert called["url"] == "https://example.com/health"
    assert report["overall"]["state"] == "down"


def test_stale_heartbeat():
    services = [{"name": "station", "kind": "heartbeat", "note": ""}]
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    report = evaluate(services, {"station": {"ok": True, "detail": "vieux", "at": past}}, stale_seconds=60)
    assert report["services"][0]["state"] == "stale"


def test_sentry_scrub_and_optional_init(monkeypatch):
    event = {"request": {"headers": {"Authorization": "Bearer secret", "User-Agent": "x"}}}
    cleaned = scrub_sentry_event(event, None)
    assert cleaned["request"]["headers"]["Authorization"] == "[redacted]"
    assert "secret" not in json.dumps(cleaned)

    calls = {}

    def fake_init(**kwargs):
        calls.update(kwargs)

    monkeypatch.setattr(app_module.sentry_sdk, "init", fake_init)
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    create_app()
    assert calls == {}

    monkeypatch.setenv("SENTRY_DSN", "https://public-key@o0.ingest.us.sentry.io/1")
    create_app()
    assert calls["send_default_pii"] is False
    assert calls["before_send"] is scrub_sentry_event


def test_status_is_cached_between_visits_and_reset_by_heartbeat(monkeypatch):
    monkeypatch.setenv("HEARTBEAT_TOKEN", "test-token-value")
    monkeypatch.setenv("STATUS_CACHE_SECONDS", "60")
    monkeypatch.setenv(
        "HOMELAB_SERVICES",
        json.dumps([{"name": "station", "kind": "heartbeat"}]),
    )
    calls = []
    real_evaluate = app_module.evaluate

    def counting_evaluate(*args, **kwargs):
        calls.append(1)
        return real_evaluate(*args, **kwargs)

    monkeypatch.setattr(app_module, "evaluate", counting_evaluate)
    client = create_app().test_client()
    client.get("/")
    client.get("/api/status")
    client.get("/")
    assert len(calls) == 1

    ok = client.post(
        "/api/heartbeat",
        data=b'{"name":"station","ok":true,"detail":"sshd"}',
        headers={"Authorization": "Bearer test-token-value"},
    )
    assert ok.status_code == 200
    assert "nominal" in client.get("/").get_data(as_text=True)
    assert len(calls) == 2


def test_status_cache_follows_service_configuration(monkeypatch):
    monkeypatch.setenv("STATUS_CACHE_SECONDS", "300")
    monkeypatch.setenv("HOMELAB_SERVICES", "{")
    client = create_app().test_client()
    assert "error" in client.get("/api/status").get_json()
    monkeypatch.setenv("HOMELAB_SERVICES", json.dumps([{"name": "station", "kind": "heartbeat"}]))
    assert "error" not in client.get("/api/status").get_json()

