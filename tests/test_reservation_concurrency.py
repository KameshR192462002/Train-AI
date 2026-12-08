"""Critical concurrency, final-seat contention, and rollback tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from database.orm_models import BookingORM, PaymentORM, SeatORM, TicketORM
from domain.enums import SeatStatus, TravelClass
from services.exceptions import BookingError


def test_simultaneous_final_seat_booking_race_safety(isolated_app):
    """Two users race for the single remaining seat in a class; exactly one must succeed."""
    svc = isolated_app.extensions["services"]
    stations = {s.code: s for s in svc.train.list_stations()}

    # Create a train with exactly 1 seat in AC First Class
    train = svc.train.create_train(
        train_number="12888",
        train_name="Single Seat Express",
        source_station_id=stations["MAS"].id,
        destination_station_id=stations["SBC"].id,
        departure_time_str="07:00",
        arrival_time_str="12:30",
        operating_days=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        base_fare=500.0,
        coaches_config=[
            {
                "coach_code": "H1",
                "travel_class": TravelClass.AC_FIRST_CLASS.value,
                "total_seats": 1,
                "fare_multiplier": 4.0,
            }
        ],
    )
    tomorrow = date.today() + timedelta(days=1)
    sched = svc.train.create_schedule(train_id=train.id, journey_date=tomorrow)

    p1 = svc.auth.register_passenger(
        full_name="Racer One",
        email="racer1@example.com",
        mobile="9001112221",
        password="Password123",
        confirm_password="Password123",
    )
    p2 = svc.auth.register_passenger(
        full_name="Racer Two",
        email="racer2@example.com",
        mobile="9001112222",
        password="Password123",
        confirm_password="Password123",
    )

    def attempt_booking(pid: int, name: str, mobile: str):
        return svc.reservation.create_booking(
            passenger_id=pid,
            schedule_id=sched.id,
            travel_class=TravelClass.AC_FIRST_CLASS.value,
            traveler_name=name,
            traveler_age=29,
            traveler_gender="Male",
            contact_mobile=mobile,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(attempt_booking, p1.id, "Racer One", "9001112221")
        f2 = pool.submit(attempt_booking, p2.id, "Racer Two", "9001112222")
        outcomes = []
        for f in (f1, f2):
            try:
                outcomes.append(("OK", f.result()))
            except BookingError as err:
                outcomes.append(("ERR", err.message))

    successes = [o for o in outcomes if o[0] == "OK"]
    failures = [o for o in outcomes if o[0] == "ERR"]

    assert len(successes) == 1
    assert len(failures) == 1

    # Verify DB invariants: 1 booked seat, 0 available, 1 booking, 1 ticket
    with svc.db.session_scope() as session:
        booked_cnt = session.scalar(
            select(func.count(SeatORM.id)).where(
                SeatORM.schedule_id == sched.id, SeatORM.status == SeatStatus.BOOKED.value
            )
        )
        avail_cnt = session.scalar(
            select(func.count(SeatORM.id)).where(
                SeatORM.schedule_id == sched.id, SeatORM.status == SeatStatus.AVAILABLE.value
            )
        )
        ticket_cnt = session.scalar(
            select(func.count(TicketORM.id)).where(TicketORM.schedule_id == sched.id)
        )
        assert booked_cnt == 1
        assert avail_cnt == 0
        assert ticket_cnt == 1


def test_failed_booking_rolls_back_completely(isolated_app):
    svc = isolated_app.extensions["services"]
    passengers = svc.passenger.list_passengers()
    passenger = passengers[0]
    schedules = [s for s in svc.train.list_schedules() if s.journey_date >= date.today()]
    sched = schedules[0]

    _, _, summary_before = svc.train.get_schedule_seat_map(sched.id)
    avail_before = summary_before[TravelClass.SLEEPER.value]["AVAILABLE"]

    with pytest.raises(BookingError):
        svc.reservation.create_booking(
            passenger_id=passenger.id,
            schedule_id=sched.id,
            travel_class=TravelClass.SLEEPER.value,
            traveler_name=passenger.full_name,
            traveler_age=30,
            traveler_gender="Male",
            contact_mobile=passenger.mobile,
            simulate_failure=True,
        )

    _, _, summary_after = svc.train.get_schedule_seat_map(sched.id)
    assert summary_after[TravelClass.SLEEPER.value]["AVAILABLE"] == avail_before

    with svc.db.session_scope() as session:
        assert session.scalar(select(func.count(BookingORM.id))) == 0
        assert session.scalar(select(func.count(TicketORM.id))) == 0
        assert session.scalar(select(func.count(PaymentORM.id))) == 0
