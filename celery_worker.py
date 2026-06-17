"""Celery worker entry point for DOMIQ platform."""

import time

from celery.signals import task_failure, task_prerun, task_retry, task_success
from dotenv import load_dotenv

load_dotenv()

from app import create_app
import app.extensions as ext_module

flask_app = create_app("development")

with flask_app.app_context():
    celery = ext_module.celery

from app.tasks.ai_tasks import generate_ai_image
from app.tasks.cleanup_tasks import (
    archive_closed_project_files,
    cleanup_unconfirmed_uploads,
    daily_generation_budget_reset,
    refresh_pricing_cache,
)
from app.tasks.export_tasks import generate_quotation_pdf
from app.tasks.notification_tasks import (
    notify_admin_new_quotation,
    send_account_locked_email,
    send_password_reset_email,
    send_project_status_update_email,
    send_quotation_ready_email,
    send_verification_email,
)

from celery.schedules import crontab

celery.conf.beat_schedule = {
    "cleanup-unconfirmed-uploads": {
        "task": "app.tasks.cleanup_tasks.cleanup_unconfirmed_uploads",
        "schedule": crontab(minute=0),
        "options": {"queue": "cleanup"},
    },
    "archive-closed-project-files": {
        "task": "app.tasks.cleanup_tasks.archive_closed_project_files",
        "schedule": crontab(hour=18, minute=0),
        "options": {"queue": "cleanup"},
    },
    "refresh-pricing-cache": {
        "task": "app.tasks.cleanup_tasks.refresh_pricing_cache",
        "schedule": crontab(minute="0,30"),
        "options": {"queue": "cleanup"},
    },
    "daily-generation-budget-reset": {
        "task": "app.tasks.cleanup_tasks.daily_generation_budget_reset",
        "schedule": crontab(hour=16, minute=0),
        "options": {"queue": "cleanup"},
    },
}

celery.conf.timezone = "UTC"
celery.conf.task_serializer = "json"
celery.conf.result_serializer = "json"
celery.conf.accept_content = ["json"]
celery.conf.task_track_started = True
celery.conf.task_acks_late = True
celery.conf.worker_prefetch_multiplier = 1
celery.conf.task_soft_time_limit = 300
celery.conf.task_time_limit = 360
celery.conf.task_routes = {
    "app.tasks.ai_tasks.*": {"queue": "ai"},
    "app.tasks.export_tasks.*": {"queue": "exports"},
    "app.tasks.cleanup_tasks.*": {"queue": "cleanup"},
}

_task_start_times: dict = {}


@task_prerun.connect
def on_task_prerun(task_id, task, *args, **kwargs):
    """Record task start time for duration tracking."""
    _task_start_times[task_id] = time.monotonic()


@task_success.connect
def on_task_success(sender, result, **kwargs):
    """Record task success metrics."""
    task_id = sender.request.id if hasattr(sender, "request") else "unknown"
    start_time = _task_start_times.pop(task_id, None)
    duration = time.monotonic() - start_time if start_time else 0.0
    try:
        from app.utils.metrics import record_task_duration
        record_task_duration(sender.name, duration, "success")
    except Exception:
        pass


@task_failure.connect
def on_task_failure(sender, task_id, exception, *args, **kwargs):
    """Record task failure metrics and capture to Sentry."""
    _task_start_times.pop(task_id, None)
    try:
        from app.utils.metrics import celery_tasks_total
        celery_tasks_total.labels(task_name=sender.name, status="failure").inc()
    except Exception:
        pass
    try:
        import sentry_sdk
        sentry_sdk.capture_exception(exception)
    except Exception:
        pass


@task_retry.connect
def on_task_retry(sender, *args, **kwargs):
    """Record task retry metrics."""
    try:
        from app.utils.metrics import celery_tasks_total
        celery_tasks_total.labels(task_name=sender.name, status="retry").inc()
    except Exception:
        pass
