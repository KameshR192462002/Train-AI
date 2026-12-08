"""Transaction-safe reservation and seat allocation service."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from database.engine import DatabaseManager
from database.orm_models import (
    BookingORM,
    CoachORM,
    PassengerORM,
    PaymentORM,
    ScheduleORM,
    SeatORM,
    TicketORM,
)
from database.repositories import (
    BookingRepository,
    PassengerRepository,
    ScheduleRepository,
    SeatRepository,
    TicketRepository,
)
from domain.enums import (
    AccountStatus,
    BookingStatus,
    NotificationType,
    PaymentStatus,
    ScheduleStatus,
    SeatStatus,
    TicketStatus,
    TrainStatus,
)
from notifications.notification_service import NotificationService
from services.auth_service import normalize_mobile
from services.exceptions import BookingError, NotFoundError, ValidationError
from services.train_service import TrainService


class ReservationService:
    """Implements race-safe transactional booking, seat allocation, and ticketing."""

    def __init__(self, db: DatabaseManager, notification_service: NotificationService) -> None:
        self.db = db
        self.notification_service = notification_service

    @staticmethod
    def _generate_booking_code() -> str:
        return f"BKG-{uuid.uuid4().hex[:8].upper()}"

    @staticmethod
    def _generate_pnr() -> str:
        return f"PNR{uuid.uuid4().hex[:8].upper()}"

    @staticmethod
    def _generate_payment_ref() -> str:
        return f"PAY-{uuid.uuid4().hex[:10].upper()}"

    def create_booking(
        self,
        *,
        passenger_id: int,
        schedule_id: int,
        travel_class: str,
        traveler_name: str,
        traveler_age: int,
        traveler_gender: str,
        contact_mobile: str,
        preferred_seat_id: Optional[int] = None,
        payment_method: str = "SIMULATED_CARD",
        simulate_failure: bool = False,
    ) -> BookingORM:
        """
        Execute full booking inside a SQLite BEGIN IMMEDIATE transaction:
        1. Validate traveler inputs.
        2. Verify passenger & schedule eligibility.
        3. Recheck seat availability under write lock.
        4. Atomically claim seat (AVAILABLE -> BOOKED).
        5. Persist Booking, Payment, Ticket, and Notification.
        6. Commit atomically or roll back completely on any failure.
        """
        clean_name = (traveler_name or "").strip()
        clean_mobile = normalize_mobile(contact_mobile)
        if len(clean_name) < 2 or len(clean_name) > 120:
            raise ValidationError("Traveler full name must be between 2 and 120 characters.")
        if traveler_age < 1 or traveler_age > 120:
            raise ValidationError("Traveler age must be between 1 and 120.")
        if len(clean_mobile) < 10 or len(clean_mobile) > 15:
            raise ValidationError("Contact mobile number must contain 10 to 15 digits.")

        try:
            with self.db.immediate_transaction() as session:
                passenger: Optional[PassengerORM] = PassengerRepository.get_by_id(session, passenger_id)
                if not passenger or passenger.status != AccountStatus.ACTIVE.value:
                    raise ValidationError("Active passenger account is required to book tickets.")

                schedule: Optional[ScheduleORM] = ScheduleRepository.get_by_id(session, schedule_id)
                if not schedule:
                    raise NotFoundError("Selected train schedule was not found.")
                if schedule.train.status != TrainStatus.ACTIVE.value:
                    raise BookingError("This train is currently inactive and cannot accept bookings.")
                if schedule.status not in (ScheduleStatus.SCHEDULED.value, ScheduleStatus.DELAYED.value):
                    raise BookingError(f"Bookings are closed for this schedule ({schedule.status}).")
                if schedule.journey_date < date.today():
                    raise BookingError("Cannot book tickets for a past journey date.")

                coach = session.scalar(
                    select(CoachORM)
                    .where(
                        CoachORM.train_id == schedule.train_id,
                        CoachORM.travel_class == travel_class,
                    )
                    .limit(1)
                )
                if not coach:
                    raise ValidationError(f"Travel class '{travel_class}' is not available on this train.")

                fare = TrainService.calculate_class_fare(schedule.train.base_fare, coach.fare_multiplier)

                # Step 8: Recheck seat availability under IMMEDIATE transaction lock
                seat: Optional[SeatORM] = None
                if preferred_seat_id is not None:
                    candidate = session.get(SeatORM, preferred_seat_id)
                    if (
                        candidate
                        and candidate.schedule_id == schedule_id
                        and candidate.travel_class == travel_class
                        and candidate.status == SeatStatus.AVAILABLE.value
                    ):
                        seat = candidate
                    else:
                        raise BookingError(
                            "The selected seat is no longer available. Please choose another seat."
                        )
                else:
                    seat = SeatRepository.find_first_available_seat(
                        session, schedule_id=schedule_id, travel_class=travel_class
                    )

                if not seat:
                    raise BookingError(
                        f"No seats available in {travel_class} for Train {schedule.train.train_number}."
                    )

                # Step 9: Atomic conditional claim (prevents double booking)
                claimed = SeatRepository.atomic_claim_seat(session, seat.id, schedule_id)
                if not claimed:
                    raise BookingError("Seat was just claimed by another passenger. Please retry.")

                # Step 10 & 11: Generate Booking, Payment, and Ticket
                booking = BookingORM(
                    booking_code=self._generate_booking_code(),
                    passenger_id=passenger.id,
                    schedule_id=schedule.id,
                    travel_class=travel_class,
                    passenger_name_snapshot=clean_name,
                    passenger_age=int(traveler_age),
                    passenger_gender=(traveler_gender or "Prefer not to say").strip()[:32],
                    contact_mobile=clean_mobile,
                    total_fare=fare,
                    status=BookingStatus.CONFIRMED.value,
                    booking_source="ONLINE",
                    is_sample_data=False,
                )
                session.add(booking)
                session.flush()

                if simulate_failure:
                    raise BookingError("Simulated payment/booking failure triggered rollback.")

                payment = PaymentORM(
                    payment_reference=self._generate_payment_ref(),
                    booking_id=booking.id,
                    amount=fare,
                    payment_method=payment_method or "SIMULATED_CARD",
                    status=PaymentStatus.PAID.value,
                )
                session.add(payment)

                ticket = TicketORM(
                    pnr_number=self._generate_pnr(),
                    booking_id=booking.id,
                    schedule_id=schedule.id,
                    seat_id=seat.id,
                    passenger_id=passenger.id,
                    coach_code=seat.coach_code,
                    seat_number=seat.seat_number,
                    travel_class=travel_class,
                    fare=fare,
                    status=TicketStatus.CONFIRMED.value,
                )
                session.add(ticket)
                session.flush()

                self.notification_service.create_in_session(
                    session,
                    notification_type=NotificationType.BOOKING_CONFIRMED,
                    title=f"Booking Confirmed · {ticket.pnr_number}",
                    message=(
                        f"Your ticket on {schedule.train.train_number} {schedule.train.train_name} "
                        f"for {schedule.journey_date.isoformat()} is confirmed. "
                        f"Coach {ticket.coach_code}, Seat {ticket.seat_number} ({travel_class})."
                    ),
                    passenger_id=passenger.id,
                    user_id=passenger.user_id,
                    recipient_contact=passenger.email,
                )
                booking_id = booking.id

            # Fetch committed booking graph after commit
            with self.db.session_scope() as read_session:
                committed = BookingRepository.get_by_id(read_session, booking_id)
                if not committed:
                    raise BookingError("Booking verification failed after commit.")
                return committed

        except IntegrityError as exc:
            raise BookingError(
                "Seat allocation conflict detected; transaction was safely rolled back."
            ) from exc

    def list_passenger_bookings(self, passenger_id: int) -> Sequence[BookingORM]:
        with self.db.session_scope() as session:
            return BookingRepository.list_by_passenger(session, passenger_id)

    def list_passenger_tickets(self, passenger_id: int) -> Sequence[TicketORM]:
        with self.db.session_scope() as session:
            return TicketRepository.list_by_passenger(session, passenger_id)

    def get_booking_for_passenger(self, booking_id: int, passenger_id: int) -> BookingORM:
        with self.db.session_scope() as session:
            booking = BookingRepository.get_by_id(session, booking_id)
            if not booking or booking.passenger_id != passenger_id:
                raise NotFoundError("Booking not found.")
            return booking

    def get_ticket_by_id(self, ticket_id: int, passenger_id: Optional[int] = None) -> TicketORM:
        with self.db.session_scope() as session:
            ticket = TicketRepository.get_by_id(session, ticket_id)
            if not ticket:
                raise NotFoundError("Ticket not found.")
            if passenger_id is not None and ticket.passenger_id != passenger_id:
                raise NotFoundError("Ticket not found.")
            return ticket

    def list_all_bookings(
        self, query: str = "", status: str = "", limit: int = 200
    ) -> Sequence[BookingORM]:
        with self.db.session_scope() as session:
            return BookingRepository.list_all(session, query=query, status=status, limit=limit)
