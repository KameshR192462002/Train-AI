"""Normalized 16-table SQLAlchemy ORM schema for RailReserve AI."""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Declarative base for all ORM tables."""


# 1. Users
class UserORM(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="PASSENGER", index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)

    passenger: Mapped[Optional["PassengerORM"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    administrator: Mapped[Optional["AdministratorORM"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


# 2. Passengers
class PassengerORM(Base):
    __tablename__ = "passengers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    passenger_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    mobile: Mapped[str] = mapped_column(String(24), nullable=False, unique=True, index=True)
    address: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    date_of_birth: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", index=True)
    registered_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    user: Mapped["UserORM"] = relationship(back_populates="passenger")
    bookings: Mapped[List["BookingORM"]] = relationship(back_populates="passenger")


# 3. Administrators
class AdministratorORM(Base):
    __tablename__ = "administrators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    admin_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(String(140), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    mobile: Mapped[str] = mapped_column(String(24), nullable=False, default="0000000000")
    department: Mapped[str] = mapped_column(String(100), nullable=False, default="Operations")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)

    user: Mapped["UserORM"] = relationship(back_populates="administrator")


# 4. Stations
class StationORM(Base):
    __tablename__ = "stations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)


# 5. Trains
class TrainORM(Base):
    __tablename__ = "trains"
    __table_args__ = (
        CheckConstraint("source_station_id != destination_station_id", name="ck_train_diff_stations"),
        CheckConstraint("base_fare > 0", name="ck_train_positive_fare"),
        CheckConstraint("duration_minutes > 0", name="ck_train_positive_duration"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    train_number: Mapped[str] = mapped_column(String(24), nullable=False, unique=True, index=True)
    train_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    source_station_id: Mapped[int] = mapped_column(
        ForeignKey("stations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    destination_station_id: Mapped[int] = mapped_column(
        ForeignKey("stations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    route_summary: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    departure_time: Mapped[time] = mapped_column(Time, nullable=False)
    arrival_time: Mapped[time] = mapped_column(Time, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    operating_days: Mapped[str] = mapped_column(String(64), nullable=False)
    base_fare: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False, default=250.0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)

    source_station: Mapped["StationORM"] = relationship(foreign_keys=[source_station_id])
    destination_station: Mapped["StationORM"] = relationship(foreign_keys=[destination_station_id])
    route_stops: Mapped[List["TrainRouteORM"]] = relationship(
        back_populates="train", order_by="TrainRouteORM.stop_order", cascade="all, delete-orphan"
    )
    coaches: Mapped[List["CoachORM"]] = relationship(
        back_populates="train", cascade="all, delete-orphan"
    )
    schedules: Mapped[List["ScheduleORM"]] = relationship(back_populates="train")


# 6. TrainRoutes
class TrainRouteORM(Base):
    __tablename__ = "train_routes"
    __table_args__ = (
        UniqueConstraint("train_id", "stop_order", name="uq_route_train_stop_order"),
        UniqueConstraint("train_id", "station_id", name="uq_route_train_station"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    train_id: Mapped[int] = mapped_column(
        ForeignKey("trains.id", ondelete="CASCADE"), nullable=False, index=True
    )
    station_id: Mapped[int] = mapped_column(
        ForeignKey("stations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    stop_order: Mapped[int] = mapped_column(Integer, nullable=False)
    arrival_time: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    departure_time: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    halt_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    train: Mapped["TrainORM"] = relationship(back_populates="route_stops")
    station: Mapped["StationORM"] = relationship()


# 7. Schedules
class ScheduleORM(Base):
    __tablename__ = "schedules"
    __table_args__ = (
        UniqueConstraint("train_id", "journey_date", name="uq_schedule_train_date"),
        Index("ix_schedules_date_status", "journey_date", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    schedule_code: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    train_id: Mapped[int] = mapped_column(
        ForeignKey("trains.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    journey_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    departure_datetime: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    arrival_datetime: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="SCHEDULED", index=True)
    delay_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    remarks: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)

    train: Mapped["TrainORM"] = relationship(back_populates="schedules")
    seats: Mapped[List["SeatORM"]] = relationship(
        back_populates="schedule", cascade="all, delete-orphan"
    )
    bookings: Mapped[List["BookingORM"]] = relationship(back_populates="schedule")


# 8. Coaches
class CoachORM(Base):
    __tablename__ = "coaches"
    __table_args__ = (
        UniqueConstraint("train_id", "coach_code", name="uq_coach_train_code"),
        CheckConstraint("total_seats > 0", name="ck_coach_positive_seats"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    train_id: Mapped[int] = mapped_column(
        ForeignKey("trains.id", ondelete="CASCADE"), nullable=False, index=True
    )
    coach_code: Mapped[str] = mapped_column(String(16), nullable=False)
    travel_class: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    total_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    fare_multiplier: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)

    train: Mapped["TrainORM"] = relationship(back_populates="coaches")


# 9. Seats (Per-Schedule Seat Inventory)
class SeatORM(Base):
    __tablename__ = "seats"
    __table_args__ = (
        UniqueConstraint("schedule_id", "coach_id", "seat_number", name="uq_seat_schedule_coach_num"),
        Index("ix_seats_lookup", "schedule_id", "travel_class", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("schedules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    coach_id: Mapped[int] = mapped_column(
        ForeignKey("coaches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    coach_code: Mapped[str] = mapped_column(String(16), nullable=False)
    seat_number: Mapped[int] = mapped_column(Integer, nullable=False)
    travel_class: Mapped[str] = mapped_column(String(32), nullable=False)
    berth_type: Mapped[str] = mapped_column(String(24), nullable=False, default="Lower")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="AVAILABLE", index=True)

    schedule: Mapped["ScheduleORM"] = relationship(back_populates="seats")
    coach: Mapped["CoachORM"] = relationship()


# 10. Bookings
class BookingORM(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("total_fare > 0", name="ck_booking_positive_fare"),
        Index("ix_bookings_passenger_status", "passenger_id", "status"),
        Index("ix_bookings_booked_at", "booked_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    passenger_id: Mapped[int] = mapped_column(
        ForeignKey("passengers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("schedules.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    travel_class: Mapped[str] = mapped_column(String(32), nullable=False)
    passenger_name_snapshot: Mapped[str] = mapped_column(String(140), nullable=False)
    passenger_age: Mapped[int] = mapped_column(Integer, nullable=False)
    passenger_gender: Mapped[str] = mapped_column(String(32), nullable=False)
    contact_mobile: Mapped[str] = mapped_column(String(24), nullable=False)
    total_fare: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="CONFIRMED", index=True)
    booking_source: Mapped[str] = mapped_column(String(24), nullable=False, default="ONLINE")
    is_sample_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    booked_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)

    passenger: Mapped["PassengerORM"] = relationship(back_populates="bookings")
    schedule: Mapped["ScheduleORM"] = relationship(back_populates="bookings")
    ticket: Mapped[Optional["TicketORM"]] = relationship(back_populates="booking", uselist=False)
    payment: Mapped[Optional["PaymentORM"]] = relationship(back_populates="booking", uselist=False)
    cancellation: Mapped[Optional["CancellationORM"]] = relationship(back_populates="booking", uselist=False)


# 11. Tickets
class TicketORM(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        Index(
            "uq_active_ticket_schedule_seat",
            "schedule_id",
            "seat_id",
            unique=True,
            sqlite_where=(mapped_column("status") == "CONFIRMED"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pnr_number: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("schedules.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    seat_id: Mapped[int] = mapped_column(
        ForeignKey("seats.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    passenger_id: Mapped[int] = mapped_column(
        ForeignKey("passengers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    coach_code: Mapped[str] = mapped_column(String(16), nullable=False)
    seat_number: Mapped[int] = mapped_column(Integer, nullable=False)
    travel_class: Mapped[str] = mapped_column(String(32), nullable=False)
    fare: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="CONFIRMED", index=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)

    booking: Mapped["BookingORM"] = relationship(back_populates="ticket")
    seat: Mapped["SeatORM"] = relationship()


# 12. Payments
class PaymentORM(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_reference: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="SIMULATED_CARD")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PAID")
    paid_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)

    booking: Mapped["BookingORM"] = relationship(back_populates="payment")


# 13. Cancellations
class CancellationORM(Base):
    __tablename__ = "cancellations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cancellation_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    cancellation_charge: Mapped[float] = mapped_column(Float, nullable=False)
    refund_amount: Mapped[float] = mapped_column(Float, nullable=False)
    cancelled_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cancelled_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)

    booking: Mapped["BookingORM"] = relationship(back_populates="cancellation")
    refund: Mapped[Optional["RefundORM"]] = relationship(back_populates="cancellation", uselist=False)


# 14. Refunds
class RefundORM(Base):
    __tablename__ = "refunds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    refund_reference: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    cancellation_id: Mapped[int] = mapped_column(
        ForeignKey("cancellations.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)

    cancellation: Mapped["CancellationORM"] = relationship(back_populates="refund")


# 15. Notifications
class NotificationORM(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_passenger_read", "passenger_id", "is_read"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    notification_code: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    passenger_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("passengers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    notification_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="Railway Update")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="DELIVERED")
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="IN_APP")
    sent_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now, index=True)


# 16. DemandPredictions
class DemandPredictionORM(Base):
    __tablename__ = "demand_predictions"
    __table_args__ = (
        Index("ix_demand_route_date", "source_code", "destination_code", "target_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_code: Mapped[str] = mapped_column(String(16), nullable=False)
    destination_code: Mapped[str] = mapped_column(String(16), nullable=False)
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    travel_class: Mapped[str] = mapped_column(String(32), nullable=False)
    predicted_bookings: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(32), nullable=False)
    data_source_label: Mapped[str] = mapped_column(String(64), nullable=False)
    recommendation_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)


# Schema migration history tracking
class SchemaVersionORM(Base):
    __tablename__ = "schema_versions"

    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)
