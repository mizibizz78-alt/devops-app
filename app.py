"""DevOps End-to-End Flask application with Prometheus observability.

Preserves the course hello-newapp functionality (HTML counter summary, /metrics
with all 10 Prometheus metric types, and background traffic simulation) while
adding environment-driven configuration, /health, /version, and structured
application logging.
"""

from __future__ import annotations

import logging
import os
import random
import threading
import time
from html import escape

from flask import Flask, Response, g, jsonify, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    Counter,
    Enum,
    Gauge,
    Histogram,
    Info,
    Summary,
    generate_latest,
)
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily


def configure_logging() -> logging.Logger:
    """Configure structured application logging."""
    log_level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    log_level = getattr(logging, log_level_name, logging.INFO)
    logging.basicConfig(
        level=log_level,
        format=(
            "%(asctime)s level=%(levelname)s logger=%(name)s "
            "env=" + os.getenv("APP_ENV", "local") + " %(message)s"
        ),
    )
    return logging.getLogger("devops_app")


logger = configure_logging()
START_TIME = time.monotonic()


def get_app_config() -> dict[str, str]:
    """Read application metadata and environment configuration dynamically."""
    return {
        "appname": os.getenv("APP_NAME", "hello-newapp"),
        "department": os.getenv("DEPARTMENT", "devops"),
        "username": os.getenv("APP_USERNAME", "devops-user"),
        "environment": os.getenv("APP_ENV", "local"),
        "version": os.getenv("APP_VERSION", "1.0.0"),
        "git_sha": os.getenv("GIT_SHA", "local-dev"),
        "git_repo": os.getenv(
            "GIT_REPO",
            "https://github.com/elevy99927-demos/hello-newapp",
        ),
        "gitops_repo": os.getenv(
            "GITOPS_REPO",
            "https://github.com/elevy99927-demos/gitops",
        ),
    }


# ------------------------------------------------------------------------------
# Prometheus Metrics (preserving all 10 metric patterns from hello-newapp)
# ------------------------------------------------------------------------------

# 1. Counter
http_requests_total = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint"],
)

# 2. Gauge
active_connections = Gauge(
    "active_connections",
    "Number of active connections",
)

# 3. Summary
request_latency = Summary(
    "request_latency_seconds",
    "Request latency in seconds",
    ["endpoint"],
)

# 4. Histogram
response_time = Histogram(
    "response_time_seconds",
    "Response time in seconds",
    ["endpoint"],
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 5.0, float("inf")],
)

# 5. Info
app_info = Info("app", "Application information")
_initial_cfg = get_app_config()
app_info.info(
    {
        "version": _initial_cfg["version"],
        "environment": _initial_cfg["environment"],
        "appname": _initial_cfg["appname"],
        "department": _initial_cfg["department"],
        "username": _initial_cfg["username"],
        "language": "python",
        "framework": "flask-prometheus_client",
    }
)

# 6. Enum
app_state = Enum(
    "app_state",
    "Current application state",
    states=["starting", "running", "degraded", "stopped"],
)
app_state.state("running")

# 7. Counter with Labels
error_total = Counter(
    "errors_total",
    "Total errors by type",
    ["error_type", "severity"],
)

# 8. Histogram with Exemplars
request_duration = Histogram(
    "request_duration_seconds",
    "Request duration with exemplars",
)

# Additional real-request status counter for accurate SLO / error-rate alerting
flask_http_responses_total = Counter(
    "flask_http_responses_total",
    "Total real Flask HTTP responses by method, endpoint, and status code",
    ["method", "endpoint", "status"],
)


# 9. Custom Collector
class DatabaseCollector:
    """Custom collector emitting simulated database connection and query metrics."""

    def collect(self):
        connections = GaugeMetricFamily(
            "db_connections",
            "Database connections",
            labels=["state"],
        )
        # Non-cryptographic synthetic demo metrics
        connections.add_metric(["active"], random.randint(1, 50))  # nosec B311
        connections.add_metric(["idle"], random.randint(0, 10))  # nosec B311
        yield connections

        queries = CounterMetricFamily(
            "db_queries_total",
            "Total database queries",
            labels=["type"],
        )
        queries.add_metric(["select"], random.randint(100, 10000))  # nosec B311
        queries.add_metric(["insert"], random.randint(10, 1000))  # nosec B311
        yield queries


REGISTRY.register(DatabaseCollector())

# 10. Gauge with callback
cpu_usage = Gauge("cpu_usage_percent", "Simulated CPU usage")
cpu_usage.set_function(lambda: random.uniform(10.0, 90.0))  # nosec B311


_traffic_thread_started = False
_traffic_lock = threading.Lock()


def simulate_traffic() -> None:
    """Background daemon thread generating synthetic metric data for dashboards."""
    while True:
        method = random.choice(["GET", "POST", "PUT", "DELETE"])  # nosec B311
        endpoint = random.choice(["/api/users", "/api/orders", "/api/products"])  # nosec B311
        http_requests_total.labels(method=method, endpoint=endpoint).inc()

        active_connections.set(random.randint(1, 100))  # nosec B311
        request_latency.labels(endpoint=endpoint).observe(random.uniform(0.01, 2.0))  # nosec B311
        response_time.labels(endpoint=endpoint).observe(random.uniform(0.01, 5.0))  # nosec B311

        error_type = random.choice(["timeout", "connection", "validation", "auth"])  # nosec B311
        severity = random.choice(["low", "medium", "high"])  # nosec B311
        error_total.labels(error_type=error_type, severity=severity).inc()

        trace_id = f"trace-{random.randint(1000, 9999)}"  # nosec B311
        request_duration.observe(
            random.uniform(0.1, 3.0),  # nosec B311
            exemplar={"trace_id": trace_id},
        )

        if random.random() < 0.05:  # nosec B311
            app_state.state(random.choice(["running", "degraded"]))  # nosec B311

        time.sleep(2)


