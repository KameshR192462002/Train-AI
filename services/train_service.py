"""Train, station, route, coach, schedule, and search service."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.engine import DatabaseManager
from database.orm_models import (
    BookingORM,
    CoachORM,
    ScheduleORM,
    SeatORM,
    StationORM,
    TrainORM,
    TrainRouteORM,
)
from database.repositories import (
    ScheduleRepository,
    SeatRepository,
    StationRepository,
    TrainRepository,
)
from domain.enums import NotificationType, ScheduleStatus, SeatStatus, TrainStatus, TravelClass
from notifications.notification_service import NotificationService
from services.exceptions import ConflictError, NotFoundError, ValidationError


VALID_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _berth_type_for_seat(travel_class: str, seat_number: int) -> str:
    if travel_class == TravelClass.CHAIR_CAR.value:
        return ["Window", "Middle", "Aisle", "Aisle", "Window"][(seat_number - 1) % 5]
    if travel_class == TravelClass.AC_FIRST_CLASS.value:
        return ["Lower", "Upper"][(seat_number - 1) % 2]
    if travel_class == TravelClass.AC_2_TIER.value:
        return ["Lower", "Upper", "Side Lower", "Side Upper"][(seat_number - 1) % 4]
    return ["Lower", "Middle", "Upper", "Lower", "Middle", "Upper", "Side Lower", "Side Upper"][
        (seat_number - 1) % 8
    ]


def _parse_time_str(raw: str) -> time:
    try:
        parts = raw.strip().split(":")
        return time(int(parts[0]), int(parts[1]))
    except Exception as exc:
        raise ValidationError(f"Invalid time format '{raw}'. Expected HH:MM.") from exc


def _compute_duration_minutes(dep: time, arr: time, overnight: bool = False) -> int:
    dep_dt = datetime.combine(date.today(), dep)
    arr_dt = datetime.combine(date.today(), arr)
    if overnight or arr_dt <= dep_dt:
        arr_dt += timedelta(days=1)
    return int((arr_dt - dep_dt).total_seconds() // 60)


@dataclass
class TrainSearchResult:
    schedule_id: int
    schedule_code: str
    train_id: int
    train_number: str
    train_name: str
    source_code: str
    source_name: str
    destination_code: str
    destination_name: str
    journey_date: date
    departure_datetime: datetime
    arrival_datetime: datetime
    duration_minutes: int
    duration_label: str
    schedule_status: str
    delay_minutes: int
    selected_class: str
    available_seats: int
    fare: float
    class_summary: Dict[str, Dict[str, object]]


class TrainService:
    """Manages stations, trains, routes, coaches, schedules, and passenger train search."""

    def __init__(self, db: DatabaseManager, notification_service: NotificationService) -> None:
        self.db = db
        self.notification_service = notification_service

    # --- Stations ---
    def list_stations(self, active_only: bool = False) -> Sequence[StationORM]:
        with self.db.session_scope() as session:
            return StationRepository.list_all(session, active_only=active_only)

    def create_station(self, *, code: str, name: str, city: str, state: str = "") -> StationORM:
        clean_code = (code or "").strip().upper()
        clean_name = (name or "").strip()
        clean_city = (city or "").strip()
        if len(clean_code) < 2 or len(clean_code) > 10:
            raise ValidationError("Station code must be 2 to 10 characters.")
        if not clean_name or not clean_city:
            raise ValidationError("Station name and city are required.")

        with self.db.session_scope() as session:
            if StationRepository.get_by_code(session, clean_code):
                raise ConflictError(f"Station code {clean_code} already exists.")
            station = StationORM(
                code=clean_code,
                name=clean_name,
                city=clean_city,
                state=(state or "").strip(),
                is_active=True,
            )
            session.add(station)
            session.flush()
            return station

    # --- Trains ---
    def list_trains(self, query: str = "", status: str = "") -> Sequence[TrainORM]:
        with self.db.session_scope() as session:
            return TrainRepository.list_all(session, query=query, status=status)

    def get_train(self, train_id: int) -> TrainORM:
        with self.db.session_scope() as session:
            train = TrainRepository.get_by_id(session, train_id)
            if not train:
                raise NotFoundError("Train not found.")
            return train

    def _validate_operating_days(self, days: List[str]) -> str:
        normalized = [d.strip().title()[:3] for d in days if d.strip()]
        valid = [d for d in VALID_DAYS if d in normalized]
        if not valid:
            raise ValidationError("Select at least one valid operating day.")
        return ",".join(valid)

    def create_train(
        self,
        *,
        train_number: str,
        train_name: str,
        source_station_id: int,
        destination_station_id: int,
        departure_time_str: str,
        arrival_time_str: str,
        operating_days: List[str],
        base_fare: float,
        distance_km: float = 350.0,
        route_summary: str = "",
        overnight: bool = False,
        status: str = TrainStatus.ACTIVE.value,
        coaches_config: Optional[List[Dict[str, object]]] = None,
    ) -> TrainORM:
        clean_num = (train_number or "").strip().upper()
        clean_name = (train_name or "").strip()
        if not clean_num or not clean_name:
            raise ValidationError("Train number and train name are required.")
        if source_station_id == destination_station_id:
            raise ValidationError("Source and destination stations must be different.")
        if base_fare <= 0:
            raise ValidationError("Base fare must be greater than zero.")
        if distance_km <= 0:
            raise ValidationError("Route distance must be greater than zero.")

        dep_t = _parse_time_str(departure_time_str)
        arr_t = _parse_time_str(arrival_time_str)
        duration_min = _compute_duration_minutes(dep_t, arr_t, overnight=overnight)
        if duration_min <= 0:
            raise ValidationError("Arrival time must produce a valid positive journey duration.")
        days_csv = self._validate_operating_days(operating_days)

        with self.db.session_scope() as session:
            if TrainRepository.get_by_number(session, clean_num):
                raise ConflictError(f"Train number {clean_num} already exists.")
            src = StationRepository.get_by_id(session, source_station_id)
            dst = StationRepository.get_by_id(session, destination_station_id)
            if not src or not dst:
                raise ValidationError("Valid source and destination stations are required.")

            summary = (route_summary or "").strip() or f"{src.city} ({src.code}) -> {dst.city} ({dst.code})"
            train = TrainORM(
                train_number=clean_num,
                train_name=clean_name,
                source_station_id=source_station_id,
                destination_station_id=destination_station_id,
                route_summary=summary,
                departure_time=dep_t,
                arrival_time=arr_t,
                duration_minutes=duration_min,
                operating_days=days_csv,
                base_fare=round(float(base_fare), 2),
                distance_km=round(float(distance_km), 1),
                status=status if status in [s.value for s in TrainStatus] else TrainStatus.ACTIVE.value,
            )
            session.add(train)
            session.flush()

            # Default two route stops (source & destination)
            session.add_all(
                [
                    TrainRouteORM(
                        train_id=train.id,
                        station_id=src.id,
                        stop_order=1,
                        arrival_time=None,
                        departure_time=dep_t,
                        distance_km=0.0,
                        halt_minutes=0,
                    ),
                    TrainRouteORM(
                        train_id=train.id,
                        station_id=dst.id,
                        stop_order=2,
                        arrival_time=arr_t,
                        departure_time=None,
                        distance_km=round(float(distance_km), 1),
                        halt_minutes=0,
                    ),
                ]
            )

            default_coaches = coaches_config or [
                {"coach_code": "S1", "travel_class": TravelClass.SLEEPER.value, "total_seats": 24, "fare_multiplier": 1.0},
                {"coach_code": "B1", "travel_class": TravelClass.AC_3_TIER.value, "total_seats": 16, "fare_multiplier": 2.1},
                {"coach_code": "A1", "travel_class": TravelClass.AC_2_TIER.value, "total_seats": 12, "fare_multiplier": 3.0},
                {"coach_code": "H1", "travel_class": TravelClass.AC_FIRST_CLASS.value, "total_seats": 8, "fare_multiplier": 4.6},
            ]
            for c in default_coaches:
                session.add(
                    CoachORM(
                        train_id=train.id,
                        coach_code=str(c["coach_code"]).upper(),
                        travel_class=str(c["travel_class"]),
                        total_seats=int(c["total_seats"]),
                        fare_multiplier=float(c["fare_multiplier"]),
                    )
                )
            session.flush()
            return TrainRepository.get_by_id(session, train.id)  # type: ignore[return-value]

    def update_train(
        self,
        train_id: int,
        *,
        train_name: str,
        source_station_id: int,
        destination_station_id: int,
        departure_time_str: str,
        arrival_time_str: str,
        operating_days: List[str],
        base_fare: float,
        distance_km: float,
        route_summary: str,
        status: str,
        overnight: bool = False,
    ) -> TrainORM:
        if source_station_id == destination_station_id:
            raise ValidationError("Source and destination stations must be different.")
        if base_fare <= 0:
            raise ValidationError("Base fare must be positive.")

        dep_t = _parse_time_str(departure_time_str)
        arr_t = _parse_time_str(arrival_time_str)
        duration_min = _compute_duration_minutes(dep_t, arr_t, overnight=overnight)
        days_csv = self._validate_operating_days(operating_days)

        with self.db.session_scope() as session:
            train = TrainRepository.get_by_id(session, train_id)
            if not train:
                raise NotFoundError("Train not found.")
            train.train_name = train_name.strip()
            train.source_station_id = source_station_id
            train.destination_station_id = destination_station_id
            train.departure_time = dep_t
            train.arrival_time = arr_t
            train.duration_minutes = duration_min
            train.operating_days = days_csv
            train.base_fare = round(float(base_fare), 2)
            train.distance_km = round(float(distance_km), 1)
            train.route_summary = route_summary.strip()
            if status in [s.value for s in TrainStatus]:
                train.status = status
            session.flush()
            return train

    def set_train_status(self, train_id: int, status: str) -> TrainORM:
        if status not in [s.value for s in TrainStatus]:
            raise ValidationError("Invalid train status.")
        with self.db.session_scope() as session:
            train = TrainRepository.get_by_id(session, train_id)
            if not train:
                raise NotFoundError("Train not found.")
            train.status = status
            session.flush()
            return train

    def add_route_stop(
        self,
        *,
        train_id: int,
        station_id: int,
        stop_order: int,
        arrival_time_str: str,
        departure_time_str: str,
        distance_km: float,
        halt_minutes: int,
    ) -> None:
        with self.db.session_scope() as session:
            train = TrainRepository.get_by_id(session, train_id)
            if not train:
                raise NotFoundError("Train not found.")
            station = StationRepository.get_by_id(session, station_id)
            if not station:
                raise NotFoundError("Station not found.")
            arr_t = _parse_time_str(arrival_time_str) if arrival_time_str else None
            dep_t = _parse_time_str(departure_time_str) if departure_time_str else None
            session.add(
                TrainRouteORM(
                    train_id=train_id,
                    station_id=station_id,
                    stop_order=int(stop_order),
                    arrival_time=arr_t,
                    departure_time=dep_t,
                    distance_km=max(0.0, float(distance_km)),
                    halt_minutes=max(0, int(halt_minutes)),
                )
            )
            session.flush()

    # --- Schedules & Seat Materialization ---
    def _materialize_seats_for_schedule(
        self, session: Session, schedule: ScheduleORM, coaches: Sequence[CoachORM]
    ) -> int:
        created = 0
        for coach in coaches:
            for seat_num in range(1, coach.total_seats + 1):
                session.add(
                    SeatORM(
                        schedule_id=schedule.id,
                        coach_id=coach.id,
                        coach_code=coach.coach_code,
                        seat_number=seat_num,
                        travel_class=coach.travel_class,
                        berth_type=_berth_type_for_seat(coach.travel_class, seat_num),
                        status=SeatStatus.AVAILABLE.value,
                    )
                )
                created += 1
        session.flush()
        return created

    def create_schedule(
        self,
        *,
        train_id: int,
        journey_date: date,
        status: str = ScheduleStatus.SCHEDULED.value,
        delay_minutes: int = 0,
        remarks: str = "",
        allow_past: bool = False,
    ) -> ScheduleORM:
        if not allow_past and journey_date < date.today():
            raise ValidationError("Cannot create a schedule for a past date.")
        if delay_minutes < 0:
            raise ValidationError("Delay minutes cannot be negative.")

        with self.db.session_scope() as session:
            train = TrainRepository.get_by_id(session, train_id)
            if not train:
                raise NotFoundError("Train not found.")
            if train.status != TrainStatus.ACTIVE.value:
                raise ValidationError("Schedules can only be created for ACTIVE trains.")

            day_abbr = journey_date.strftime("%a")
            allowed_days = [d.strip() for d in train.operating_days.split(",") if d.strip()]
            if day_abbr not in allowed_days:
                raise ValidationError(
                    f"Train {train.train_number} does not operate on {journey_date.strftime('%A')} ({day_abbr})."
                )

            existing = session.scalar(
                select(ScheduleORM).where(
                    ScheduleORM.train_id == train_id,
                    ScheduleORM.journey_date == journey_date,
                )
            )
            if existing:
                raise ConflictError("A schedule already exists for this train on the selected date.")

            dep_dt = datetime.combine(journey_date, train.departure_time)
            arr_dt = dep_dt + timedelta(minutes=train.duration_minutes)

            schedule = ScheduleORM(
                schedule_code=f"SCH-{train.train_number}-{journey_date.strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}",
                train_id=train.id,
                journey_date=journey_date,
                departure_datetime=dep_dt,
                arrival_datetime=arr_dt,
                status=status,
                delay_minutes=int(delay_minutes),
                remarks=(remarks or "").strip(),
            )
            session.add(schedule)
            session.flush()
            self._materialize_seats_for_schedule(session, schedule, train.coaches)
            return ScheduleRepository.get_by_id(session, schedule.id)  # type: ignore[return-value]

    def update_schedule(
        self,
        schedule_id: int,
        *,
        status: str,
        delay_minutes: int = 0,
        remarks: str = "",
    ) -> ScheduleORM:
        if status not in [s.value for s in ScheduleStatus]:
            raise ValidationError("Invalid schedule status.")
        if delay_minutes < 0:
            raise ValidationError("Delay minutes cannot be negative.")

        with self.db.session_scope() as session:
            schedule = ScheduleRepository.get_by_id(session, schedule_id)
            if not schedule:
                raise NotFoundError("Schedule not found.")

            old_status = schedule.status
            old_delay = schedule.delay_minutes
            schedule.status = status
            schedule.delay_minutes = int(delay_minutes)
            schedule.remarks = (remarks or "").strip()
            session.flush()

            # Notify passengers with confirmed bookings when train is delayed or schedule changes
            if old_status != status or old_delay != int(delay_minutes):
                bookings = session.scalars(
                    select(BookingORM).where(
                        BookingORM.schedule_id == schedule.id,
                        BookingORM.status == "CONFIRMED",
                    )
                ).all()
                for booking in bookings:
                    if status == ScheduleStatus.DELAYED.value or int(delay_minutes) > 0:
                        ntype = NotificationType.TRAIN_DELAY
                        title = f"Train {schedule.train.train_number} Delayed"
                        msg = (
                            f"Train {schedule.train.train_number} ({schedule.train.train_name}) on "
                            f"{schedule.journey_date.isoformat()} is delayed by {delay_minutes} minutes. "
                            f"{remarks}".strip()
                        )
                    else:
                        ntype = NotificationType.SCHEDULE_CHANGE
                        title = f"Schedule Update: Train {schedule.train.train_number}"
                        msg = (
                            f"Status for {schedule.train.train_number} on {schedule.journey_date.isoformat()} "
                            f"updated to {status}. {remarks}".strip()
                        )
                    self.notification_service.create_in_session(
                        session,
                        notification_type=ntype,
                        title=title,
                        message=msg,
                        passenger_id=booking.passenger_id,
                        recipient_contact=booking.contact_mobile,
                    )

            return schedule

    def list_schedules(
        self,
        journey_date: Optional[date] = None,
        train_id: Optional[int] = None,
        status: str = "",
    ) -> Sequence[ScheduleORM]:
        with self.db.session_scope() as session:
            return ScheduleRepository.list_schedules(
                session, journey_date=journey_date, train_id=train_id, status=status
            )

    def get_schedule_seat_map(
        self, schedule_id: int, travel_class: str = ""
    ) -> tuple[ScheduleORM, Sequence[SeatORM], Dict[str, Dict[str, int]]]:
        with self.db.session_scope() as session:
            schedule = ScheduleRepository.get_by_id(session, schedule_id)
            if not schedule:
                raise NotFoundError("Train schedule not found.")
            seats = SeatRepository.list_by_schedule(session, schedule_id, travel_class=travel_class)
            summary = SeatRepository.get_availability_summary(session, schedule_id)
            return schedule, seats, summary

    def block_or_unblock_seat(self, seat_id: int, block: bool) -> SeatORM:
        with self.db.session_scope() as session:
            seat = session.get(SeatORM, seat_id)
            if not seat:
                raise NotFoundError("Seat not found.")
            if seat.status == SeatStatus.BOOKED.value:
                raise ConflictError("Cannot modify a seat that is currently booked.")
            seat.status = SeatStatus.BLOCKED.value if block else SeatStatus.AVAILABLE.value
            session.flush()
            return seat

    # --- Train Search ---
    @staticmethod
    def calculate_class_fare(base_fare: float, multiplier: float) -> float:
        return round(float(base_fare) * float(multiplier), 2)

    @staticmethod
    def _format_duration(minutes: int) -> str:
        hrs, mins = divmod(minutes, 60)
        return f"{hrs}h {mins:02d}m"

    def search_trains(
        self,
        *,
        source_station_id: int,
        destination_station_id: int,
        journey_date: date,
        travel_class: str = "",
        sort_by: str = "departure",
        only_available: bool = False,
    ) -> List[TrainSearchResult]:
        if not source_station_id or not destination_station_id:
            raise ValidationError("Please select both source and destination stations.")
        if source_station_id == destination_station_id:
            raise ValidationError("Source and destination stations cannot be the same.")
        if journey_date < date.today():
            raise ValidationError("Journey date cannot be in the past.")
        if journey_date > date.today() + timedelta(days=120):
            raise ValidationError("Bookings are open up to 120 days in advance.")

        with self.db.session_scope() as session:
            src = StationRepository.get_by_id(session, source_station_id)
            dst = StationRepository.get_by_id(session, destination_station_id)
            if not src or not dst:
                raise ValidationError("Invalid source or destination station selected.")

            schedules = ScheduleRepository.search_matching_schedules(
                session,
                source_station_id=source_station_id,
                destination_station_id=destination_station_id,
                journey_date=journey_date,
            )

            day_abbr = journey_date.strftime("%a")
            results: List[TrainSearchResult] = []
            for sched in schedules:
                train = sched.train
                # Double-enforce operating day rule
                allowed_days = [d.strip() for d in train.operating_days.split(",") if d.strip()]
                if day_abbr not in allowed_days:
                    continue

                avail_summary = SeatRepository.get_availability_summary(session, sched.id)
                class_summary: Dict[str, Dict[str, object]] = {}
                for coach in train.coaches:
                    tclass = coach.travel_class
                    if tclass not in class_summary:
                        counts = avail_summary.get(tclass, {"AVAILABLE": 0, "BOOKED": 0, "BLOCKED": 0, "TOTAL": 0})
                        class_summary[tclass] = {
                            "available": counts["AVAILABLE"],
                            "total": counts["TOTAL"],
                            "fare": self.calculate_class_fare(train.base_fare, coach.fare_multiplier),
                        }

                target_class = travel_class if travel_class in class_summary else ""
                if travel_class and travel_class not in class_summary:
                    # Train does not have the requested travel class
                    continue

                if target_class:
                    avail_count = int(class_summary[target_class]["available"])
                    display_fare = float(class_summary[target_class]["fare"])
                else:
                    # Default to first available class or Sleeper
                    first_cls = next(iter(class_summary.keys()), TravelClass.SLEEPER.value)
                    target_class = first_cls
                    avail_count = sum(int(v["available"]) for v in class_summary.values())
                    display_fare = float(class_summary.get(first_cls, {}).get("fare", train.base_fare))

                if only_available and avail_count <= 0:
                    continue

                results.append(
                    TrainSearchResult(
                        schedule_id=sched.id,
                        schedule_code=sched.schedule_code,
                        train_id=train.id,
                        train_number=train.train_number,
                        train_name=train.train_name,
                        source_code=train.source_station.code,
                        source_name=train.source_station.name,
                        destination_code=train.destination_station.code,
                        destination_name=train.destination_station.name,
                        journey_date=sched.journey_date,
                        departure_datetime=sched.departure_datetime,
                        arrival_datetime=sched.arrival_datetime,
                        duration_minutes=train.duration_minutes,
                        duration_label=self._format_duration(train.duration_minutes),
                        schedule_status=sched.status,
                        delay_minutes=sched.delay_minutes,
                        selected_class=target_class,
                        available_seats=avail_count,
                        fare=display_fare,
                        class_summary=class_summary,
                    )
                )

            if sort_by == "fare":
                results.sort(key=lambda r: r.fare)
            elif sort_by == "duration":
                results.sort(key=lambda r: r.duration_minutes)
            elif sort_by == "availability":
                results.sort(key=lambda r: r.available_seats, reverse=True)
            else:
                results.sort(key=lambda r: r.departure_datetime)

            return results
