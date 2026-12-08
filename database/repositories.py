"""Repository layer abstracting SQLAlchemy queries and persistence operations."""

from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Optional, Sequence

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from database.orm_models import (
    AdministratorORM,
    BookingORM,
    CancellationORM,
    CoachORM,
    DemandPredictionORM,
    NotificationORM,
    PassengerORM,
    PaymentORM,
    RefundORM,
    ScheduleORM,
    SeatORM,
    StationORM,
    TicketORM,
    TrainORM,
    TrainRouteORM,
    UserORM,
)


class UserRepository:
    @staticmethod
    def get_by_email(session: Session, email: str) -> Optional[UserORM]:
        return session.scalar(select(UserORM).where(func.lower(UserORM.email) == email.strip().lower()))

    @staticmethod
    def get_by_id(session: Session, user_id: int) -> Optional[UserORM]:
        return session.get(UserORM, user_id)

    @staticmethod
    def create(session: Session, user: UserORM) -> UserORM:
        session.add(user)
        session.flush()
        return user


class PassengerRepository:
    @staticmethod
    def get_by_id(session: Session, passenger_id: int) -> Optional[PassengerORM]:
        return session.get(PassengerORM, passenger_id)

    @staticmethod
    def get_by_user_id(session: Session, user_id: int) -> Optional[PassengerORM]:
        return session.scalar(select(PassengerORM).where(PassengerORM.user_id == user_id))

    @staticmethod
    def get_by_email(session: Session, email: str) -> Optional[PassengerORM]:
        return session.scalar(
            select(PassengerORM).where(func.lower(PassengerORM.email) == email.strip().lower())
        )

    @staticmethod
    def get_by_mobile(session: Session, mobile: str) -> Optional[PassengerORM]:
        return session.scalar(select(PassengerORM).where(PassengerORM.mobile == mobile.strip()))

    @staticmethod
    def search(
        session: Session, query: str = "", status: str = ""
    ) -> Sequence[PassengerORM]:
        stmt = select(PassengerORM).order_by(PassengerORM.registered_at.desc())
        if query:
            like = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    PassengerORM.full_name.ilike(like),
                    PassengerORM.email.ilike(like),
                    PassengerORM.mobile.ilike(like),
                    PassengerORM.passenger_code.ilike(like),
                )
            )
        if status:
            stmt = stmt.where(PassengerORM.status == status)
        return session.scalars(stmt).all()

    @staticmethod
    def count_all(session: Session) -> int:
        return int(session.scalar(select(func.count(PassengerORM.id))) or 0)


class AdministratorRepository:
    @staticmethod
    def get_by_user_id(session: Session, user_id: int) -> Optional[AdministratorORM]:
        return session.scalar(select(AdministratorORM).where(AdministratorORM.user_id == user_id))


class StationRepository:
    @staticmethod
    def list_all(session: Session, active_only: bool = False) -> Sequence[StationORM]:
        stmt = select(StationORM).order_by(StationORM.name.asc())
        if active_only:
            stmt = stmt.where(StationORM.is_active.is_(True))
        return session.scalars(stmt).all()

    @staticmethod
    def get_by_id(session: Session, station_id: int) -> Optional[StationORM]:
        return session.get(StationORM, station_id)

    @staticmethod
    def get_by_code(session: Session, code: str) -> Optional[StationORM]:
        return session.scalar(
            select(StationORM).where(func.upper(StationORM.code) == code.strip().upper())
        )


class TrainRepository:
    @staticmethod
    def list_all(session: Session, query: str = "", status: str = "") -> Sequence[TrainORM]:
        stmt = (
            select(TrainORM)
            .options(
                joinedload(TrainORM.source_station),
                joinedload(TrainORM.destination_station),
                selectinload(TrainORM.coaches),
                selectinload(TrainORM.route_stops).joinedload(TrainRouteORM.station),
            )
            .order_by(TrainORM.train_number.asc())
        )
        if query:
            like = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(TrainORM.train_number.ilike(like), TrainORM.train_name.ilike(like))
            )
        if status:
            stmt = stmt.where(TrainORM.status == status)
        return session.scalars(stmt).unique().all()

    @staticmethod
    def get_by_id(session: Session, train_id: int) -> Optional[TrainORM]:
        stmt = (
            select(TrainORM)
            .options(
                joinedload(TrainORM.source_station),
                joinedload(TrainORM.destination_station),
                selectinload(TrainORM.coaches),
                selectinload(TrainORM.route_stops).joinedload(TrainRouteORM.station),
            )
            .where(TrainORM.id == train_id)
        )
        return session.scalar(stmt)

    @staticmethod
    def get_by_number(session: Session, train_number: str) -> Optional[TrainORM]:
        return session.scalar(
            select(TrainORM).where(func.upper(TrainORM.train_number) == train_number.strip().upper())
        )


