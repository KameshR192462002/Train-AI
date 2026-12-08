"""Idempotent realistic sample data and safe administrator seed setup."""

from __future__ import annotations

import os
import random
import uuid
from datetime import date, datetime, time, timedelta
from typing import Dict, List

from sqlalchemy import func, select
from werkzeug.security import generate_password_hash

from database.engine import DatabaseManager
from database.orm_models import (
    AdministratorORM,
    BookingORM,
    CancellationORM,
    CoachORM,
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
from domain.enums import (
    AccountStatus,
    BookingStatus,
    NotificationType,
    PaymentStatus,
    RefundStatus,
    ScheduleStatus,
    SeatStatus,
    TicketStatus,
    TrainStatus,
    TravelClass,
    UserRole,
)
from services.train_service import _berth_type_for_seat


def seed_database(db: DatabaseManager, include_sample_history: bool = True) -> None:
    """Populate initial admin, stations, trains, schedules, and sample booking history if empty."""
    with db.session_scope() as session:
        # 1. Seed Administrator from environment variables (safe academic demo setup)
        admin_email = os.getenv("RAILRESERVE_ADMIN_EMAIL", "admin@railreserve.local").strip().lower()
        admin_password = os.getenv("RAILRESERVE_ADMIN_PASSWORD", "Admin@Rail2026!")
        admin_name = os.getenv("RAILRESERVE_ADMIN_NAME", "System Administrator")
        admin_dept = os.getenv("RAILRESERVE_ADMIN_DEPARTMENT", "Operations & Scheduling")

        existing_admin = session.scalar(select(UserORM).where(UserORM.email == admin_email))
        if not existing_admin:
            admin_user = UserORM(
                email=admin_email,
                password_hash=generate_password_hash(admin_password, method="scrypt"),
                role=UserRole.ADMIN.value,
                status=AccountStatus.ACTIVE.value,
            )
            session.add(admin_user)
            session.flush()
            session.add(
                AdministratorORM(
                    user_id=admin_user.id,
                    admin_code="ADM-2026-001",
                    full_name=admin_name,
                    email=admin_email,
                    mobile="9000000001",
                    department=admin_dept,
                )
            )

        # Skip infrastructure seeding if stations already exist
        station_count = int(session.scalar(select(func.count(StationORM.id))) or 0)
        if station_count > 0:
            return

        # 2. Seed Realistic Railway Stations
        station_specs = [
            ("MAS", "MGR Chennai Central", "Chennai", "Tamil Nadu"),
            ("SBC", "KSR Bengaluru City", "Bengaluru", "Karnataka"),
            ("MYS", "Mysuru Junction", "Mysuru", "Karnataka"),
            ("HYB", "Hyderabad Deccan", "Hyderabad", "Telangana"),
            ("CBE", "Coimbatore Junction", "Coimbatore", "Tamil Nadu"),
            ("MDU", "Madurai Junction", "Madurai", "Tamil Nadu"),
            ("CSTM", "Mumbai CSMT", "Mumbai", "Maharashtra"),
            ("PUNE", "Pune Junction", "Pune", "Maharashtra"),
            ("NDLS", "New Delhi", "New Delhi", "Delhi"),
            ("KPD", "Katpadi Junction", "Vellore", "Tamil Nadu"),
        ]
        stations: Dict[str, StationORM] = {}
        for code, name, city, state in station_specs:
            st = StationORM(code=code, name=name, city=city, state=state, is_active=True)
            session.add(st)
            stations[code] = st
        session.flush()

        # 3. Seed Sample Passengers (clearly marked demo accounts)
        demo_pw = os.getenv("RAILRESERVE_DEMO_PASSENGER_PASSWORD", "Passenger@2026")
        sample_passengers_data = [
            ("PAS-2026-DEMO01", "Aarav Menon", "aarav.demo@railreserve.local", "9876543210", "Indiranagar, Bengaluru"),
            ("PAS-2026-DEMO02", "Priya Krishnan", "priya.demo@railreserve.local", "9876543211", "Adyar, Chennai"),
            ("PAS-2026-DEMO03", "Rohan Deshmukh", "rohan.demo@railreserve.local", "9876543212", "Kothrud, Pune"),
            ("PAS-2026-DEMO04", "Ananya Rao", "ananya.demo@railreserve.local", "9876543213", "Banjara Hills, Hyderabad"),
        ]
        passengers: List[PassengerORM] = []
        for code, name, email, mobile, addr in sample_passengers_data:
            u = UserORM(
                email=email,
                password_hash=generate_password_hash(demo_pw, method="scrypt"),
                role=UserRole.PASSENGER.value,
                status=AccountStatus.ACTIVE.value,
            )
            session.add(u)
            session.flush()
            p = PassengerORM(
                user_id=u.id,
                passenger_code=code,
                full_name=name,
                email=email,
                mobile=mobile,
                address=addr,
                status=AccountStatus.ACTIVE.value,
            )
            session.add(p)
            passengers.append(p)
        session.flush()

        # 4. Seed Trains, Routes, and Coaches
        train_specs = [
            {
                "number": "12607",
                "name": "Lalbagh Express",
                "src": "MAS",
                "dst": "SBC",
                "dep": time(6, 30),
                "arr": time(12, 15),
                "dur": 345,
                "days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
                "fare": 320.0,
                "dist": 362.0,
                "stops": [("MAS", None, time(6, 30), 0.0, 0), ("KPD", time(8, 25), time(8, 30), 130.0, 5), ("SBC", time(12, 15), None, 362.0, 0)],
                "coaches": [
                    ("C1", TravelClass.CHAIR_CAR.value, 20, 1.6),
                    ("S1", TravelClass.SLEEPER.value, 24, 1.0),
                    ("B1", TravelClass.AC_3_TIER.value, 16, 2.1),
                    ("A1", TravelClass.AC_2_TIER.value, 12, 3.0),
                ],
            },
            {
                "number": "12007",
                "name": "Shatabdi Express",
                "src": "MAS",
                "dst": "SBC",
                "dep": time(17, 30),
                "arr": time(22, 30),
                "dur": 300,
                "days": "Mon,Tue,Thu,Fri,Sat,Sun",
                "fare": 420.0,
                "dist": 362.0,
                "stops": [("MAS", None, time(17, 30), 0.0, 0), ("KPD", time(19, 10), time(19, 12), 130.0, 2), ("SBC", time(22, 30), None, 362.0, 0)],
                "coaches": [
                    ("C1", TravelClass.CHAIR_CAR.value, 24, 1.7),
                    ("H1", TravelClass.AC_FIRST_CLASS.value, 10, 4.4),
                ],
            },
            {
                "number": "12673",
                "name": "Cheran Superfast",
                "src": "MAS",
                "dst": "CBE",
                "dep": time(22, 0),
                "arr": time(6, 0),
                "dur": 480,
                "days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
                "fare": 380.0,
                "dist": 496.0,
                "stops": [("MAS", None, time(22, 0), 0.0, 0), ("KPD", time(23, 55), time(23, 58), 130.0, 3), ("CBE", time(6, 0), None, 496.0, 0)],
                "coaches": [
                    ("S1", TravelClass.SLEEPER.value, 24, 1.0),
                    ("B1", TravelClass.AC_3_TIER.value, 16, 2.1),
                    ("A1", TravelClass.AC_2_TIER.value, 12, 3.0),
                    ("H1", TravelClass.AC_FIRST_CLASS.value, 8, 4.6),
                ],
            },
            {
                "number": "12785",
                "name": "Kacheguda Express",
                "src": "SBC",
                "dst": "HYB",
                "dep": time(18, 20),
                "arr": time(6, 10),
                "dur": 710,
                "days": "Mon,Wed,Fri,Sat,Sun",
                "fare": 460.0,
                "dist": 615.0,
                "stops": [("SBC", None, time(18, 20), 0.0, 0), ("HYB", time(6, 10), None, 615.0, 0)],
                "coaches": [
                    ("S1", TravelClass.SLEEPER.value, 24, 1.0),
                    ("B1", TravelClass.AC_3_TIER.value, 16, 2.1),
                    ("A1", TravelClass.AC_2_TIER.value, 12, 3.0),
                ],
            },
            {
                "number": "12124",
                "name": "Deccan Queen",
                "src": "PUNE",
                "dst": "CSTM",
                "dep": time(7, 15),
                "arr": time(10, 25),
                "dur": 190,
                "days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
                "fare": 240.0,
                "dist": 192.0,
                "stops": [("PUNE", None, time(7, 15), 0.0, 0), ("CSTM", time(10, 25), None, 192.0, 0)],
                "coaches": [
                    ("C1", TravelClass.CHAIR_CAR.value, 24, 1.6),
                    ("B1", TravelClass.AC_3_TIER.value, 16, 2.1),
                ],
            },
            {
                "number": "12637",
                "name": "Pandian Express",
                "src": "MAS",
                "dst": "MDU",
                "dep": time(21, 40),
                "arr": time(5, 30),
                "dur": 470,
                "days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
                "fare": 370.0,
                "dist": 492.0,
                "stops": [("MAS", None, time(21, 40), 0.0, 0), ("MDU", time(5, 30), None, 492.0, 0)],
                "coaches": [
                    ("S1", TravelClass.SLEEPER.value, 24, 1.0),
                    ("B1", TravelClass.AC_3_TIER.value, 16, 2.1),
                    ("A1", TravelClass.AC_2_TIER.value, 12, 3.0),
                ],
            },
        ]

        trains: List[TrainORM] = []
        for spec in train_specs:
            src_st = stations[spec["src"]]
            dst_st = stations[spec["dst"]]
            tr = TrainORM(
                train_number=spec["number"],
                train_name=spec["name"],
                source_station_id=src_st.id,
                destination_station_id=dst_st.id,
                route_summary=f"{src_st.city} ({src_st.code}) -> {dst_st.city} ({dst_st.code})",
                departure_time=spec["dep"],
                arrival_time=spec["arr"],
                duration_minutes=spec["dur"],
                operating_days=spec["days"],
                base_fare=spec["fare"],
                distance_km=spec["dist"],
                status=TrainStatus.ACTIVE.value,
            )
            session.add(tr)
            session.flush()

            for idx, (st_code, arr_t, dep_t, dist_km, halt) in enumerate(spec["stops"], start=1):
                session.add(
                    TrainRouteORM(
                        train_id=tr.id,
                        station_id=stations[st_code].id,
                        stop_order=idx,
                        arrival_time=arr_t,
                        departure_time=dep_t,
                        distance_km=dist_km,
                        halt_minutes=halt,
                    )
                )

            for c_code, t_cls, total_seats, mult in spec["coaches"]:
                session.add(
                    CoachORM(
                        train_id=tr.id,
                        coach_code=c_code,
                        travel_class=t_cls,
                        total_seats=total_seats,
                        fare_multiplier=mult,
                    )
                )
            session.flush()
            trains.append(tr)

        # 5. Create schedules from -7 days to +10 days for operating days
        today = date.today()
        rng = random.Random(42)
        all_schedules: List[ScheduleORM] = []
        for day_offset in range(-7, 11):
            jdate = today + timedelta(days=day_offset)
            day_abbr = jdate.strftime("%a")
            for tr in trains:
                if day_abbr not in tr.operating_days.split(","):
                    continue
                dep_dt = datetime.combine(jdate, tr.departure_time)
                arr_dt = dep_dt + timedelta(minutes=tr.duration_minutes)
                status = (
                    ScheduleStatus.COMPLETED.value
                    if day_offset < 0
                    else ScheduleStatus.SCHEDULED.value
                )
                sched = ScheduleORM(
                    schedule_code=f"SCH-{tr.train_number}-{jdate.strftime('%Y%m%d')}",
                    train_id=tr.id,
                    journey_date=jdate,
                    departure_datetime=dep_dt,
                    arrival_datetime=arr_dt,
                    status=status,
                    delay_minutes=0,
                    remarks="On schedule" if status == ScheduleStatus.SCHEDULED.value else "Completed trip",
                )
                session.add(sched)
                session.flush()

                # Materialize seats
                coaches = session.scalars(select(CoachORM).where(CoachORM.train_id == tr.id)).all()
                for coach in coaches:
                    for seat_num in range(1, coach.total_seats + 1):
                        session.add(
                            SeatORM(
                                schedule_id=sched.id,
                                coach_id=coach.id,
                                coach_code=coach.coach_code,
                                seat_number=seat_num,
                                travel_class=coach.travel_class,
                                berth_type=_berth_type_for_seat(coach.travel_class, seat_num),
                                status=SeatStatus.AVAILABLE.value,
                            )
                        )
                session.flush()
                all_schedules.append(sched)

        if not include_sample_history:
            return

        # 6. Seed realistic historical & upcoming sample bookings (clearly flagged is_sample_data=True)
        for sched in all_schedules:
            is_friday_or_weekend = sched.journey_date.weekday() in (4, 5, 6)
            is_popular_route = sched.train.train_number in ("12607", "12007")
            coaches = session.scalars(select(CoachORM).where(CoachORM.train_id == sched.train_id)).all()

            for coach in coaches:
                seats = session.scalars(
                    select(SeatORM)
                    .where(
                        SeatORM.schedule_id == sched.id,
                        SeatORM.coach_id == coach.id,
                        SeatORM.status == SeatStatus.AVAILABLE.value,
                    )
                    .order_by(SeatORM.seat_number.asc())
                ).all()
                if not seats:
                    continue

                # Higher occupancy on MAS->SBC and Fri-Sun for realistic AI demand patterns
                base_ratio = 0.55 if is_popular_route else 0.28
                if is_friday_or_weekend:
                    base_ratio += 0.25
                if coach.travel_class in (TravelClass.AC_3_TIER.value, TravelClass.CHAIR_CAR.value):
                    base_ratio += 0.10
                target_bookings = min(len(seats) - 2, max(1, int(len(seats) * min(0.88, base_ratio))))

                fare = round(sched.train.base_fare * coach.fare_multiplier, 2)
                for i in range(target_bookings):
                    seat = seats[i]
                    seat.status = SeatStatus.BOOKED.value
                    p = passengers[(i + sched.id) % len(passengers)]
                    booked_dt = datetime.combine(
                        min(today, sched.journey_date) - timedelta(days=rng.randint(0, 3)),
                        time(rng.randint(8, 21), rng.randint(0, 59)),
                    )
                    b = BookingORM(
                        booking_code=f"BKG-SMP-{uuid.uuid4().hex[:6].upper()}",
                        passenger_id=p.id,
                        schedule_id=sched.id,
                        travel_class=coach.travel_class,
                        passenger_name_snapshot=p.full_name,
                        passenger_age=rng.randint(22, 58),
                        passenger_gender=rng.choice(["Male", "Female"]),
                        contact_mobile=p.mobile,
                        total_fare=fare,
                        status=BookingStatus.CONFIRMED.value,
                        booking_source="SAMPLE_SEED",
                        is_sample_data=True,
                        booked_at=booked_dt,
                    )
                    session.add(b)
                    session.flush()

                    session.add(
                        PaymentORM(
                            payment_reference=f"PAY-SMP-{uuid.uuid4().hex[:8].upper()}",
                            booking_id=b.id,
                            amount=fare,
                            payment_method="SIMULATED_CARD",
                            status=PaymentStatus.PAID.value,
                            paid_at=booked_dt,
                        )
                    )
                    session.add(
                        TicketORM(
                            pnr_number=f"PNR{uuid.uuid4().hex[:8].upper()}",
                            booking_id=b.id,
                            schedule_id=sched.id,
                            seat_id=seat.id,
                            passenger_id=p.id,
                            coach_code=seat.coach_code,
                            seat_number=seat.seat_number,
                            travel_class=coach.travel_class,
                            fare=fare,
                            status=TicketStatus.CONFIRMED.value,
                            issued_at=booked_dt,
                        )
                    )

        session.flush()

        # 7. Seed 2 sample cancellations & 1 pending refund for dashboard realism
        sample_bookings = session.scalars(
            select(BookingORM).where(BookingORM.status == BookingStatus.CONFIRMED.value).limit(2)
        ).all()
        for idx, b in enumerate(sample_bookings):
            if not b.ticket:
                continue
            b.status = BookingStatus.CANCELLED.value
            b.ticket.status = TicketStatus.CANCELLED.value
            seat = session.get(SeatORM, b.ticket.seat_id)
            if seat:
                seat.status = SeatStatus.AVAILABLE.value
            charge = round(b.total_fare * 0.25, 2)
            refund_amt = round(b.total_fare - charge, 2)
            c = CancellationORM(
                cancellation_code=f"CNL-SMP-{idx+1:03d}",
                booking_id=b.id,
                ticket_id=b.ticket.id,
                reason="Sample schedule change cancellation",
                cancellation_charge=charge,
                refund_amount=refund_amt,
                cancelled_at=datetime.now() - timedelta(days=1),
            )
            session.add(c)
            session.flush()
            r_status = RefundStatus.PENDING.value if idx == 0 else RefundStatus.PROCESSED.value
            session.add(
                RefundORM(
                    refund_reference=f"RFD-SMP-{idx+1:04d}",
                    cancellation_id=c.id,
                    booking_id=b.id,
                    amount=refund_amt,
                    status=r_status,
                    processed_at=None if idx == 0 else datetime.now(),
                    notes="Sample seeded refund record",
                )
            )

        # 8. Seed initial welcome notifications for demo passenger
        first_p = passengers[0]
        session.add(
            NotificationORM(
                notification_code=f"NTF-SMP-{uuid.uuid4().hex[:8].upper()}",
                passenger_id=first_p.id,
                user_id=first_p.user_id,
                notification_type=NotificationType.JOURNEY_REMINDER.value,
                title="Upcoming Journey Reminder",
                message="Sample reminder: Please arrive 20 minutes prior to departure with valid photo ID.",
                is_read=False,
                delivery_status="DELIVERED",
                channel="IN_APP",
            )
        )
        session.flush()