def ensure_traffic_thread() -> None:
    """Start the background traffic thread once unless disabled via env var."""
    global _traffic_thread_started
    if os.getenv("ENABLE_TRAFFIC_SIMULATION", "true").lower() not in {"1", "true", "yes"}:
        return
    with _traffic_lock:
        if not _traffic_thread_started:
            thread = threading.Thread(target=simulate_traffic, daemon=True)
            thread.start()
            _traffic_thread_started = True
            logger.info("event=traffic_simulation_started")


def create_app() -> Flask:
    """Flask application factory."""
    flask_app = Flask(__name__)

    @flask_app.before_request
    def start_timer() -> None:
        g.start_time = time.monotonic()

    @flask_app.after_request
    def record_request_metrics(response: Response) -> Response:
        elapsed = time.monotonic() - getattr(g, "start_time", time.monotonic())
        endpoint = request.path
        method = request.method
        status = str(response.status_code)

        if endpoint != "/metrics":
            http_requests_total.labels(method=method, endpoint=endpoint).inc()
            response_time.labels(endpoint=endpoint).observe(elapsed)
            request_latency.labels(endpoint=endpoint).observe(elapsed)
            flask_http_responses_total.labels(
                method=method,
                endpoint=endpoint,
                status=status,
            ).inc()
            logger.info(
                "event=http_request method=%s path=%s status=%s duration_ms=%.2f",
                method,
                endpoint,
                status,
                elapsed * 1000.0,
            )
        return response

    @flask_app.route("/")
    def index() -> str:
        cfg = get_app_config()
        rows = ""
        for method in ["GET", "POST", "PUT", "DELETE"]:
            for ep in ["/api/users", "/api/orders", "/api/products"]:
                val = http_requests_total.labels(method=method, endpoint=ep)._value.get()
                rows += f"<tr><td>{method}</td><td>{ep}</td><td>{val}</td></tr>"

        err_rows = ""
        for etype in ["timeout", "connection", "validation", "auth"]:
            for sev in ["low", "medium", "high"]:
                val = error_total.labels(error_type=etype, severity=sev)._value.get()
                err_rows += f"<tr><td>{etype}</td><td>{sev}</td><td>{val}</td></tr>"

        env_escaped = escape(cfg["environment"])
        appname_escaped = escape(cfg["appname"])
        dept_escaped = escape(cfg["department"])
        user_escaped = escape(cfg["username"])
        version_escaped = escape(cfg["version"])
        sha_escaped = escape(cfg["git_sha"])
        git_repo_escaped = escape(cfg["git_repo"])
        gitops_repo_escaped = escape(cfg["gitops_repo"])

        return (
            f"<h1>{appname_escaped} — Environment: {env_escaped}</h1>"
            f"<p><strong>Department:</strong> {dept_escaped} | "
            f"<strong>User:</strong> {user_escaped} | "
            f"<strong>Version:</strong> {version_escaped} ({sha_escaped})</p>"
            "<p>"
            '<a href="/health">/health</a> | '
            '<a href="/version">/version</a> | '
            '<a href="/metrics">/metrics</a>'
            "</p>"
            "<hr>"
            "<h2>Sample Counters</h2>"
            "<h3>HTTP Requests</h3>"
            "<table border='1' cellpadding='5' cellspacing='0'>"
            "<tr><th>Method</th><th>Endpoint</th><th>Count</th></tr>"
            f"{rows}</table>"
            "<h3>Errors</h3>"
            "<table border='1' cellpadding='5' cellspacing='0'>"
            "<tr><th>Type</th><th>Severity</th><th>Count</th></tr>"
            f"{err_rows}</table>"
            "<hr>"
            "<h2>App Info</h2>"
            f'<p>Git Repo: <a href="{git_repo_escaped}">{git_repo_escaped}</a></p>'
            f'<p>GitOps: <a href="{gitops_repo_escaped}">{gitops_repo_escaped}</a></p>'
            f"<p>Department: {dept_escaped}</p>"
            f"<p>Username: {user_escaped}</p>"
        )

    @flask_app.route("/health")
    @flask_app.route("/healthz")
    def health() -> tuple[Response, int]:
        cfg = get_app_config()
        uptime_seconds = round(time.monotonic() - START_TIME, 2)
        return (
            jsonify(
                {
                    "status": "healthy",
                    "appname": cfg["appname"],
                    "environment": cfg["environment"],
                    "version": cfg["version"],
                    "git_sha": cfg["git_sha"],
                    "uptime_seconds": uptime_seconds,
                }
            ),
            200,
        )

    @flask_app.route("/version")
    def version() -> tuple[Response, int]:
        cfg = get_app_config()
        return (
            jsonify(
                {
                    "appname": cfg["appname"],
                    "department": cfg["department"],
                    "username": cfg["username"],
                    "environment": cfg["environment"],
                    "version": cfg["version"],
                    "git_sha": cfg["git_sha"],
                    "delivery": "gitops-argocd",
                }
            ),
            200,
        )

    @flask_app.route("/metrics")
    def metrics() -> Response:
        return Response(generate_latest(REGISTRY), mimetype=CONTENT_TYPE_LATEST)

    return flask_app


app = create_app()
ensure_traffic_thread()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    cfg = get_app_config()
    logger.info(
        "event=server_starting appname=%s department=%s username=%s env=%s version=%s port=%d",
        cfg["appname"],
        cfg["department"],
        cfg["username"],
        cfg["environment"],
        cfg["version"],
        port,
    )
    app.run(host="0.0.0.0", port=port)  # nosec B104
