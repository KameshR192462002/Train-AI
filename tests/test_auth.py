"""Tests for authentication, password hashing, duplicate prevention, and RBAC."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from database.orm_models import UserORM
from domain.enums import AccountStatus
from services.exceptions import AuthenticationError, ConflictError, ValidationError


def test_passenger_registration_and_hashing(isolated_app):
    svc = isolated_app.extensions["services"]
    passenger = svc.auth.register_passenger(
        full_name="Karthik Subramanian",
        email="karthik@example.com",
        mobile="9876501234",
        password="Password123",
        confirm_password="Password123",
        address="Chennai",
    )
    assert passenger.passenger_code.startswith("PAS-")
    assert passenger.status == AccountStatus.ACTIVE.value

    with svc.db.session_scope() as session:
        user = session.scalar(select(UserORM).where(UserORM.id == passenger.user_id))
        assert user is not None
        assert user.password_hash != "Password123"
        assert user.password_hash.startswith("scrypt:")

    notifs = svc.notification.list_for_passenger(passenger.id)
    assert len(notifs) == 1
    assert notifs[0].notification_type == "REGISTRATION"


def test_duplicate_email_and_mobile_rejected(isolated_app):
    svc = isolated_app.extensions["services"]
    svc.auth.register_passenger(
        full_name="User One",
        email="dup@example.com",
        mobile="9911223344",
        password="Password123",
        confirm_password="Password123",
    )

    with pytest.raises(ConflictError):
        svc.auth.register_passenger(
            full_name="User Two",
            email="dup@example.com",
            mobile="9911223355",
            password="Password123",
            confirm_password="Password123",
        )

    with pytest.raises(ConflictError):
        svc.auth.register_passenger(
            full_name="User Three",
            email="other@example.com",
            mobile="9911223344",
            password="Password123",
            confirm_password="Password123",
        )


def test_invalid_login_and_deactivated_account(isolated_app):
    svc = isolated_app.extensions["services"]
    p = svc.auth.register_passenger(
        full_name="Active Traveler",
        email="active@example.com",
        mobile="9123456789",
        password="Password123",
        confirm_password="Password123",
    )

    with pytest.raises(AuthenticationError):
        svc.auth.authenticate_passenger("active@example.com", "WrongPass99")

    user, authed_p = svc.auth.authenticate_passenger("active@example.com", "Password123")
    assert authed_p.id == p.id
    assert user.role == "PASSENGER"

    svc.passenger.set_status(p.id, AccountStatus.INACTIVE)
    with pytest.raises(AuthenticationError):
        svc.auth.authenticate_passenger("active@example.com", "Password123")


def test_role_based_access_control_and_csrf(csrf_app):
    client = csrf_app.test_client()

    # Unauthenticated access to admin dashboard redirects to admin login
    resp = client.get("/admin/dashboard")
    assert resp.status_code == 302
    assert "/admin/login" in resp.location

    # CSRF blocks POST without token
    resp_csrf = client.post("/login", data={"email": "aarav.demo@railreserve.local", "password": "Passenger@2026"})
    assert resp_csrf.status_code == 403

    # Passenger login cannot access admin dashboard
    svc = csrf_app.extensions["services"]
    with client.session_transaction() as sess:
        sess["_csrf_token"] = "test-csrf-token"

    login_resp = client.post(
        "/login",
        data={
            "email": "aarav.demo@railreserve.local",
            "password": "Passenger@2026",
            "_csrf_token": "test-csrf-token",
        },
        follow_redirects=False,
    )
    assert login_resp.status_code == 302

    admin_attempt = client.get("/admin/dashboard", follow_redirects=False)
    assert admin_attempt.status_code == 302
    assert "/admin" not in admin_attempt.location
