"""Cleanup Celery tasks for DOMIQ platform."""

import structlog

logger = structlog.get_logger(__name__)


def _build_tasks():
    from app.extensions import celery

    @celery.task(name="app.tasks.cleanup_tasks.cleanup_unconfirmed_uploads", queue="cleanup")
    def cleanup_unconfirmed_uploads() -> dict:
        """Clean up unconfirmed file uploads older than 24 hours.

        Returns:
            Dict with cleanup statistics.
        """
        from app.services.upload_service import UploadService
        from app.utils.metrics import celery_tasks_total

        try:
            result = UploadService().perform_cleanup_unconfirmed(cutoff_hours=24)
            logger.info("Unconfirmed upload cleanup task completed", **result)
            try:
                celery_tasks_total.labels(task_name="cleanup_unconfirmed_uploads", status="success").inc()
            except Exception:
                pass
            return result
        except Exception as exc:
            logger.error("Cleanup unconfirmed uploads task failed", error=str(exc))
            try:
                celery_tasks_total.labels(task_name="cleanup_unconfirmed_uploads", status="failure").inc()
            except Exception:
                pass
            return {"error": str(exc)}

    @celery.task(name="app.tasks.cleanup_tasks.archive_closed_project_files", queue="cleanup")
    def archive_closed_project_files() -> dict:
        """Archive or delete files for closed projects based on age.

        Returns:
            Dict with archive/delete statistics.
        """
        from datetime import datetime, timedelta
        from app.extensions import db
        from app.models.project import Project, ProjectStatus
        from app.models.upload import Upload
        from app.repositories.upload_repository import UploadRepository
        from app.services.storage import get_storage_provider

        archived_projects = 0
        archived_files = 0
        deleted_projects = 0
        deleted_files = 0
        errors = 0

        now = datetime.utcnow()
        archive_threshold = now - timedelta(days=365)
        deletion_threshold = now - timedelta(days=1095)

        try:
            archive_candidates = Project.query.filter(
                Project.status == ProjectStatus.closed.value,
                Project.updated_at < archive_threshold,
                Project.updated_at >= deletion_threshold,
            ).all()

            for project in archive_candidates:
                rooms = project.rooms.all()
                for room in rooms:
                    uploads = UploadRepository().list_for_room(room.id, confirmed_only=True)
                    for upload in uploads:
                        try:
                            provider = get_storage_provider()
                            if not upload.file_key.startswith("archive/"):
                                new_key = f"archive/{upload.file_key}"
                                old_bytes = provider.read_first_bytes(upload.file_key, 99999999)
                                if old_bytes:
                                    provider.upload_bytes(new_key, old_bytes, upload.mime_type)
                                    provider.delete(upload.file_key)
                                    upload.file_key = new_key
                                    upload.storage_path = new_key
                                    db.session.flush()
                                    archived_files += 1
                                    logger.info("File archived", file_key=new_key)
                        except Exception as exc:
                            logger.error("Failed to archive file", file_key=upload.file_key, error=str(exc))
                            errors += 1
                archived_projects += 1

            deletion_candidates = Project.query.filter(
                Project.status == ProjectStatus.closed.value,
                Project.updated_at < deletion_threshold,
            ).all()

            for project in deletion_candidates:
                rooms = project.rooms.all()
                for room in rooms:
                    uploads = UploadRepository().list_for_room(room.id, confirmed_only=False)
                    for upload in uploads:
                        try:
                            provider = get_storage_provider()
                            provider.delete(upload.file_key)
                            db.session.delete(upload)
                            db.session.flush()
                            deleted_files += 1
                        except Exception as exc:
                            logger.error("Failed to delete file", file_key=upload.file_key, error=str(exc))
                            errors += 1
                deleted_projects += 1

            db.session.commit()
        except Exception as exc:
            logger.error("Archive closed project files task failed", error=str(exc))
            try:
                db.session.rollback()
            except Exception:
                pass

        result = {
            "archived_projects": archived_projects,
            "archived_files": archived_files,
            "deleted_projects": deleted_projects,
            "deleted_files": deleted_files,
            "errors": errors,
        }
        logger.info("Archive closed project files task completed", **result)
        return result

    @celery.task(name="app.tasks.cleanup_tasks.refresh_pricing_cache", queue="cleanup")
    def refresh_pricing_cache() -> dict:
        """Pre-warm the pricing cache for all tier and room type combinations.

        Returns:
            Dict with cache warming statistics.
        """
        from app.services.catalogue_service import CatalogueService

        try:
            service = CatalogueService()
            service.invalidate_tiers_cache()
            service.get_package_tiers()
            result = service.warm_pricing_cache()
            logger.info("Pricing cache refresh complete", **result)
            return result
        except Exception as exc:
            logger.error("Refresh pricing cache task failed", error=str(exc))
            return {"error": str(exc)}

    @celery.task(name="app.tasks.cleanup_tasks.daily_generation_budget_reset", queue="cleanup")
    def daily_generation_budget_reset() -> dict:
        """Log daily AI generation budget reset.

        Returns:
            Dict with reset statistics.
        """
        from datetime import datetime
        import pytz
        from app.extensions import redis_client

        sgt = pytz.timezone("Asia/Singapore")
        today_str = datetime.now(sgt).strftime("%Y-%m-%d")

        logger.info("Daily AI generation budget reset triggered", date=today_str)

        try:
            active_keys = sum(1 for _ in redis_client.scan_iter("ai:daily_cap:*"))
            logger.info("Active daily cap keys", count=active_keys, date=today_str)
            return {"reset_date": today_str, "active_cap_keys": active_keys}
        except Exception as exc:
            logger.error("Daily generation budget reset failed", error=str(exc))
            return {"reset_date": today_str, "error": str(exc)}

    return (
        cleanup_unconfirmed_uploads,
        archive_closed_project_files,
        refresh_pricing_cache,
        daily_generation_budget_reset,
    )


from app.tasks import lazy_tasks_from_builder

(
    cleanup_unconfirmed_uploads,
    archive_closed_project_files,
    refresh_pricing_cache,
    daily_generation_budget_reset,
) = lazy_tasks_from_builder(_build_tasks, 4)