class ScheduleRepository:
    @staticmethod
    def get_by_id(session: Session, schedule_id: int) -> Optional[ScheduleORM]:
        stmt = (
            select(ScheduleORM)
            .options(
                joinedload(ScheduleORM.train).joinedload(TrainORM.source_station),
                joinedload(ScheduleORM.train).joinedload(TrainORM.destination_station),
                joinedload(ScheduleORM.train).selectinload(TrainORM.coaches),
                joinedload(ScheduleORM.train)
                .selectinload(TrainORM.route_stops)
                .joinedload(TrainRouteORM.station),
            )
            .where(ScheduleORM.id == schedule_id)
        )
        return session.scalar(stmt)

    @staticmethod
    def list_schedules(
        session: Session,
        journey_date: Optional[date] = None,
        train_id: Optional[int] = None,
        status: str = "",
    ) -> Sequence[ScheduleORM]:
        stmt = (
            select(ScheduleORM)
            .options(
                joinedload(ScheduleORM.train).joinedload(TrainORM.source_station),
                joinedload(ScheduleORM.train).joinedload(TrainORM.destination_station),
                joinedload(ScheduleORM.train).selectinload(TrainORM.coaches),
            )
            .order_by(ScheduleORM.journey_date.asc(), ScheduleORM.departure_datetime.asc())
        )
        if journey_date:
            stmt = stmt.where(ScheduleORM.journey_date == journey_date)
        if train_id:
            stmt = stmt.where(ScheduleORM.train_id == train_id)
        if status:
            stmt = stmt.where(ScheduleORM.status == status)
        return session.scalars(stmt).unique().all()

    @staticmethod
    def search_matching_schedules(
        session: Session,
        source_station_id: int,
        destination_station_id: int,
        journey_date: date,
    ) -> Sequence[ScheduleORM]:
        stmt = (
            select(ScheduleORM)
            .join(TrainORM, ScheduleORM.train_id == TrainORM.id)
            .options(
                joinedload(ScheduleORM.train).joinedload(TrainORM.source_station),
                joinedload(ScheduleORM.train).joinedload(TrainORM.destination_station),
                joinedload(ScheduleORM.train).selectinload(TrainORM.coaches),
                joinedload(ScheduleORM.train)
                .selectinload(TrainORM.route_stops)
                .joinedload(TrainRouteORM.station),
            )
            .where(
                ScheduleORM.journey_date == journey_date,
                TrainORM.status == "ACTIVE",
                ScheduleORM.status.in_(["SCHEDULED", "DELAYED"]),
            )
            .order_by(ScheduleORM.departure_datetime.asc())
        )
        candidates = session.scalars(stmt).unique().all()
        matched: List[ScheduleORM] = []
        for sched in candidates:
            train = sched.train
            if (
                train.source_station_id == source_station_id
                and train.destination_station_id == destination_station_id
            ):
                matched.append(sched)
                continue
            # Also match trains whose route stops include source before destination
            stops = sorted(train.route_stops, key=lambda s: s.stop_order)
            stop_map = {s.station_id: s.stop_order for s in stops}
            if (
                source_station_id in stop_map
                and destination_station_id in stop_map
                and stop_map[source_station_id] < stop_map[destination_station_id]
            ):
                matched.append(sched)
        return matched


