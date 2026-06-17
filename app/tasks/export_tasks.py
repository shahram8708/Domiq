"""Export Celery tasks for DOMIQ platform."""

import structlog

logger = structlog.get_logger(__name__)


def _get_celery():
    from app.extensions import celery
    return celery


class _LazyTask:
    """Proxy for a Celery task that creates and delegates to the real task lazily.

    This allows modules to import task objects even if the Celery instance is
    not yet initialized (e.g. during certain startup paths). The real Celery
    task will be created on first use once `app.extensions.celery` is available.
    """

    def __init__(self, factory):
        self._factory = factory
        self._task = None

    def _ensure_task(self):
        if self._task is None:
            self._task = self._factory()
            if self._task is None:
                raise RuntimeError("Celery task factory did not return a task; Celery may not be initialized")
        return self._task

    def __call__(self, *args, **kwargs):
        return self._ensure_task()(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._ensure_task(), name)


def get_generate_quotation_pdf_task():
    """Build and return the generate_quotation_pdf Celery task."""
    from app.extensions import celery

    @celery.task(bind=True, max_retries=3, name="app.tasks.export_tasks.generate_quotation_pdf", queue="exports")
    def generate_quotation_pdf(self, quotation_id: str) -> dict:
        """Generate a PDF for a finalised quotation.

        Args:
            quotation_id: The quotation's ID.

        Returns:
            Dict with status and pdf_key.
        """
        from app.repositories.quotation_repository import QuotationRepository
        from app.utils.metrics import celery_tasks_total

        quotation = QuotationRepository().get_by_id(quotation_id)
        if not quotation:
            logger.error("Quotation not found for PDF generation", quotation_id=quotation_id)
            return {"status": "error", "message": "Quotation not found"}

        if quotation.pdf_key:
            logger.info("PDF already generated, skipping", quotation_id=quotation_id, pdf_key=quotation.pdf_key)
            return {"status": "already_exists", "pdf_key": quotation.pdf_key}

        if not quotation.is_finalised:
            logger.warning("Cannot generate PDF for non-finalised quotation", quotation_id=quotation_id, status=quotation.status)
            return {"status": "skipped", "reason": "quotation_not_finalised"}

        try:
            from app.services.export_service import ExportService
            pdf_key = ExportService().generate_pdf(quotation_id)

            try:
                from app.tasks.notification_tasks import send_quotation_ready_email
                if quotation.project:
                    send_quotation_ready_email.apply_async(
                        args=[quotation.project.user_id, quotation_id], queue="default"
                    )
            except Exception as exc:
                logger.warning("Failed to queue quotation ready email", error=str(exc))

            try:
                celery_tasks_total.labels(task_name="generate_quotation_pdf", status="success").inc()
            except Exception:
                pass

            logger.info("Quotation PDF generated successfully", quotation_id=quotation_id, pdf_key=pdf_key)
            return {"status": "completed", "pdf_key": pdf_key}

        except Exception as exc:
            logger.error("PDF generation failed", quotation_id=quotation_id, retry=self.request.retries, error=str(exc))
            try:
                celery_tasks_total.labels(task_name="generate_quotation_pdf", status="retry" if self.request.retries < self.max_retries else "failure").inc()
            except Exception:
                pass

            if self.request.retries < self.max_retries:
                countdown = 30 * (2 ** self.request.retries)
                raise self.retry(exc=exc, countdown=countdown)

            logger.critical("PDF generation failed after all retries", quotation_id=quotation_id)
            return {"status": "failed", "quotation_id": quotation_id}

    return generate_quotation_pdf


if _get_celery() is not None:
    generate_quotation_pdf = get_generate_quotation_pdf_task()
else:
    generate_quotation_pdf = _LazyTask(get_generate_quotation_pdf_task)
