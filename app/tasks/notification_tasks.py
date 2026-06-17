"""Notification Celery tasks for DOMIQ platform."""

import structlog

logger = structlog.get_logger(__name__)


def _get_celery():
    from app.extensions import celery
    return celery


def _build_tasks():
    from app.extensions import celery
    import os
    logger.debug("notification_tasks._build_tasks called", pid=os.getpid(), has_celery=bool(celery))

    @celery.task(bind=True, max_retries=2, default_retry_delay=30, name="app.tasks.notification_tasks.send_verification_email", queue="default")
    def send_verification_email(self, user_id: str, token: str) -> None:
        """Send email verification link to a user.

        Args:
            user_id: The user's ID.
            token: The raw verification token.
        """
        from flask import current_app
        from flask_mail import Message
        from app.extensions import mail
        from app.repositories.user_repository import UserRepository

        try:
            user = UserRepository().get_by_id_any_status(user_id)
            if not user:
                logger.warning("User not found for verification email", user_id=user_id)
                return

            frontend_url = current_app.config.get("FRONTEND_BASE_URL", "http://localhost:3000")
            verify_url = f"{frontend_url}/auth/verify-email?user_id={user_id}&token={token}"

            msg = Message(
                subject="Verify your DOMIQ account",
                recipients=[user.email],
                html=f"""
                <html><body>
                <h2>Hello {user.full_name},</h2>
                <p>Thank you for registering with <strong>DOMIQ</strong> — Singapore's renovation platform.</p>
                <p>Please verify your email address by clicking the button below:</p>
                <p><a href="{verify_url}" style="background:#1B2B4B;color:white;padding:12px 24px;text-decoration:none;border-radius:4px;">Verify Email Address</a></p>
                <p>If the button doesn't work, copy this link: {verify_url}</p>
                <p>This link expires in 24 hours.</p>
                <p>The DOMIQ Team</p>
                </body></html>
                """,
            )
            mail.send(msg)
            logger.info("Verification email sent", user_id=user_id)
        except Exception as exc:
            logger.warning("Failed to send verification email", user_id=user_id, error=str(exc), retry=self.request.retries)
            raise self.retry(exc=exc)

    @celery.task(bind=True, max_retries=2, default_retry_delay=30, name="app.tasks.notification_tasks.send_password_reset_email", queue="default")
    def send_password_reset_email(self, user_id: str, token: str) -> None:
        """Send password reset link to a user.

        Args:
            user_id: The user's ID.
            token: The raw reset token.
        """
        from flask import current_app
        from flask_mail import Message
        from app.extensions import mail
        from app.repositories.user_repository import UserRepository

        try:
            user = UserRepository().get_by_id_any_status(user_id)
            if not user:
                logger.warning("User not found for password reset email", user_id=user_id)
                return

            frontend_url = current_app.config.get("FRONTEND_BASE_URL", "http://localhost:3000")
            reset_url = f"{frontend_url}/auth/reset-password?user_id={user_id}&token={token}"

            msg = Message(
                subject="Reset your DOMIQ password",
                recipients=[user.email],
                html=f"""
                <html><body>
                <h2>Hello {user.full_name},</h2>
                <p>We received a request to reset your <strong>DOMIQ</strong> account password.</p>
                <p><a href="{reset_url}" style="background:#1B2B4B;color:white;padding:12px 24px;text-decoration:none;border-radius:4px;">Reset Password</a></p>
                <p>If the button doesn't work, copy this link: {reset_url}</p>
                <p>This link expires in 1 hour. If you did not request this, please ignore this email.</p>
                <p>The DOMIQ Team</p>
                </body></html>
                """,
            )
            mail.send(msg)
            logger.info("Password reset email sent", user_id=user_id)
        except Exception as exc:
            logger.warning("Failed to send password reset email", user_id=user_id, error=str(exc))
            raise self.retry(exc=exc)

    @celery.task(bind=True, max_retries=1, default_retry_delay=30, name="app.tasks.notification_tasks.send_account_locked_email", queue="default")
    def send_account_locked_email(self, user_id: str) -> None:
        """Send security alert for account lockout.

        Args:
            user_id: The user's ID.
        """
        from datetime import datetime
        from flask_mail import Message
        from app.extensions import mail
        from app.repositories.user_repository import UserRepository

        try:
            user = UserRepository().get_by_id_any_status(user_id)
            if not user:
                return

            msg = Message(
                subject="DOMIQ Account Security Alert",
                recipients=[user.email],
                html=f"""
                <html><body>
                <h2>Hello {user.full_name},</h2>
                <p>Your <strong>DOMIQ</strong> account was temporarily locked at {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')} due to multiple failed login attempts.</p>
                <p>The lock will automatically clear after 15 minutes.</p>
                <p>If this was you, no action is required. If you did not attempt to log in, please contact support.</p>
                <p>The DOMIQ Team</p>
                </body></html>
                """,
            )
            mail.send(msg)
        except Exception as exc:
            logger.warning("Failed to send account locked email", user_id=user_id, error=str(exc))

    @celery.task(bind=True, max_retries=2, default_retry_delay=30, name="app.tasks.notification_tasks.send_project_status_update_email", queue="default")
    def send_project_status_update_email(self, user_id: str, project_id: str, new_status: str) -> None:
        """Send project status update notification.

        Args:
            user_id: The user's ID.
            project_id: The project's ID.
            new_status: The new project status.
        """
        logger.info("Project status update email task queued", user_id=user_id, project_id=project_id, new_status=new_status)

    @celery.task(bind=True, max_retries=1, default_retry_delay=30, name="app.tasks.notification_tasks.notify_admin_new_quotation", queue="default")
    def notify_admin_new_quotation(self, quotation_id: str) -> None:
        """Send new quotation notification to all admin users.

        Args:
            quotation_id: The quotation's ID.
        """
        from flask import current_app
        from flask_mail import Message
        from app.extensions import mail
        from app.repositories.quotation_repository import QuotationRepository
        from app.repositories.user_repository import UserRepository

        try:
            quotation = QuotationRepository().get_by_id(quotation_id)
            if not quotation:
                logger.warning("Quotation not found for admin notification", quotation_id=quotation_id)
                return

            admins = UserRepository().get_all_admins()
            admin_url = current_app.config.get("ADMIN_DASHBOARD_URL", "http://localhost:3000/admin")
            review_url = f"{admin_url}/quotations/{quotation_id}"

            for admin in admins:
                try:
                    project = quotation.project
                    tier = quotation.package_tier
                    msg = Message(
                        subject=f"[DOMIQ] New Quotation Ready for Review — {project.name if project else 'Unknown'}",
                        recipients=[admin.email],
                        html=f"""
                        <html><body>
                        <h2>New Quotation Ready for Review</h2>
                        <p>A new quotation requires your review:</p>
                        <ul>
                        <li><strong>Homeowner:</strong> {project.user.full_name if project and project.user else 'N/A'}</li>
                        <li><strong>Project:</strong> {project.name if project else 'N/A'}</li>
                        <li><strong>Package:</strong> {tier.name if tier else 'N/A'}</li>
                        <li><strong>Rooms:</strong> {len(quotation.items) // 4} rooms</li>
                        <li><strong>Total:</strong> SGD {float(quotation.grand_total):,.2f}</li>
                        </ul>
                        <p><a href="{review_url}">Review Quotation</a></p>
                        </body></html>
                        """,
                    )
                    mail.send(msg)
                except Exception as exc:
                    logger.warning("Failed to send admin notification to one admin", admin_email=admin.email, error=str(exc))
        except Exception as exc:
            logger.warning("Failed to send admin new quotation notifications", quotation_id=quotation_id, error=str(exc))
            raise self.retry(exc=exc)

    @celery.task(bind=True, max_retries=2, default_retry_delay=30, name="app.tasks.notification_tasks.send_quotation_ready_email", queue="default")
    def send_quotation_ready_email(self, user_id: str, quotation_id: str) -> None:
        """Send quotation ready notification to the homeowner.

        Args:
            user_id: The user's ID.
            quotation_id: The quotation's ID.
        """
        from flask import current_app
        from flask_mail import Message
        from app.extensions import mail
        from app.repositories.quotation_repository import QuotationRepository
        from app.repositories.user_repository import UserRepository

        try:
            user = UserRepository().get_by_id_any_status(user_id)
            if not user:
                return
            quotation = QuotationRepository().get_by_id(quotation_id)
            if not quotation:
                return

            frontend_url = current_app.config.get("FRONTEND_BASE_URL", "http://localhost:3000")
            view_url = f"{frontend_url}/quotations/{quotation_id}"
            project = quotation.project
            tier = quotation.package_tier

            msg = Message(
                subject=f"Your DOMIQ Renovation Quotation is Ready — {project.name if project else 'Your Project'}",
                recipients=[user.email],
                html=f"""
                <html><body>
                <h2>Hello {user.full_name},</h2>
                <p>Great news! Your renovation quotation has been reviewed and finalised.</p>
                <ul>
                <li><strong>Project:</strong> {project.name if project else 'N/A'}</li>
                <li><strong>Package:</strong> {tier.name if tier else 'N/A'}</li>
                <li><strong>Total:</strong> SGD {float(quotation.grand_total):,.2f}</li>
                <li><strong>Finalised:</strong> {quotation.finalised_at.strftime('%d %B %Y') if quotation.finalised_at else 'N/A'}</li>
                </ul>
                <p>Your quotation has been reviewed and finalised by our team. Download your PDF quotation from your DOMIQ dashboard.</p>
                <p><a href="{view_url}" style="background:#1B2B4B;color:white;padding:12px 24px;text-decoration:none;border-radius:4px;">View Quotation</a></p>
                <p>The DOMIQ Team</p>
                </body></html>
                """,
            )
            mail.send(msg)
            logger.info("Quotation ready email sent", user_id=user_id, quotation_id=quotation_id)
        except Exception as exc:
            logger.warning("Failed to send quotation ready email", user_id=user_id, quotation_id=quotation_id, error=str(exc))
            raise self.retry(exc=exc)

    return (
        send_verification_email,
        send_password_reset_email,
        send_account_locked_email,
        send_project_status_update_email,
        notify_admin_new_quotation,
        send_quotation_ready_email,
    )


from app.tasks import lazy_tasks_from_builder

(
    send_verification_email,
    send_password_reset_email,
    send_account_locked_email,
    send_project_status_update_email,
    notify_admin_new_quotation,
    send_quotation_ready_email,
) = lazy_tasks_from_builder(_build_tasks, 6)