class SeatRepository:
    @staticmethod
    def list_by_schedule(
        session: Session, schedule_id: int, travel_class: str = ""
    ) -> Sequence[SeatORM]:
        stmt = (
            select(SeatORM)
            .where(SeatORM.schedule_id == schedule_id)
            .order_by(SeatORM.coach_code.asc(), SeatORM.seat_number.asc())
        )
        if travel_class:
            stmt = stmt.where(SeatORM.travel_class == travel_class)
        return session.scalars(stmt).all()

    @staticmethod
    def get_availability_summary(session: Session, schedule_id: int) -> Dict[str, Dict[str, int]]:
        rows = session.execute(
            select(SeatORM.travel_class, SeatORM.status, func.count(SeatORM.id))
            .where(SeatORM.schedule_id == schedule_id)
            .group_by(SeatORM.travel_class, SeatORM.status)
        ).all()
        summary: Dict[str, Dict[str, int]] = {}
        for tclass, status, cnt in rows:
            bucket = summary.setdefault(
                tclass, {"AVAILABLE": 0, "BOOKED": 0, "BLOCKED": 0, "TOTAL": 0}
            )
            bucket[status] = int(cnt)
            bucket["TOTAL"] += int(cnt)
        return summary

    @staticmethod
    def find_first_available_seat(
        session: Session, schedule_id: int, travel_class: str
    ) -> Optional[SeatORM]:
        return session.scalar(
            select(SeatORM)
            .where(
                SeatORM.schedule_id == schedule_id,
                SeatORM.travel_class == travel_class,
                SeatORM.status == "AVAILABLE",
            )
            .order_by(SeatORM.coach_code.asc(), SeatORM.seat_number.asc())
            .limit(1)
        )

    @staticmethod
    def atomic_claim_seat(session: Session, seat_id: int, schedule_id: int) -> bool:
        """Conditionally update seat from AVAILABLE -> BOOKED atomically."""
        result = session.execute(
            update(SeatORM)
            .where(
                SeatORM.id == seat_id,
                SeatORM.schedule_id == schedule_id,
                SeatORM.status == "AVAILABLE",
            )
            .values(status="BOOKED")
        )
        return result.rowcount == 1

    @staticmethod
    def release_seat(session: Session, seat_id: int) -> bool:
        result = session.execute(
            update(SeatORM)
            .where(SeatORM.id == seat_id, SeatORM.status == "BOOKED")
            .values(status="AVAILABLE")
        )
        return result.rowcount == 1


class BookingRepository:
    @staticmethod
    def get_by_id(session: Session, booking_id: int) -> Optional[BookingORM]:
        stmt = (
            select(BookingORM)
            .options(
                joinedload(BookingORM.passenger),
                joinedload(BookingORM.schedule).joinedload(ScheduleORM.train).joinedload(TrainORM.source_station),
                joinedload(BookingORM.schedule).joinedload(ScheduleORM.train).joinedload(TrainORM.destination_station),
                joinedload(BookingORM.ticket),
                joinedload(BookingORM.payment),
                joinedload(BookingORM.cancellation).joinedload(CancellationORM.refund),
            )
            .where(BookingORM.id == booking_id)
        )
        return session.scalar(stmt)

    @staticmethod
    def get_by_code(session: Session, booking_code: str) -> Optional[BookingORM]:
        stmt = (
            select(BookingORM)
            .options(
                joinedload(BookingORM.passenger),
                joinedload(BookingORM.schedule).joinedload(ScheduleORM.train),
                joinedload(BookingORM.ticket),
                joinedload(BookingORM.payment),
                joinedload(BookingORM.cancellation).joinedload(CancellationORM.refund),
            )
            .where(BookingORM.booking_code == booking_code)
        )
        return session.scalar(stmt)

    @staticmethod
    def list_by_passenger(session: Session, passenger_id: int) -> Sequence[BookingORM]:
        stmt = (
            select(BookingORM)
            .options(
                joinedload(BookingORM.schedule).joinedload(ScheduleORM.train).joinedload(TrainORM.source_station),
                joinedload(BookingORM.schedule).joinedload(ScheduleORM.train).joinedload(TrainORM.destination_station),
                joinedload(BookingORM.ticket),
                joinedload(BookingORM.payment),
                joinedload(BookingORM.cancellation).joinedload(CancellationORM.refund),
            )
            .where(BookingORM.passenger_id == passenger_id)
            .order_by(BookingORM.booked_at.desc())
        )
        return session.scalars(stmt).unique().all()

    @staticmethod
    def list_all(
        session: Session, query: str = "", status: str = "", limit: int = 200
    ) -> Sequence[BookingORM]:
        stmt = (
            select(BookingORM)
            .options(
                joinedload(BookingORM.passenger),
                joinedload(BookingORM.schedule).joinedload(ScheduleORM.train).joinedload(TrainORM.source_station),
                joinedload(BookingORM.schedule).joinedload(ScheduleORM.train).joinedload(TrainORM.destination_station),
                joinedload(BookingORM.ticket),
                joinedload(BookingORM.payment),
                joinedload(BookingORM.cancellation).joinedload(CancellationORM.refund),
            )
            .order_by(BookingORM.booked_at.desc())
            .limit(limit)
        )
        if status:
            stmt = stmt.where(BookingORM.status == status)
        if query:
            like = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    BookingORM.booking_code.ilike(like),
                    BookingORM.passenger_name_snapshot.ilike(like),
                )
            )
        return session.scalars(stmt).unique().all()


