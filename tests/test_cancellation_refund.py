"""Tests for cancellation eligibility, refund math, seat release, and duplicate prevention."""

from __future__ import annotations

from datetime import date, timedelta
import pytest

from database.orm_models import SeatORM
from domain.enums import BookingStatus, RefundStatus, SeatStatus, TicketStatus, TravelClass
from services.exceptions import ConflictError, ValidationError


def test_cancellation_refund_formula_seat_release_and_rebooking(isolated_app):
    svc = isolated_app.extensions["services"]
    p1 = svc.passenger.list_passengers()[0]
    p2 = svc.passenger.list_passengers()[1]

    # Pick a schedule 5 days from now (> 48 hours -> 10% cancellation fee)
    future_date = date.today() + timedelta(days=5)
    schedules = [s for s in svc.train.list_schedules(journey_date=future_date)]
    sched = schedules[0]

    booking = svc.reservation.create_booking(
        passenger_id=p1.id,
        schedule_id=sched.id,
        travel_class=TravelClass.SLEEPER.value,
        traveler_name=p1.full_name,
        traveler_age=27,
        traveler_gender="Male",
        contact_mobile=p1.mobile,
    )
    seat_id = booking.ticket.seat_id

    # Verify seat is BOOKED
    with svc.db.session_scope() as session:
        assert session.get(SeatORM, seat_id).status == SeatStatus.BOOKED.value

    # Cancel booking
    cancellation = svc.cancellation.cancel_booking(
        booking_id=booking.id,
        reason="Plans changed",
        passenger_id=p1.id,
    )
    assert round(cancellation.cancellation_charge + cancellation.refund_amount, 2) == round(
        booking.total_fare, 2
    )
    assert cancellation.refund.status == RefundStatus.PENDING.value

    # Seat must be released back to AVAILABLE
    with svc.db.session_scope() as session:
        assert session.get(SeatORM, seat_id).status == SeatStatus.AVAILABLE.value

    # Duplicate cancellation must be prevented
    with pytest.raises(ConflictError):
        svc.cancellation.cancel_booking(booking_id=booking.id, passenger_id=p1.id)

    # Another passenger can now legitimately re-book the released seat!
    rebooked = svc.reservation.create_booking(
        passenger_id=p2.id,
        schedule_id=sched.id,
        travel_class=TravelClass.SLEEPER.value,
        traveler_name=p2.full_name,
        traveler_age=25,
        traveler_gender="Female",
        contact_mobile=p2.mobile,
        preferred_seat_id=seat_id,
    )
    assert rebooked.ticket.seat_id == seat_id
    assert rebooked.status == BookingStatus.CONFIRMED.value

    # Process refund and block duplicate refund processing
    processed = svc.cancellation.update_refund_status(cancellation.refund.id, "PROCESSED")
    assert processed.status == RefundStatus.PROCESSED.value
    with pytest.raises(ConflictError):
        svc.cancellation.update_refund_status(cancellation.refund.id, "PROCESSED")


def test_failed_cancellation_does_not_release_seat(isolated_app):
    svc = isolated_app.extensions["services"]
    p1 = svc.passenger.list_passengers()[0]
    future_date = date.today() + timedelta(days=3)
    sched = svc.train.list_schedules(journey_date=future_date)[0]

    booking = svc.reservation.create_booking(
        passenger_id=p1.id,
        schedule_id=sched.id,
        travel_class=TravelClass.SLEEPER.value,
        traveler_name=p1.full_name,
        traveler_age=31,
        traveler_gender="Male",
        contact_mobile=p1.mobile,
    )
    seat_id = booking.ticket.seat_id

    with pytest.raises(ValidationError):
        svc.cancellation.cancel_booking(
            booking_id=booking.id,
            passenger_id=p1.id,
            simulate_failure=True,
        )

    with svc.db.session_scope() as session:
        assert session.get(SeatORM, seat_id).status == SeatStatus.BOOKED.value
        refreshed = svc.reservation.get_booking_for_passenger(booking.id, p1.id)
        assert refreshed.status == BookingStatus.CONFIRMED.value
        assert refreshed.ticket.status == TicketStatus.CONFIRMED.value
