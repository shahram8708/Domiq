"""AI output repository for DOMIQ platform."""

from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func

from app.extensions import db
from app.models.ai_output import AIOutput, AIStatus
from app.models.project import Project
from app.models.room import Room


class AIRepository:
    """Repository for AIOutput database operations."""

    def create(
        self,
        room_id: str,
        prompt_text: str,
        prompt_metadata: dict,
        provider: str,
        model_version: str,
        style_set_hash: str,
    ) -> AIOutput:
        """Create and flush a new AIOutput record.

        Args:
            room_id: The associated room's ID.
            prompt_text: The full prompt string.
            prompt_metadata: Structured metadata about the prompt.
            provider: The AI provider name.
            model_version: The specific model version.
            style_set_hash: Hash of the style set used.

        Returns:
            The created AIOutput instance.
        """
        output = AIOutput(
            room_id=room_id,
            prompt_text=prompt_text,
            prompt_metadata=prompt_metadata,
            provider=provider,
            model_version=model_version,
            style_set_hash=style_set_hash,
            status=AIStatus.pending.value,
            is_fallback=False,
            is_flagged=False,
        )
        db.session.add(output)
        db.session.flush()
        return output

    def get_by_id(self, ai_output_id: str) -> Optional[AIOutput]:
        """Get an AIOutput by ID.

        Args:
            ai_output_id: The AIOutput's ID.

        Returns:
            The AIOutput instance or None.
        """
        return AIOutput.query.filter_by(id=ai_output_id).first()

    def get_by_celery_task_id(self, task_id: str) -> Optional[AIOutput]:
        """Get an AIOutput by Celery task ID.

        Args:
            task_id: The Celery task ID.

        Returns:
            The AIOutput instance or None.
        """
        return AIOutput.query.filter_by(celery_task_id=task_id).first()

    def list_for_room(self, room_id: str) -> List[AIOutput]:
        """List all AIOutputs for a room ordered by creation time descending.

        Args:
            room_id: The room's ID.

        Returns:
            List of AIOutput instances.
        """
        return AIOutput.query.filter_by(room_id=room_id).order_by(AIOutput.created_at.desc()).all()

    def update_celery_task_id(self, ai_output: AIOutput, task_id: str) -> AIOutput:
        """Set the Celery task ID on an AIOutput.

        Args:
            ai_output: The AIOutput instance.
            task_id: The Celery task ID string.

        Returns:
            The updated AIOutput instance.
        """
        ai_output.celery_task_id = task_id
        ai_output.updated_at = datetime.utcnow()
        db.session.flush()
        return ai_output

    def update_status(self, ai_output: AIOutput, new_status: str) -> AIOutput:
        """Update the status of an AIOutput.

        Args:
            ai_output: The AIOutput instance.
            new_status: The new status string.

        Returns:
            The updated AIOutput instance.
        """
        ai_output.status = new_status
        ai_output.updated_at = datetime.utcnow()
        db.session.flush()
        return ai_output

    def mark_completed(
        self,
        ai_output: AIOutput,
        output_image_key: str,
        generation_cost: Decimal,
        is_fallback: bool = False,
    ) -> AIOutput:
        """Mark an AIOutput as completed with its result data.

        Args:
            ai_output: The AIOutput instance.
            output_image_key: The storage key of the generated image.
            generation_cost: The cost of generation in SGD.
            is_fallback: True if a fallback image was used.

        Returns:
            The updated AIOutput instance.
        """
        ai_output.status = AIStatus.completed.value
        ai_output.output_image_key = output_image_key
        ai_output.generation_cost = generation_cost
        ai_output.is_fallback = is_fallback
        ai_output.updated_at = datetime.utcnow()
        db.session.flush()
        return ai_output

    def mark_failed(self, ai_output: AIOutput, error_message: str) -> AIOutput:
        """Mark an AIOutput as failed.

        Args:
            ai_output: The AIOutput instance.
            error_message: The error message from the provider.

        Returns:
            The updated AIOutput instance.
        """
        ai_output.status = AIStatus.failed.value
        ai_output.error_message = error_message
        ai_output.updated_at = datetime.utcnow()
        db.session.flush()
        return ai_output

    def update_flagged(self, ai_output: AIOutput, is_flagged: bool) -> AIOutput:
        """Update the flagged status of an AIOutput.

        Args:
            ai_output: The AIOutput instance.
            is_flagged: The new flagged status.

        Returns:
            The updated AIOutput instance.
        """
        ai_output.is_flagged = is_flagged
        ai_output.updated_at = datetime.utcnow()
        db.session.flush()
        return ai_output

    def get_total_cost_for_user(self, user_id: str, start_date: date, end_date: date) -> Decimal:
        """Get total AI generation cost for a user in a date range.

        Args:
            user_id: The user's ID.
            start_date: Start of the date range.
            end_date: End of the date range.

        Returns:
            Total generation cost as Decimal.
        """
        result = (
            db.session.query(func.sum(AIOutput.generation_cost))
            .join(Room, AIOutput.room_id == Room.id)
            .join(Project, Room.project_id == Project.id)
            .filter(
                Project.user_id == user_id,
                AIOutput.status == AIStatus.completed.value,
                AIOutput.is_fallback.is_(False),
                AIOutput.created_at >= datetime.combine(start_date, datetime.min.time()),
                AIOutput.created_at <= datetime.combine(end_date, datetime.max.time()),
            )
            .scalar()
        )
        return result or Decimal("0.000000")

    def get_total_cost_all_providers(
        self, start_date: date, end_date: date
    ) -> Dict[str, Decimal]:
        """Get total AI generation cost grouped by provider.

        Args:
            start_date: Start of the date range.
            end_date: End of the date range.

        Returns:
            Dict mapping provider name to total cost.
        """
        results = (
            db.session.query(AIOutput.provider, func.sum(AIOutput.generation_cost))
            .filter(
                AIOutput.status == AIStatus.completed.value,
                AIOutput.created_at >= datetime.combine(start_date, datetime.min.time()),
                AIOutput.created_at <= datetime.combine(end_date, datetime.max.time()),
            )
            .group_by(AIOutput.provider)
            .all()
        )
        return {provider: (cost or Decimal("0.000000")) for provider, cost in results}

    def count_completed_for_room(self, room_id: str) -> int:
        """Count completed AI outputs for a room.

        Args:
            room_id: The room's ID.

        Returns:
            Count of completed outputs.
        """
        return AIOutput.query.filter_by(room_id=room_id, status=AIStatus.completed.value).count()

    def list_all_admin(
        self,
        is_flagged: Optional[bool],
        status: Optional[str],
        provider: Optional[str],
        room_type: Optional[str],
        page: int,
        per_page: int,
    ) -> Tuple[List[AIOutput], int]:
        """List all AI outputs for admin review with filters.

        Args:
            is_flagged: Optional flagged status filter.
            status: Optional status filter.
            provider: Optional provider filter.
            room_type: Optional room type filter.
            page: Page number.
            per_page: Items per page.

        Returns:
            Tuple of (outputs list, total count).
        """
        query = AIOutput.query
        if is_flagged is not None:
            query = query.filter_by(is_flagged=is_flagged)
        if status:
            query = query.filter_by(status=status)
        if provider:
            query = query.filter_by(provider=provider)
        if room_type:
            query = query.join(Room, AIOutput.room_id == Room.id).filter(
                Room.room_type == room_type
            )
        query = query.order_by(AIOutput.created_at.desc())
        total = query.count()
        outputs = query.offset((page - 1) * per_page).limit(per_page).all()
        return outputs, total
