"""Notification layer implementing polymorphic delivery channels and DB persistence."""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from typing import List, Optional, Sequence

from sqlalchemy import update
from sqlalchemy.orm import Session

from database.engine import DatabaseManager
from database.orm_models import NotificationORM
from database.repositories import NotificationRepository
from domain.enums import DeliveryStatus, NotificationType

logger = logging.getLogger("railreserve.notifications")


class NotificationChannel(ABC):
    """Abstract polymorphic delivery channel."""

    channel_name: str

    @abstractmethod
    def dispatch(
        self,
        recipient_identifier: str,
        title: str,
        message: str,
    ) -> DeliveryStatus:
        """Deliver notification through channel and return delivery status."""


class InAppChannel(NotificationChannel):
    channel_name = "IN_APP"

    def dispatch(self, recipient_identifier: str, title: str, message: str) -> DeliveryStatus:
        return DeliveryStatus.DELIVERED


class MockEmailChannel(NotificationChannel):
    channel_name = "MOCK_EMAIL"

    def dispatch(self, recipient_identifier: str, title: str, message: str) -> DeliveryStatus:
        logger.info("[MOCK EMAIL -> %s] %s: %s", recipient_identifier, title, message)
        return DeliveryStatus.MOCKED


class MockSMSChannel(NotificationChannel):
    channel_name = "MOCK_SMS"

    def dispatch(self, recipient_identifier: str, title: str, message: str) -> DeliveryStatus:
        logger.info("[MOCK SMS -> %s] %s", recipient_identifier, message)
        return DeliveryStatus.MOCKED


class NotificationService:
    """Service responsible for creating, delivering, and reading notifications."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.channels: List[NotificationChannel] = [
            InAppChannel(),
            MockEmailChannel(),
            MockSMSChannel(),
        ]

    @staticmethod
    def _generate_code() -> str:
        return f"NTF-{uuid.uuid4().hex[:10].upper()}"

    def create_in_session(
        self,
        session: Session,
        *,
        notification_type: NotificationType | str,
        title: str,
        message: str,
        passenger_id: Optional[int] = None,
        user_id: Optional[int] = None,
        recipient_contact: str = "",
        include_mock_channels: bool = True,
    ) -> NotificationORM:
        """Create an in-app notification inside an existing transaction and dispatch mock alerts."""
        ntype = (
            notification_type.value
            if isinstance(notification_type, NotificationType)
            else str(notification_type)
        )
        in_app_status = self.channels[0].dispatch(recipient_contact or str(passenger_id or "user"), title, message)
        if include_mock_channels and recipient_contact:
            for channel in self.channels[1:]:
                channel.dispatch(recipient_contact, title, message)

        notif = NotificationORM(
            notification_code=self._generate_code(),
            passenger_id=passenger_id,
            user_id=user_id,
            notification_type=ntype,
            title=title.strip()[:160],
            message=message.strip(),
            is_read=False,
            delivery_status=in_app_status.value,
            channel="IN_APP+MOCK_EMAIL_SMS" if include_mock_channels else "IN_APP",
        )
        session.add(notif)
        session.flush()
        return notif

    def notify_passenger(
        self,
        *,
        passenger_id: int,
        user_id: Optional[int],
        notification_type: NotificationType | str,
        title: str,
        message: str,
        recipient_contact: str = "",
    ) -> NotificationORM:
        with self.db.session_scope() as session:
            return self.create_in_session(
                session,
                notification_type=notification_type,
                title=title,
                message=message,
                passenger_id=passenger_id,
                user_id=user_id,
                recipient_contact=recipient_contact,
            )

    def broadcast_to_passengers(
        self,
        *,
        passenger_ids: Sequence[int],
        notification_type: NotificationType | str,
        title: str,
        message: str,
    ) -> int:
        count = 0
        with self.db.session_scope() as session:
            for pid in passenger_ids:
                self.create_in_session(
                    session,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                    passenger_id=pid,
                    include_mock_channels=True,
                )
                count += 1
        return count

    def list_for_passenger(
        self, passenger_id: int, unread_only: bool = False
    ) -> Sequence[NotificationORM]:
        with self.db.session_scope() as session:
            return NotificationRepository.list_for_passenger(
                session, passenger_id=passenger_id, unread_only=unread_only
            )

    def count_unread_for_passenger(self, passenger_id: int) -> int:
        with self.db.session_scope() as session:
            return NotificationRepository.count_unread_for_passenger(session, passenger_id)

    def mark_as_read(self, notification_id: int, passenger_id: int) -> bool:
        with self.db.session_scope() as session:
            result = session.execute(
                update(NotificationORM)
                .where(
                    NotificationORM.id == notification_id,
                    NotificationORM.passenger_id == passenger_id,
                )
                .values(is_read=True)
            )
            return result.rowcount == 1

    def mark_all_read(self, passenger_id: int) -> int:
        with self.db.session_scope() as session:
            result = session.execute(
                update(NotificationORM)
                .where(
                    NotificationORM.passenger_id == passenger_id,
                    NotificationORM.is_read.is_(False),
                )
                .values(is_read=True)
            )
            return int(result.rowcount or 0)

    def list_all_recent(self, limit: int = 100) -> Sequence[NotificationORM]:
        with self.db.session_scope() as session:
            return NotificationRepository.list_all(session, limit=limit)
