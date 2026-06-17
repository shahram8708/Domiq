"""AI generation Celery tasks for DOMIQ platform."""

from decimal import Decimal

import structlog

logger = structlog.get_logger(__name__)


def _get_celery():
    from app.extensions import celery
    return celery


def get_generate_ai_image_task():
    """Build and return the generate_ai_image Celery task."""
    from app.extensions import celery

    @celery.task(bind=True, max_retries=3, name="app.tasks.ai_tasks.generate_ai_image", queue="ai")
    def generate_ai_image(self, ai_output_id: str) -> dict:
        """Generate an AI image for a room.

        Args:
            ai_output_id: The AIOutput record's ID.

        Returns:
            Dict with status and result information.
        """
        from app.domiq_config.fallback_images import get_fallback_key
        from app.domiq_config.prompt_templates import NEGATIVE_PROMPT
        from app.exceptions import AIProviderClientError, AIProviderServerError
        from app.models.ai_output import AIStatus
        from app.repositories.ai_repository import AIRepository
        from app.services.ai_providers import get_ai_provider
        from app.services.ai_service import AIService
        from app.services.storage import get_storage_provider
        from app.utils.metrics import ai_generation_cost_sgd_total, ai_generation_total

        ai_repo = AIRepository()
        ai_output = ai_repo.get_by_id(ai_output_id)
        if not ai_output:
            logger.error("AIOutput record not found", ai_output_id=ai_output_id)
            return {"status": "error", "message": "AIOutput record not found"}

        if ai_output.status in (AIStatus.completed.value, AIStatus.failed.value):
            logger.info("Task already terminal, skipping", ai_output_id=ai_output_id, status=ai_output.status)
            return {"status": ai_output.status}

        from app.extensions import db
        try:
            ai_repo.update_status(ai_output, AIStatus.processing.value)
            db.session.commit()
        except Exception:
            db.session.rollback()

        provider = get_ai_provider()
        provider_name = provider.get_provider_name()
        params = {
            "size": "1024x1024",
            "quality": "standard",
            "negative_prompt": NEGATIVE_PROMPT,
        }

        metadata = ai_output.prompt_metadata or {}
        room_type = metadata.get("room_type", "kitchen")
        styles = metadata.get("styles", [])

        def use_fallback(reason: str) -> dict:
            fallback_key = get_fallback_key(room_type, styles)
            try:
                ai_repo.mark_completed(ai_output, fallback_key, Decimal("0.000000"), is_fallback=True)
                db.session.commit()
            except Exception:
                db.session.rollback()
            style_hash = ai_output.style_set_hash
            if style_hash:
                try:
                    AIService()._set_output_cache(ai_output.room_id, style_hash, ai_output_id)
                except Exception:
                    pass
            try:
                ai_generation_total.labels(provider=provider_name, status="fallback").inc()
            except Exception:
                pass
            return {"status": "completed", "is_fallback": True, "reason": reason}

        try:
            image_bytes = provider.generate(ai_output.prompt_text, params)
        except AIProviderClientError as exc:
            logger.warning("AI generation client error (no retry)", ai_output_id=ai_output_id, provider=provider_name, error=str(exc))
            return use_fallback("client_error")
        except AIProviderServerError as exc:
            logger.warning("AI generation server error", ai_output_id=ai_output_id, provider=provider_name, error=str(exc), retry=self.request.retries, max_retries=self.max_retries)
            if self.request.retries < self.max_retries:
                countdown = 60 * (2 ** self.request.retries)
                raise self.retry(exc=exc, countdown=countdown)
            logger.error("AI generation failed after all retries, using fallback", ai_output_id=ai_output_id)
            return use_fallback("server_error_exhausted")
        except Exception as exc:
            logger.error("Unexpected AI generation error", ai_output_id=ai_output_id, error=str(exc))
            if self.request.retries < self.max_retries:
                countdown = 60 * (2 ** self.request.retries)
                raise self.retry(exc=exc, countdown=countdown)
            return use_fallback("unexpected_error")

        output_image_key = f"ai-outputs/{ai_output.room_id}/{ai_output_id}.jpg"
        storage_provider = get_storage_provider()
        try:
            storage_provider.upload_bytes(output_image_key, image_bytes, "image/jpeg")
        except Exception as exc:
            server_err = AIProviderServerError(f"Failed to store generated image: {exc}")
            if self.request.retries < self.max_retries:
                countdown = 60 * (2 ** self.request.retries)
                raise self.retry(exc=server_err, countdown=countdown)
            return use_fallback("storage_error")

        cost = provider.calculate_actual_cost_sgd({"model": provider.get_model_version()})
        try:
            ai_repo.mark_completed(ai_output, output_image_key, cost, is_fallback=False)
            db.session.commit()
        except Exception:
            db.session.rollback()

        style_hash = ai_output.style_set_hash
        if style_hash:
            try:
                AIService()._set_output_cache(ai_output.room_id, style_hash, ai_output_id)
            except Exception:
                pass

        try:
            ai_generation_total.labels(provider=provider_name, status="success").inc()
            ai_generation_cost_sgd_total.labels(provider=provider_name).inc(float(cost))
        except Exception:
            pass

        logger.info("AI image generated successfully", ai_output_id=ai_output_id, provider=provider_name, cost=str(cost), output_image_key=output_image_key)
        return {"status": "completed", "is_fallback": False, "ai_output_id": ai_output_id, "cost_sgd": str(cost)}

    return generate_ai_image


from app.tasks import LazyTask

if _get_celery() is not None:
    generate_ai_image = get_generate_ai_image_task()
else:
    generate_ai_image = LazyTask(get_generate_ai_image_task)
