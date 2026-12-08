"""User, Passenger, and Administrator domain entities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from domain.base import BaseEntity, Person
from domain.enums import AccountStatus, UserRole


@dataclass
class User(BaseEntity):
    """Core authentication account entity."""

    email: str = ""
    password_hash: str = ""
    role: UserRole = UserRole.PASSENGER
    status: AccountStatus = AccountStatus.ACTIVE
    last_login_at: Optional[datetime] = None

    def validate(self) -> None:
        if not self.email or "@" not in self.email:
            raise ValueError("Valid email is required.")
        if not self.password_hash:
            raise ValueError("Password hash cannot be empty.")

    def is_active_account(self) -> bool:
        return self.status == AccountStatus.ACTIVE


@dataclass
class Passenger(Person):
    """Passenger domain entity inheriting from Person."""

    passenger_code: str = ""
    status: AccountStatus = AccountStatus.ACTIVE
    address: str = ""
    date_of_birth: Optional[str] = None

    def validate(self) -> None:
        super().validate()
        digits = "".join(ch for ch in self.mobile if ch.isdigit())
        if len(digits) < 10 or len(digits) > 15:
            raise ValueError("Mobile number must contain 10 to 15 digits.")

    def get_role(self) -> UserRole:
        return UserRole.PASSENGER

    def get_display_identifier(self) -> str:
        return self.passenger_code

    def can_access_admin(self) -> bool:
        return False

    def deactivate(self) -> None:
        self.status = AccountStatus.INACTIVE
        self.is_active = False

    def activate(self) -> None:
        self.status = AccountStatus.ACTIVE
        self.is_active = True


@dataclass
class Administrator(Person):
    """Administrator domain entity inheriting from Person."""

    admin_code: str = ""
    department: str = "Operations"

    def get_role(self) -> UserRole:
        return UserRole.ADMIN

    def get_display_identifier(self) -> str:
        return self.admin_code

    def can_access_admin(self) -> bool:
        return True
