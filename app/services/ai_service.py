"""AI service for DOMIQ platform."""

import hashlib
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

import structlog
from flask import current_app

from app.exceptions import NotFoundError, RateLimitError, ValidationError
from app.extensions import db, redis_client
from app.repositories.ai_repository import AIRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.room_repository import RoomRepository
from app.services.ai_providers import get_ai_provider
from app.services.storage import get_storage_provider

logger = structlog.get_logger(__name__)

_ai_repo = AIRepository()
_room_repo = RoomRepository()
_project_repo = ProjectRepository()


class AIService:
    """Service handling AI image generation for rooms."""

    CACHE_TTL = 7 * 24 * 3600

    def _compute_style_set_hash(self, styles: List[str]) -> str:
        """Compute a deterministic hash for a style set.

        Args:
            styles: List of style strings.

        Returns:
            SHA-256 hex digest of the sorted, joined styles.
        """
        sorted_styles = sorted(styles)
        joined = "|".join(sorted_styles)
        return hashlib.sha256(joined.encode("utf-8")).hexdigest()

    def _check_and_increment_daily_cap(self, user_id: str) -> None:
        """Check and increment the daily generation cap for a user.

        Args:
            user_id: The user's ID.

        Raises:
            RateLimitError: If daily cap is reached.
        """
        today_str = datetime.utcnow().strftime("%Y-%m-%d")
        cap_key = f"ai:daily_cap:{user_id}:{today_str}"
        limit = int(current_app.config.get("AI_DAILY_GENERATION_LIMIT_PER_USER", 5))
        current = redis_client.get(cap_key)
        count = int(current) if current else 0
        if count >= limit:
            raise RateLimitError(
                f"Daily AI generation limit of {limit} images reached. Resets at midnight SGT."
            )
        redis_client.incr(cap_key)
        redis_client.expire(cap_key, 86400)

    def _get_cached_output(self, room_id: str, style_set_hash: str) -> Optional[str]:
        """Check Redis cache for an existing AI output.

        Args:
            room_id: The room's ID.
            style_set_hash: The style set hash.

        Returns:
            The cached ai_output_id or None.
        """
        cache_key = f"ai:output:{room_id}:{style_set_hash}"
        return redis_client.get(cache_key)

    def _set_output_cache(self, room_id: str, style_set_hash: str, ai_output_id: str) -> None:
        """Store AI output ID in Redis cache.

        Args:
            room_id: The room's ID.
            style_set_hash: The style set hash.
            ai_output_id: The AI output ID to cache.
        """
        cache_key = f"ai:output:{room_id}:{style_set_hash}"
        redis_client.set(cache_key, ai_output_id, ex=self.CACHE_TTL)

    def request_generation(self, room_id: str, user_id: str, is_admin: bool = False) -> dict:
        """Request AI image generation for a room.

        Args:
            room_id: The room's ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            Dict with ai_output_id, task_id, status, and message.

        Raises:
            NotFoundError: If room not found.
            ValidationError: If no styles selected.
            RateLimitError: If daily cap exceeded.
        """
        from app.domiq_config.prompt_templates import PROMPT_TEMPLATE_VERSION, build_prompt

        room = _room_repo.get_by_id(room_id)
        if not room:
            raise NotFoundError("Room not found.")

        if not is_admin:
            project = _project_repo.get_by_id_for_user(room.project_id, user_id)
            if not project:
                raise NotFoundError("Room not found.")

        styles = room.get_styles()
        if not styles:
            raise ValidationError(
                "Room must have at least one design style selected before generating AI inspiration images."
            )

        self._check_and_increment_daily_cap(user_id)

        style_set_hash = self._compute_style_set_hash(styles)
        cached_id = self._get_cached_output(room_id, style_set_hash)
        if cached_id:
            cached_output = _ai_repo.get_by_id(cached_id)
            if cached_output and cached_output.is_completed:
                today_str = datetime.utcnow().strftime("%Y-%m-%d")
                cap_key = f"ai:daily_cap:{user_id}:{today_str}"
                redis_client.decr(cap_key)
                return {
                    "ai_output_id": cached_output.id,
                    "task_id": cached_output.celery_task_id,
                    "status": cached_output.status,
                    "message": "Returning cached result.",
                    "cached": True,
                }

        prompt_text = build_prompt(room.room_type, styles)
        provider = get_ai_provider()
        provider_name = provider.get_provider_name()
        model_version = provider.get_model_version()
        prompt_metadata = {
            "room_type": room.room_type,
            "styles": styles,
            "template_version": PROMPT_TEMPLATE_VERSION,
            "provider": provider_name,
        }

        try:
            ai_output = _ai_repo.create(
                room_id=room_id,
                prompt_text=prompt_text,
                prompt_metadata=prompt_metadata,
                provider=provider_name,
                model_version=model_version,
                style_set_hash=style_set_hash,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        try:
            from app.tasks.ai_tasks import generate_ai_image
            task = generate_ai_image.apply_async(args=[ai_output.id], queue="ai")
            _ai_repo.update_celery_task_id(ai_output, task.id)
            db.session.commit()
        except Exception as exc:
            logger.warning("Failed to enqueue AI task", error=str(exc))

        logger.info(
            "AI generation requested",
            ai_output_id=ai_output.id,
            room_id=room_id,
            user_id=user_id,
            provider=provider_name,
            style_set_hash=style_set_hash,
        )
        return {
            "ai_output_id": ai_output.id,
            "task_id": ai_output.celery_task_id,
            "status": ai_output.status,
            "message": "AI image generation has been queued. Poll the status endpoint for updates.",
            "cached": False,
        }

    def get_generation_status(
        self, room_id: str, task_id: str, user_id: str, is_admin: bool = False
    ) -> dict:
        """Get the status of an AI generation task.

        Args:
            room_id: The room's ID.
            task_id: The Celery task ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            Dict with status and signed_url if completed.

        Raises:
            NotFoundError: If task not found.
        """
        room = _room_repo.get_by_id(room_id)
        if not room:
            raise NotFoundError("Room not found.")

        if not is_admin:
            project = _project_repo.get_by_id_for_user(room.project_id, user_id)
            if not project:
                raise NotFoundError("Room not found.")

        ai_output = _ai_repo.get_by_celery_task_id(task_id)
        if not ai_output or ai_output.room_id != room_id:
            raise NotFoundError("AI generation job not found.")

        result = ai_output.to_dict()
        if ai_output.is_completed and ai_output.output_image_key:
            try:
                provider = get_storage_provider()
                result["signed_url"] = provider.get_signed_read_url(
                    ai_output.output_image_key, 86400
                )
            except Exception:
                result["signed_url"] = None
        else:
            result["signed_url"] = None

        return result

    def list_outputs(self, room_id: str, user_id: str, is_admin: bool = False) -> List[dict]:
        """List all AI outputs for a room.

        Args:
            room_id: The room's ID.
            user_id: The requesting user's ID.
            is_admin: If True, skip ownership check.

        Returns:
            List of AI output dicts with signed URLs.

        Raises:
            NotFoundError: If room not found.
        """
        room = _room_repo.get_by_id(room_id)
        if not room:
            raise NotFoundError("Room not found.")

        if not is_admin:
            project = _project_repo.get_by_id_for_user(room.project_id, user_id)
            if not project:
                raise NotFoundError("Room not found.")

        outputs = _ai_repo.list_for_room(room_id)
        results = []
        provider = get_storage_provider()
        for output in outputs:
            d = output.to_dict()
            if output.is_completed and output.output_image_key:
                try:
                    d["signed_url"] = provider.get_signed_read_url(output.output_image_key, 86400)
                except Exception:
                    d["signed_url"] = None
            else:
                d["signed_url"] = None
            results.append(d)
        return results

    def select_fallback(self, room_type: str, styles: List[str]) -> str:
        """Get the fallback image key for a room type and styles.

        Args:
            room_type: The room type string.
            styles: List of style strings.

        Returns:
            The fallback storage key.
        """
        from app.config.fallback_images import get_fallback_key
        return get_fallback_key(room_type, styles)

    def get_user_daily_usage(self, user_id: str) -> dict:
        """Get the current day AI usage stats for a user.

        Args:
            user_id: The user's ID.

        Returns:
            Dict with used, limit, remaining, and resets_at.
        """
        today_str = datetime.utcnow().strftime("%Y-%m-%d")
        cap_key = f"ai:daily_cap:{user_id}:{today_str}"
        current = redis_client.get(cap_key)
        used = int(current) if current else 0
        limit = int(current_app.config.get("AI_DAILY_GENERATION_LIMIT_PER_USER", 5))
        return {
            "used": used,
            "limit": limit,
            "remaining": max(0, limit - used),
            "resets_at": "midnight SGT",
        }
