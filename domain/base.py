"""Abstract base classes establishing OOAD hierarchy and contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from domain.enums import UserRole


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@dataclass
class BaseEntity(ABC):
    """Abstract base entity with identity and timestamp metadata."""

    id: Optional[int] = None
    created_at: datetime = field(default_factory=utc_now)

    @abstractmethod
    def validate(self) -> None:
        """Validate entity invariants; raise ValueError on invalid state."""


@dataclass
class Person(BaseEntity, ABC):
    """Abstract base person shared by Passenger and Administrator."""

    user_id: int = 0
    full_name: str = ""
    email: str = ""
    mobile: str = ""
    is_active: bool = True

    def validate(self) -> None:
        if not self.full_name or len(self.full_name.strip()) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        if "@" not in self.email or "." not in self.email.split("@")[-1]:
            raise ValueError("A valid email address is required.")

    @abstractmethod
    def get_role(self) -> UserRole:
        """Return polymorphic user role."""

    @abstractmethod
    def get_display_identifier(self) -> str:
        """Return role-specific public identifier."""

    @abstractmethod
    def can_access_admin(self) -> bool:
        """Return whether this person can access administrative endpoints."""
