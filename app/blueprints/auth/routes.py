"""Authentication blueprint routes for DOMIQ platform."""

from flask import Blueprint, g, jsonify, request

from app.middleware.auth_middleware import require_auth
from app.services.auth_service import AuthService
from app.utils.response_utils import error_response, success_response

auth_bp = Blueprint("auth", __name__)
_auth_service = AuthService()


@auth_bp.route("/register", methods=["POST"])
def register():
    """Register a new user account.
    ---
    tags:
      - Auth
    summary: Register new user
    description: Creates a new homeowner account and sends a verification email.
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [email, password, full_name, privacy_policy_accepted]
          properties:
            email:
              type: string
              format: email
            password:
              type: string
            full_name:
              type: string
            phone:
              type: string
            privacy_policy_accepted:
              type: boolean
    responses:
      201:
        description: User registered successfully
      409:
        description: Email already in use
      422:
        description: Validation error
    """
    data = request.get_json(silent=True) or {}
    email = data.get("email", "")
    password = data.get("password", "")
    full_name = data.get("full_name", "")
    phone = data.get("phone")
    privacy = data.get("privacy_policy_accepted", False)

    user = _auth_service.register(
        email=email,
        password=password,
        full_name=full_name,
        phone=phone,
        privacy_policy_accepted=privacy,
    )
    return success_response(
        {**user.to_dict(), "message": "Registration successful. Please check your email to verify your account."},
        status_code=201,
    )


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate a user and issue tokens.
    ---
    tags:
      - Auth
    summary: Login
    description: Authenticates user credentials and issues JWT access token.
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [email, password]
          properties:
            email:
              type: string
            password:
              type: string
    responses:
      200:
        description: Login successful, access token returned
      401:
        description: Invalid credentials
    """
    data = request.get_json(silent=True) or {}
    email = data.get("email", "")
    password = data.get("password", "")
    device_info = request.headers.get("User-Agent", "")
    ip_address = request.remote_addr

    result = _auth_service.login(email, password, device_info, ip_address)
    raw_refresh = result.pop("refresh_token", None)

    from flask import current_app, make_response
    resp_data, status_code = success_response(result)
    resp = make_response(resp_data, status_code)

    if raw_refresh:
        ttl_days = int(current_app.config.get("REFRESH_TOKEN_TTL_DAYS", 7))
        secure = current_app.config.get("SESSION_COOKIE_SECURE", False)
        resp.set_cookie(
            "refresh_token",
            value=raw_refresh,
            httponly=True,
            secure=secure,
            samesite="Strict",
            max_age=ttl_days * 86400,
            path="/api/v1/auth/refresh",
        )
    return resp


@auth_bp.route("/refresh", methods=["POST"])
def refresh():
    """Rotate refresh tokens and issue a new access token.
    ---
    tags:
      - Auth
    summary: Refresh tokens
    description: Reads the refresh token from the httpOnly cookie and issues a new access token.
    responses:
      200:
        description: New access token issued
      401:
        description: Refresh token missing, expired, or revoked
    """
    cookie_value = request.cookies.get("refresh_token")
    if not cookie_value:
        return error_response("TOKEN_MISSING", "Refresh token cookie not found.", 401)

    result = _auth_service.refresh_tokens(cookie_value)

    from flask import current_app, make_response
    new_refresh = result.pop("refresh_token", None)
    resp_data, status_code = success_response(result)
    resp = make_response(resp_data, status_code)

    if new_refresh:
        ttl_days = int(current_app.config.get("REFRESH_TOKEN_TTL_DAYS", 7))
        secure = current_app.config.get("SESSION_COOKIE_SECURE", False)
        resp.set_cookie(
            "refresh_token",
            value=new_refresh,
            httponly=True,
            secure=secure,
            samesite="Strict",
            max_age=ttl_days * 86400,
            path="/api/v1/auth/refresh",
        )
    return resp


@auth_bp.route("/logout", methods=["POST"])
@require_auth
def logout():
    """Logout and revoke the refresh token.
    ---
    tags:
      - Auth
    summary: Logout
    description: Revokes the refresh token and clears the cookie.
    responses:
      200:
        description: Logged out successfully
    """
    cookie_value = request.cookies.get("refresh_token")
    if cookie_value:
        _auth_service.revoke_token(cookie_value)

    from flask import make_response
    resp_data, status_code = success_response({"message": "Logged out successfully."})
    resp = make_response(resp_data, status_code)
    resp.set_cookie("refresh_token", value="", max_age=0, path="/api/v1/auth/refresh")
    return resp


@auth_bp.route("/me", methods=["GET"])
@require_auth
def me():
    """Get the current authenticated user's profile.
    ---
    tags:
      - Auth
    summary: Get current user
    responses:
      200:
        description: User profile returned
      401:
        description: Not authenticated
    """
    user = _auth_service.get_current_user(g.current_user_id)
    return success_response(user.to_dict())


@auth_bp.route("/verify-email", methods=["POST"])
def verify_email():
    """Verify a user's email address.
    ---
    tags:
      - Auth
    summary: Verify email
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [token, user_id]
          properties:
            token:
              type: string
            user_id:
              type: string
    responses:
      200:
        description: Email verified
      422:
        description: Invalid or expired token
    """
    data = request.get_json(silent=True) or {}
    token = data.get("token", "")
    user_id = data.get("user_id", "")
    _auth_service.verify_email(token, user_id)
    return success_response({"message": "Email address verified successfully. You can now log in."})


@auth_bp.route("/forgot-password", methods=["POST"])
def forgot_password():
    """Initiate a password reset.
    ---
    tags:
      - Auth
    summary: Forgot password
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [email]
          properties:
            email:
              type: string
    responses:
      200:
        description: Always returns 200 to prevent email enumeration
    """
    data = request.get_json(silent=True) or {}
    email = data.get("email", "")
    _auth_service.initiate_password_reset(email)
    return success_response(
        {"message": "If an account with that email exists, a password reset link has been sent."}
    )


@auth_bp.route("/reset-password", methods=["POST"])
def reset_password():
    """Reset a user's password using a reset token.
    ---
    tags:
      - Auth
    summary: Reset password
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [user_id, token, new_password, confirm_password]
          properties:
            user_id:
              type: string
            token:
              type: string
            new_password:
              type: string
            confirm_password:
              type: string
    responses:
      200:
        description: Password reset successfully
      422:
        description: Token expired or passwords do not match
    """
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id", "")
    token = data.get("token", "")
    new_password = data.get("new_password", "")
    confirm_password = data.get("confirm_password", "")

    if new_password != confirm_password:
        from app.exceptions import ValidationError
        raise ValidationError("Passwords do not match.", {"confirm_password": "Passwords do not match."})

    _auth_service.complete_password_reset(user_id, token, new_password)
    return success_response(
        {"message": "Password has been reset successfully. You can now log in with your new password."}
    )


@auth_bp.route("/resend-verification", methods=["POST"])
def resend_verification():
    """Resend the email verification link.
    ---
    tags:
      - Auth
    summary: Resend verification email
    parameters:
      - in: body
        name: body
        required: true
        schema:
          required: [email]
          properties:
            email:
              type: string
    responses:
      200:
        description: Always returns 200
    """
    data = request.get_json(silent=True) or {}
    email = data.get("email", "")
    _auth_service.resend_verification_email(email)
    return success_response(
        {"message": "If your email address is unverified, a new verification link has been sent."}
    )
