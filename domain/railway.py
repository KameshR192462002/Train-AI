"""Railway infrastructure domain entities: Station, Train, Route, Schedule, Coach, Seat."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import List, Optional

from domain.base import BaseEntity
from domain.enums import ScheduleStatus, SeatStatus, TrainStatus, TravelClass


@dataclass
class Station(BaseEntity):
    code: str = ""
    name: str = ""
    city: str = ""
    state: str = ""
    is_active: bool = True

    def validate(self) -> None:
        if not self.code or len(self.code.strip()) < 2:
            raise ValueError("Station code must be at least 2 characters.")
        if not self.name or not self.city:
            raise ValueError("Station name and city are required.")


@dataclass
class TrainRouteStop(BaseEntity):
    train_id: int = 0
    station_id: int = 0
    stop_order: int = 1
    arrival_time: Optional[time] = None
    departure_time: Optional[time] = None
    distance_km: float = 0.0
    halt_minutes: int = 0
    station_code: str = ""
    station_name: str = ""

    def validate(self) -> None:
        if self.stop_order < 1:
            raise ValueError("Stop order must be >= 1.")
        if self.distance_km < 0:
            raise ValueError("Distance cannot be negative.")


@dataclass
class Coach(BaseEntity):
    train_id: int = 0
    coach_code: str = ""
    travel_class: TravelClass = TravelClass.SLEEPER
    total_seats: int = 24
    fare_multiplier: float = 1.0

    def validate(self) -> None:
        if not self.coach_code:
            raise ValueError("Coach code is required.")
        if self.total_seats <= 0:
            raise ValueError("Total seats must be positive.")
        if self.fare_multiplier <= 0:
            raise ValueError("Fare multiplier must be positive.")


@dataclass
class Train(BaseEntity):
    train_number: str = ""
    train_name: str = ""
    source_station_id: int = 0
    destination_station_id: int = 0
    departure_time: time = time(6, 0)
    arrival_time: time = time(14, 0)
    duration_minutes: int = 480
    operating_days: str = "Mon,Tue,Wed,Thu,Fri,Sat,Sun"
    base_fare: float = 450.0
    distance_km: float = 350.0
    status: TrainStatus = TrainStatus.ACTIVE
    route_stops: List[TrainRouteStop] = field(default_factory=list)
    coaches: List[Coach] = field(default_factory=list)

    def validate(self) -> None:
        if not self.train_number or not self.train_name:
            raise ValueError("Train number and train name are required.")
        if self.source_station_id == self.destination_station_id:
            raise ValueError("Source and destination stations must be different.")
        if self.duration_minutes <= 0:
            raise ValueError("Journey duration must be positive.")
        if self.base_fare <= 0:
            raise ValueError("Base fare must be greater than zero.")
        if not self.operating_days_list():
            raise ValueError("At least one operating day must be selected.")

    def operating_days_list(self) -> List[str]:
        return [d.strip() for d in self.operating_days.split(",") if d.strip()]

    def operates_on_date(self, journey_date: date) -> bool:
        day_abbr = journey_date.strftime("%a")
        return day_abbr in self.operating_days_list()


@dataclass
class Schedule(BaseEntity):
    schedule_code: str = ""
    train_id: int = 0
    journey_date: date = field(default_factory=date.today)
    departure_datetime: Optional[datetime] = None
    arrival_datetime: Optional[datetime] = None
    status: ScheduleStatus = ScheduleStatus.SCHEDULED
    delay_minutes: int = 0
    remarks: str = ""

    def validate(self) -> None:
        if self.train_id <= 0:
            raise ValueError("Valid train_id is required.")
        if self.departure_datetime and self.arrival_datetime:
            if self.arrival_datetime <= self.departure_datetime:
                raise ValueError("Arrival datetime must be after departure datetime.")
        if self.delay_minutes < 0:
            raise ValueError("Delay minutes cannot be negative.")

    def is_bookable(self) -> bool:
        return self.status in (ScheduleStatus.SCHEDULED, ScheduleStatus.DELAYED)


@dataclass
class Seat(BaseEntity):
    schedule_id: int = 0
    coach_id: int = 0
    coach_code: str = ""
    seat_number: int = 1
    travel_class: TravelClass = TravelClass.SLEEPER
    berth_type: str = "Lower"
    status: SeatStatus = SeatStatus.AVAILABLE

    def validate(self) -> None:
        if self.seat_number <= 0:
            raise ValueError("Seat number must be positive.")

    def is_available(self) -> bool:
        return self.status == SeatStatus.AVAILABLE

    def reserve(self) -> None:
        if self.status != SeatStatus.AVAILABLE:
            raise ValueError(f"Seat {self.coach_code}-{self.seat_number} is not available.")
        self.status = SeatStatus.BOOKED

    def release(self) -> None:
        if self.status == SeatStatus.BOOKED:
            self.status = SeatStatus.AVAILABLE
