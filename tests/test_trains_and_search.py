"""Tests for train management, schedule operating-day rules, and train search."""

from __future__ import annotations

from datetime import date, timedelta
import pytest

from domain.enums import TravelClass
from services.exceptions import ValidationError


def test_train_validation_and_operating_days_filter(isolated_app):
    svc = isolated_app.extensions["services"]
    stations = {s.code: s for s in svc.train.list_stations()}

    # Same source and destination rejected
    with pytest.raises(ValidationError):
        svc.train.create_train(
            train_number="99901",
            train_name="Invalid Loop",
            source_station_id=stations["MAS"].id,
            destination_station_id=stations["MAS"].id,
            departure_time_str="08:00",
            arrival_time_str="12:00",
            operating_days=["Mon"],
            base_fare=300.0,
        )

    # Create a Monday-only train
    mon_train = svc.train.create_train(
        train_number="12999",
        train_name="Monday Special",
        source_station_id=stations["MAS"].id,
        destination_station_id=stations["MYS"].id,
        departure_time_str="09:00",
        arrival_time_str="16:00",
        operating_days=["Mon"],
        base_fare=400.0,
    )

    # Find next Monday and next Tuesday
    today = date.today()
    days_until_mon = (0 - today.weekday()) % 7 or 7
    next_mon = today + timedelta(days=days_until_mon)
    next_tue = next_mon + timedelta(days=1)

    # Creating schedule on Tuesday must be rejected
    with pytest.raises(ValidationError):
        svc.train.create_schedule(train_id=mon_train.id, journey_date=next_tue)

    # Creating schedule on Monday succeeds and materializes seats
    sched = svc.train.create_schedule(train_id=mon_train.id, journey_date=next_mon)
    _, seats, _ = svc.train.get_schedule_seat_map(sched.id)
    assert len(seats) > 0

    # Search on next Monday returns the train
    found = svc.train.search_trains(
        source_station_id=stations["MAS"].id,
        destination_station_id=stations["MYS"].id,
        journey_date=next_mon,
        travel_class=TravelClass.SLEEPER.value,
    )
    assert any(r.train_number == "12999" for r in found)

    # Search on next Tuesday returns nothing
    not_found = svc.train.search_trains(
        source_station_id=stations["MAS"].id,
        destination_station_id=stations["MYS"].id,
        journey_date=next_tue,
    )
    assert len(not_found) == 0


def test_search_rejects_past_date_and_same_stations(isolated_app):
    svc = isolated_app.extensions["services"]
    stations = {s.code: s for s in svc.train.list_stations()}

    with pytest.raises(ValidationError):
        svc.train.search_trains(
            source_station_id=stations["MAS"].id,
            destination_station_id=stations["SBC"].id,
            journey_date=date.today() - timedelta(days=1),
        )

    with pytest.raises(ValidationError):
        svc.train.search_trains(
            source_station_id=stations["MAS"].id,
            destination_station_id=stations["MAS"].id,
            journey_date=date.today() + timedelta(days=1),
        )
