"""Passenger CRUD, search, and account lifecycle service."""

from __future__ import annotations

from typing import Optional, Sequence

from werkzeug.security import generate_password_hash

from database.engine import DatabaseManager
from database.orm_models import PassengerORM, UserORM
from database.repositories import PassengerRepository, UserRepository
from domain.enums import AccountStatus, NotificationType, UserRole
from notifications.notification_service import NotificationService
from services.auth_service import AuthService, EMAIL_REGEX, generate_passenger_code, normalize_mobile
from services.exceptions import ConflictError, NotFoundError, ValidationError


class PassengerService:
    """Manages passenger profiles, validation, search, and soft deactivation."""

    def __init__(self, db: DatabaseManager, notification_service: NotificationService) -> None:
        self.db = db
        self.notification_service = notification_service

    def list_passengers(self, query: str = "", status: str = "") -> Sequence[PassengerORM]:
        with self.db.session_scope() as session:
            return PassengerRepository.search(session, query=query, status=status)

    def get_passenger(self, passenger_id: int) -> PassengerORM:
        with self.db.session_scope() as session:
            passenger = PassengerRepository.get_by_id(session, passenger_id)
            if not passenger:
                raise NotFoundError("Passenger record not found.")
            return passenger

    def get_by_user_id(self, user_id: int) -> Optional[PassengerORM]:
        with self.db.session_scope() as session:
            return PassengerRepository.get_by_user_id(session, user_id)

    def create_passenger_admin(
        self,
        *,
        full_name: str,
        email: str,
        mobile: str,
        password: str,
        address: str = "",
        date_of_birth: Optional[str] = None,
    ) -> PassengerORM:
        clean_name, clean_email, clean_mobile = AuthService.validate_registration_fields(
            full_name, email, mobile, password, password
        )
        with self.db.session_scope() as session:
            if UserRepository.get_by_email(session, clean_email) or PassengerRepository.get_by_email(
                session, clean_email
            ):
                raise ConflictError("A passenger with this email already exists.")
            if PassengerRepository.get_by_mobile(session, clean_mobile):
                raise ConflictError("A passenger with this mobile number already exists.")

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
                title="Passenger Account Registered",
                message=f"Passenger profile {passenger.passenger_code} has been created.",
                passenger_id=passenger.id,
                user_id=user.id,
                recipient_contact=clean_email,
            )
            return passenger

    def update_passenger(
        self,
        passenger_id: int,
        *,
        full_name: str,
        email: str,
        mobile: str,
        address: str = "",
        date_of_birth: Optional[str] = None,
    ) -> PassengerORM:
        clean_name = (full_name or "").strip()
        clean_email = (email or "").strip().lower()
        clean_mobile = normalize_mobile(mobile)

        if len(clean_name) < 2 or len(clean_name) > 120:
            raise ValidationError("Full name must be between 2 and 120 characters.")
        if not EMAIL_REGEX.match(clean_email):
            raise ValidationError("Please enter a valid email address.")
        if len(clean_mobile) < 10 or len(clean_mobile) > 15:
            raise ValidationError("Mobile number must contain 10 to 15 digits.")

        with self.db.session_scope() as session:
            passenger = PassengerRepository.get_by_id(session, passenger_id)
            if not passenger:
                raise NotFoundError("Passenger record not found.")

            existing_email = PassengerRepository.get_by_email(session, clean_email)
            if existing_email and existing_email.id != passenger.id:
                raise ConflictError("Another passenger already uses that email address.")

            existing_user = UserRepository.get_by_email(session, clean_email)
            if existing_user and existing_user.id != passenger.user_id:
                raise ConflictError("Another account already uses that email address.")

            existing_mobile = PassengerRepository.get_by_mobile(session, clean_mobile)
            if existing_mobile and existing_mobile.id != passenger.id:
                raise ConflictError("Another passenger already uses that mobile number.")

            passenger.full_name = clean_name
            passenger.email = clean_email
            passenger.mobile = clean_mobile
            passenger.address = (address or "").strip()[:255]
            passenger.date_of_birth = (date_of_birth or "").strip() or None

            user = UserRepository.get_by_id(session, passenger.user_id)
            if user:
                user.email = clean_email

            session.flush()
            return passenger

    def set_status(self, passenger_id: int, status: AccountStatus | str) -> PassengerORM:
        target_status = status.value if isinstance(status, AccountStatus) else str(status).upper()
        if target_status not in (AccountStatus.ACTIVE.value, AccountStatus.INACTIVE.value):
            raise ValidationError("Invalid passenger account status.")

        with self.db.session_scope() as session:
            passenger = PassengerRepository.get_by_id(session, passenger_id)
            if not passenger:
                raise NotFoundError("Passenger record not found.")
            passenger.status = target_status
            user = UserRepository.get_by_id(session, passenger.user_id)
            if user:
                user.status = target_status
            session.flush()
            return passenger
