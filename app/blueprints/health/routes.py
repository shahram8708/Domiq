"""Health check endpoints for DOMIQ platform."""

from flask import Blueprint, Response, jsonify

from app.utils.metrics import (
    ai_generation_cost_sgd_total,
    ai_generation_total,
    celery_tasks_total,
    http_request_duration_seconds,
    http_requests_total,
    quotations_generated_total,
    redis_queue_depth,
    db_pool_size,
    update_infrastructure_metrics,
)
from app.utils.response_utils import success_response

health_bp = Blueprint("health", __name__)


@health_bp.route("/healthz", methods=["GET"])
def liveness():
    """Liveness check endpoint — always returns 200 if process is running.
    ---
    tags:
      - Health
    summary: Liveness check
    description: Returns 200 immediately. Does not check dependencies.
    responses:
      200:
        description: Service is alive
    """
    return success_response({"status": "ok", "service": "domiq-api"})


@health_bp.route("/readyz", methods=["GET"])
def readiness():
    """Readiness check endpoint — tests DB and Redis connectivity.
    ---
    tags:
      - Health
    summary: Readiness check
    description: Tests database and Redis connectivity. Returns 503 if either fails.
    responses:
      200:
        description: Service is ready
      503:
        description: One or more dependencies are unavailable
    """
    db_status = "ok"
    redis_status = "ok"
    db_error = None
    redis_error = None

    try:
        from app.extensions import db
        db.session.execute(db.text("SELECT 1"))
    except Exception as exc:
        db_status = "error"
        db_error = type(exc).__name__

    try:
        from app.extensions import redis_client
        redis_client.ping()
    except Exception as exc:
        redis_status = "error"
        redis_error = type(exc).__name__

    is_ready = db_status == "ok" and redis_status == "ok"
    status_code = 200 if is_ready else 503
    overall = "ready" if is_ready else "not_ready"

    payload = {
        "status": overall,
        "database": db_status,
        "redis": redis_status,
    }
    if db_error:
        payload["database_error"] = db_error
    if redis_error:
        payload["redis_error"] = redis_error

    return jsonify({"data": payload}), status_code


@health_bp.route("/metrics", methods=["GET"])
def metrics():
    """Prometheus metrics endpoint.
    ---
    tags:
      - Health
    summary: Prometheus metrics
    description: Returns metrics in Prometheus text format.
    produces:
      - text/plain
    responses:
      200:
        description: Prometheus metrics text
    """
    from flask import current_app
    from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

    update_infrastructure_metrics(current_app)
    data = generate_latest()
    return Response(data, mimetype=CONTENT_TYPE_LATEST)
