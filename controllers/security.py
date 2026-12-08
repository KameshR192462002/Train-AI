"""Security helpers: CSRF protection, session management, and RBAC decorators."""

from __future__ import annotations

import hmac
import secrets
from functools import wraps
from typing import Callable

from flask import (
    abort,
    current_app,
    flash,
    redirect,
    request,
    session,
    url_for,
)

from domain.enums import UserRole


def get_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def verify_csrf_token() -> None:
    if not current_app.config.get("WTF_CSRF_ENABLED", True):
        return
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    expected = session.get("_csrf_token", "")
    provided = request.form.get("_csrf_token") or request.headers.get("X-CSRF-Token") or ""
    if not expected or not provided or not hmac.compare_digest(str(expected), str(provided)):
        abort(403, description="Security validation failed (invalid or missing CSRF token).")


def login_required(view: Callable):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def passenger_required(view: Callable):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please sign in with your passenger account.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        if session.get("role") != UserRole.PASSENGER.value or not session.get("passenger_id"):
            flash("This page is only accessible to registered passengers.", "error")
            if session.get("role") == UserRole.ADMIN.value:
                return redirect(url_for("admin.dashboard"))
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view: Callable):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Administrator authentication is required.", "warning")
            return redirect(url_for("auth.admin_login", next=request.path))
        if session.get("role") != UserRole.ADMIN.value:
            flash("Access denied: administrator privileges are required.", "error")
            return redirect(url_for("passenger.home"))
        return view(*args, **kwargs)

    return wrapped
