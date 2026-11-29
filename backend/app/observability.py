import logging
import time
import uuid

from flask import g, has_request_context, request
from prometheus_client import Counter, Histogram


HTTP_REQUESTS = Counter(
    "bside_http_requests_total",
    "HTTP requests served by the API.",
    ("method", "route", "status"),
)
HTTP_DURATION = Histogram(
    "bside_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
)


def configure_logging(app):
    logging.basicConfig(
        level=getattr(logging, app.config.get("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format=(
            "%(asctime)s %(levelname)s %(name)s "
            "request_id=%(request_id)s %(message)s"
        ),
    )

    old_factory = logging.getLogRecordFactory()

    def record_factory(*args, **kwargs):
        record = old_factory(*args, **kwargs)
        record.request_id = getattr(g, "request_id", "-") if has_request_context() else "-"
        return record

    logging.setLogRecordFactory(record_factory)


def start_request():
    supplied = request.headers.get("X-Request-ID", "")
    g.request_id = supplied[:64] if supplied and supplied.isascii() else uuid.uuid4().hex
    g.request_started_at = time.perf_counter()


def finish_request(response):
    route = request.url_rule.rule if request.url_rule else "unmatched"
    duration = time.perf_counter() - getattr(g, "request_started_at", time.perf_counter())
    HTTP_REQUESTS.labels(request.method, route, str(response.status_code)).inc()
    HTTP_DURATION.labels(request.method, route).observe(duration)
    response.headers["X-Request-ID"] = getattr(g, "request_id", uuid.uuid4().hex)
    return response
