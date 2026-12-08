"""Reservation, Ticket, Payment, Cancellation, and Refund domain entities."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from domain.base import BaseEntity, utc_now
from domain.enums import (
    BookingStatus,
    PaymentStatus,
    RefundStatus,
    TicketStatus,
    TravelClass,
)


@dataclass
class Booking(BaseEntity):
    booking_code: str = ""
    passenger_id: int = 0
    schedule_id: int = 0
    travel_class: TravelClass = TravelClass.SLEEPER
    passenger_name_snapshot: str = ""
    passenger_age: int = 30
    passenger_gender: str = "Prefer not to say"
    contact_mobile: str = ""
    total_fare: float = 0.0
    status: BookingStatus = BookingStatus.PENDING
    booking_source: str = "ONLINE"
    booked_at: datetime = field(default_factory=utc_now)

    def validate(self) -> None:
        if self.passenger_id <= 0 or self.schedule_id <= 0:
            raise ValueError("Passenger and schedule are required.")
        if not self.passenger_name_snapshot.strip():
            raise ValueError("Traveler name is required.")
        if self.passenger_age < 1 or self.passenger_age > 120:
            raise ValueError("Traveler age must be between 1 and 120.")
        if self.total_fare <= 0:
            raise ValueError("Total fare must be greater than zero.")

    def confirm(self) -> None:
        self.status = BookingStatus.CONFIRMED

    def cancel(self) -> None:
        if self.status != BookingStatus.CONFIRMED:
            raise ValueError("Only confirmed bookings can be cancelled.")
        self.status = BookingStatus.CANCELLED


@dataclass
class Ticket(BaseEntity):
    pnr_number: str = ""
    booking_id: int = 0
    schedule_id: int = 0
    seat_id: int = 0
    passenger_id: int = 0
    coach_code: str = ""
    seat_number: int = 0
    travel_class: TravelClass = TravelClass.SLEEPER
    fare: float = 0.0
    status: TicketStatus = TicketStatus.CONFIRMED
    issued_at: datetime = field(default_factory=utc_now)

    def validate(self) -> None:
        if not self.pnr_number:
            raise ValueError("PNR number is required.")
        if self.fare <= 0:
            raise ValueError("Ticket fare must be positive.")

    def cancel(self) -> None:
        if self.status == TicketStatus.CANCELLED:
            raise ValueError("Ticket is already cancelled.")
        self.status = TicketStatus.CANCELLED


@dataclass
class Payment(BaseEntity):
    payment_reference: str = ""
    booking_id: int = 0
    amount: float = 0.0
    payment_method: str = "SIMULATED_CARD"
    status: PaymentStatus = PaymentStatus.PAID
    paid_at: datetime = field(default_factory=utc_now)

    def validate(self) -> None:
        if self.amount <= 0:
            raise ValueError("Payment amount must be positive.")


@dataclass
class Cancellation(BaseEntity):
    cancellation_code: str = ""
    booking_id: int = 0
    ticket_id: int = 0
    reason: str = "Passenger requested cancellation"
    cancellation_charge: float = 0.0
    refund_amount: float = 0.0
    cancelled_by_user_id: Optional[int] = None
    cancelled_at: datetime = field(default_factory=utc_now)

    def validate(self) -> None:
        if self.cancellation_charge < 0 or self.refund_amount < 0:
            raise ValueError("Charges and refund amount cannot be negative.")

    @staticmethod
    def calculate_charges(fare: float, hours_before_departure: float) -> tuple[float, float]:
        """Calculate deterministic tiered cancellation fee and refund amount."""
        if hours_before_departure >= 48:
            rate = 0.10
        elif hours_before_departure >= 12:
            rate = 0.25
        elif hours_before_departure >= 4:
            rate = 0.50
        else:
            rate = 0.75
        charge = round(fare * rate, 2)
        refund = round(max(0.0, fare - charge), 2)
        return charge, refund


@dataclass
class Refund(BaseEntity):
    refund_reference: str = ""
    cancellation_id: int = 0
    booking_id: int = 0
    amount: float = 0.0
    status: RefundStatus = RefundStatus.PENDING
    processed_at: Optional[datetime] = None
    notes: str = ""

    def validate(self) -> None:
        if self.amount < 0:
            raise ValueError("Refund amount cannot be negative.")

    def mark_processed(self, notes: str = "") -> None:
        if self.status == RefundStatus.PROCESSED:
            raise ValueError("Refund has already been processed.")
        self.status = RefundStatus.PROCESSED
        self.processed_at = utc_now()
        if notes:
            self.notes = notes