class TicketRepository:
    @staticmethod
    def get_by_pnr(session: Session, pnr_number: str) -> Optional[TicketORM]:
        stmt = (
            select(TicketORM)
            .options(
                joinedload(TicketORM.booking).joinedload(BookingORM.passenger),
                joinedload(TicketORM.booking)
                .joinedload(BookingORM.schedule)
                .joinedload(ScheduleORM.train)
                .joinedload(TrainORM.source_station),
                joinedload(TicketORM.booking)
                .joinedload(BookingORM.schedule)
                .joinedload(ScheduleORM.train)
                .joinedload(TrainORM.destination_station),
                joinedload(TicketORM.seat),
            )
            .where(TicketORM.pnr_number == pnr_number)
        )
        return session.scalar(stmt)

    @staticmethod
    def get_by_id(session: Session, ticket_id: int) -> Optional[TicketORM]:
        stmt = (
            select(TicketORM)
            .options(
                joinedload(TicketORM.booking).joinedload(BookingORM.passenger),
                joinedload(TicketORM.booking)
                .joinedload(BookingORM.schedule)
                .joinedload(ScheduleORM.train)
                .joinedload(TrainORM.source_station),
                joinedload(TicketORM.booking)
                .joinedload(BookingORM.schedule)
                .joinedload(ScheduleORM.train)
                .joinedload(TrainORM.destination_station),
                joinedload(TicketORM.seat),
            )
            .where(TicketORM.id == ticket_id)
        )
        return session.scalar(stmt)

    @staticmethod
    def list_by_passenger(session: Session, passenger_id: int) -> Sequence[TicketORM]:
        stmt = (
            select(TicketORM)
            .options(
                joinedload(TicketORM.booking)
                .joinedload(BookingORM.schedule)
                .joinedload(ScheduleORM.train)
                .joinedload(TrainORM.source_station),
                joinedload(TicketORM.booking)
                .joinedload(BookingORM.schedule)
                .joinedload(ScheduleORM.train)
                .joinedload(TrainORM.destination_station),
                joinedload(TicketORM.seat),
            )
            .where(TicketORM.passenger_id == passenger_id)
            .order_by(TicketORM.issued_at.desc())
        )
        return session.scalars(stmt).unique().all()


class CancellationRefundRepository:
    @staticmethod
    def list_cancellations(session: Session, status: str = "") -> Sequence[CancellationORM]:
        stmt = (
            select(CancellationORM)
            .options(
                joinedload(CancellationORM.booking).joinedload(BookingORM.passenger),
                joinedload(CancellationORM.booking).joinedload(BookingORM.ticket),
                joinedload(CancellationORM.booking)
                .joinedload(BookingORM.schedule)
                .joinedload(ScheduleORM.train),
                joinedload(CancellationORM.refund),
            )
            .order_by(CancellationORM.cancelled_at.desc())
        )
        items = session.scalars(stmt).unique().all()
        if status:
            return [c for c in items if c.refund and c.refund.status == status]
        return items

    @staticmethod
    def get_refund_by_id(session: Session, refund_id: int) -> Optional[RefundORM]:
        return session.get(RefundORM, refund_id)


class NotificationRepository:
    @staticmethod
    def list_for_passenger(
        session: Session, passenger_id: int, unread_only: bool = False
    ) -> Sequence[NotificationORM]:
        stmt = (
            select(NotificationORM)
            .where(NotificationORM.passenger_id == passenger_id)
            .order_by(NotificationORM.sent_at.desc())
        )
        if unread_only:
            stmt = stmt.where(NotificationORM.is_read.is_(False))
        return session.scalars(stmt).all()

    @staticmethod
    def list_all(session: Session, limit: int = 100) -> Sequence[NotificationORM]:
        return session.scalars(
            select(NotificationORM).order_by(NotificationORM.sent_at.desc()).limit(limit)
        ).all()

    @staticmethod
    def count_unread_for_passenger(session: Session, passenger_id: int) -> int:
        return int(
            session.scalar(
                select(func.count(NotificationORM.id)).where(
                    NotificationORM.passenger_id == passenger_id,
                    NotificationORM.is_read.is_(False),
                )
            )
            or 0
        )


class DemandPredictionRepository:
    @staticmethod
    def list_recent(session: Session, limit: int = 50) -> Sequence[DemandPredictionORM]:
        return session.scalars(
            select(DemandPredictionORM).order_by(DemandPredictionORM.created_at.desc()).limit(limit)
        ).all()
