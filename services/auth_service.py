"""Authentication, password hashing, registration, and RBAC service."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from werkzeug.security import check_password_hash, generate_password_hash

from database.engine import DatabaseManager
from database.orm_models import AdministratorORM, PassengerORM, UserORM
from database.repositories import (
    AdministratorRepository,
    PassengerRepository,
    UserRepository,
)
from domain.enums import AccountStatus, NotificationType, UserRole
from notifications.notification_service import NotificationService
from services.exceptions import AuthenticationError, ConflictError, ValidationError


EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def normalize_mobile(mobile: str) -> str:
    digits = "".join(ch for ch in (mobile or "") if ch.isdigit())
    return digits


def generate_passenger_code() -> str:
    year = datetime.now(timezone.utc).year
    suffix = uuid.uuid4().hex[:6].upper()
    return f"PAS-{year}-{suffix}"


class AuthService:
    """Handles user registration, authentication, password hashing, and role verification."""

    def __init__(self, db: DatabaseManager, notification_service: NotificationService) -> None:
        self.db = db
        self.notification_service = notification_service

    @staticmethod
    def validate_password_strength(password: str) -> None:
        if not password or len(password) < 8:
            raise ValidationError("Password must be at least 8 characters long.")
        if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
            raise ValidationError("Password must include both letters and numbers.")

    @staticmethod
    def validate_registration_fields(
        full_name: str,
        email: str,
        mobile: str,
        password: str,
        confirm_password: str,
    ) -> tuple[str, str, str]:
        clean_name = (full_name or "").strip()
        clean_email = (email or "").strip().lower()
        clean_mobile = normalize_mobile(mobile)

        if len(clean_name) < 2 or len(clean_name) > 120:
            raise ValidationError("Full name must be between 2 and 120 characters.")
        if not EMAIL_REGEX.match(clean_email):
            raise ValidationError("Please enter a valid email address.")
        if len(clean_mobile) < 10 or len(clean_mobile) > 15:
            raise ValidationError("Mobile number must contain 10 to 15 digits.")
        if password != confirm_password:
            raise ValidationError("Password and confirmation password do not match.")
        AuthService.validate_password_strength(password)
        return clean_name, clean_email, clean_mobile

    def register_passenger(
        self,
        *,
        full_name: str,
        email: str,
        mobile: str,
        password: str,
        confirm_password: str,
        address: str = "",
        date_of_birth: Optional[str] = None,
    ) -> PassengerORM:
        clean_name, clean_email, clean_mobile = self.validate_registration_fields(
            full_name, email, mobile, password, confirm_password
        )

        with self.db.session_scope() as session:
            if UserRepository.get_by_email(session, clean_email) or PassengerRepository.get_by_email(
                session, clean_email
            ):
                raise ConflictError("An account with this email address already exists.")
            if PassengerRepository.get_by_mobile(session, clean_mobile):
                raise ConflictError("An account with this mobile number already exists.")

            user = UserORM(
                email=clean_email,
                password_hash=generate_password_hash(password, method="scrypt"),
                role=UserRole.PASSENGER.value,
                status=AccountStatus.ACTIVE.value,
            )
            session.add(user)
            session.flush()

            passenger = PassengerORM(
                user_id=user.id,
                passenger_code=generate_passenger_code(),
                full_name=clean_name,
                email=clean_email,
                mobile=clean_mobile,
                address=(address or "").strip()[:255],
                date_of_birth=(date_of_birth or "").strip() or None,
                status=AccountStatus.ACTIVE.value,
            )
            session.add(passenger)
            session.flush()

            self.notification_service.create_in_session(
                session,
                notification_type=NotificationType.REGISTRATION,
                title="Welcome to RailReserve AI",
                message=(
                    f"Your passenger account ({passenger.passenger_code}) has been created successfully. "
                    "You can now search trains and reserve seats."
                ),
                passenger_id=passenger.id,
                user_id=user.id,
                recipient_contact=clean_email,
            )
            return passenger

    def authenticate_passenger(self, email: str, password: str) -> tuple[UserORM, PassengerORM]:
        clean_email = (email or "").strip().lower()
        if not clean_email or not password:
            raise AuthenticationError("Email and password are required.")

        with self.db.session_scope() as session:
            user = UserRepository.get_by_email(session, clean_email)
            if not user or user.role != UserRole.PASSENGER.value:
                raise AuthenticationError("Invalid passenger email or password.")
            if not check_password_hash(user.password_hash, password):
                raise AuthenticationError("Invalid passenger email or password.")
            if user.status != AccountStatus.ACTIVE.value:
                raise AuthenticationError("Your passenger account is currently inactive. Contact support.")

            passenger = PassengerRepository.get_by_user_id(session, user.id)
            if not passenger or passenger.status != AccountStatus.ACTIVE.value:
                raise AuthenticationError("Your passenger profile is deactivated.")

            user.last_login_at = _utc_now()
            session.flush()
            return user, passenger

    def authenticate_admin(self, email: str, password: str) -> tuple[UserORM, AdministratorORM]:
        clean_email = (email or "").strip().lower()
        if not clean_email or not password:
            raise AuthenticationError("Administrator email and password are required.")

        with self.db.session_scope() as session:
            user = UserRepository.get_by_email(session, clean_email)
            if not user or user.role != UserRole.ADMIN.value:
                raise AuthenticationError("Invalid administrator credentials.")
            if not check_password_hash(user.password_hash, password):
                raise AuthenticationError("Invalid administrator credentials.")
            if user.status != AccountStatus.ACTIVE.value:
                raise AuthenticationError("Administrator account is inactive.")

            admin = AdministratorRepository.get_by_user_id(session, user.id)
            if not admin:
                raise AuthenticationError("Administrator profile not found.")

            user.last_login_at = _utc_now()
            session.flush()
            return user, admin

    def change_password(self, user_id: int, current_password: str, new_password: str, confirm_password: str) -> None:
        if new_password != confirm_password:
            raise ValidationError("New password and confirmation do not match.")
        self.validate_password_strength(new_password)

        with self.db.session_scope() as session:
            user = UserRepository.get_by_id(session, user_id)
            if not user:
                raise AuthenticationError("Account not found.")
            if not check_password_hash(user.password_hash, current_password):
                raise AuthenticationError("Current password is incorrect.")
            user.password_hash = generate_password_hash(new_password, method="scrypt")
            session.flush()
