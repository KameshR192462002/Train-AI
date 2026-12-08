"""Notification and AI demand analytics domain entities."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from domain.base import BaseEntity, utc_now
from domain.enums import DeliveryStatus, NotificationType, TravelClass


@dataclass
class Notification(BaseEntity):
    notification_code: str = ""
    passenger_id: Optional[int] = None
    user_id: Optional[int] = None
    notification_type: NotificationType = NotificationType.SYSTEM_ALERT
    title: str = ""
    message: str = ""
    is_read: bool = False
    delivery_status: DeliveryStatus = DeliveryStatus.DELIVERED
    channel: str = "IN_APP"
    sent_at: datetime = field(default_factory=utc_now)

    def validate(self) -> None:
        if not self.message.strip():
            raise ValueError("Notification message cannot be empty.")

    def mark_read(self) -> None:
        self.is_read = True


@dataclass
class DemandPrediction(BaseEntity):
    source_code: str = ""
    destination_code: str = ""
    target_date: date = field(default_factory=date.today)
    travel_class: TravelClass = TravelClass.SLEEPER
    predicted_bookings: float = 0.0
    confidence_level: str = "BASELINE"
    data_source_label: str = "HISTORICAL_AND_SAMPLE"
    recommendation_text: str = ""

    def validate(self) -> None:
        if self.predicted_bookings < 0:
            raise ValueError("Predicted bookings cannot be negative.")


@dataclass
class ScheduleRecommendation:
    route_label: str
    day_of_week: str
    travel_class: str
    predicted_demand: float
    current_capacity: int
    occupancy_pct: float
    priority: str  # HIGH, MEDIUM, LOW
    advisory_message: str
    is_advisory_only: bool = True
