"""Unit tests for devops-app Flask service."""

from __future__ import annotations

import os

import pytest

os.environ["ENABLE_TRAFFIC_SIMULATION"] = "false"

from app import create_app  # noqa: E402


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_NAME", "hello-newapp")
    monkeypatch.setenv("DEPARTMENT", "devops")
    monkeypatch.setenv("APP_USERNAME", "testuser")
    monkeypatch.setenv("APP_ENV", "qa")
    monkeypatch.setenv("APP_VERSION", "2.1.0")
    monkeypatch.setenv("GIT_SHA", "abc1234")
    test_app = create_app()
    test_app.config.update(TESTING=True)
    with test_app.test_client() as test_client:
        yield test_client


def test_index_displays_environment_and_counters(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "hello-newapp" in body
    assert "Environment: qa" in body
    assert "devops" in body
    assert "testuser" in body
    assert "Sample Counters" in body
    assert "HTTP Requests" in body
    assert "Errors" in body


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "healthy"
    assert data["appname"] == "hello-newapp"
    assert data["environment"] == "qa"
    assert data["version"] == "2.1.0"
    assert data["git_sha"] == "abc1234"
    assert isinstance(data["uptime_seconds"], int | float)


def test_healthz_alias(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "healthy"


def test_version_endpoint(client):
    resp = client.get("/version")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data == {
        "appname": "hello-newapp",
        "department": "devops",
        "username": "testuser",
        "environment": "qa",
        "version": "2.1.0",
        "git_sha": "abc1234",
        "delivery": "gitops-argocd",
    }


def test_metrics_endpoint_exposes_prometheus_metrics(client):
    # Trigger a request first so real request counters are populated
    client.get("/health")
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.content_type
    text = resp.get_data(as_text=True)
    for metric_name in [
        "http_requests_total",
        "active_connections",
        "request_latency_seconds",
        "response_time_seconds",
        "app_info",
        "app_state",
        "errors_total",
        "request_duration_seconds",
        "db_connections",
        "db_queries_total",
        "cpu_usage_percent",
        "flask_http_responses_total",
    ]:
        assert metric_name in text, f"Expected metric {metric_name} in /metrics output"


def test_not_found_returns_404(client):
    resp = client.get("/does-not-exist")
    assert resp.status_code == 404
