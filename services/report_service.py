"""Real database-backed analytics, dashboard KPIs, and reporting service."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select

from database.engine import DatabaseManager
from database.orm_models import (
    BookingORM,
    CancellationORM,
    PassengerORM,
    RefundORM,
    ScheduleORM,
    SeatORM,
    TicketORM,
    TrainORM,
)
from domain.enums import BookingStatus, RefundStatus, TicketStatus


class ReportService:
    """Computes live administrative KPIs and filterable, sortable reports from SQLite."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_dashboard_metrics(self) -> Dict[str, Any]:
        today = date.today()
        today_start = datetime.combine(today, datetime.min.time())
        today_end = today_start + timedelta(days=1)

        with self.db.session_scope() as session:
            total_passengers = int(session.scalar(select(func.count(PassengerORM.id))) or 0)
            total_trains = int(session.scalar(select(func.count(TrainORM.id))) or 0)
            total_bookings = int(session.scalar(select(func.count(BookingORM.id))) or 0)
            todays_bookings = int(
                session.scalar(
                    select(func.count(BookingORM.id)).where(
                        BookingORM.booked_at >= today_start,
                        BookingORM.booked_at < today_end,
                    )
                )
                or 0
            )
            confirmed_tickets = int(
                session.scalar(
                    select(func.count(TicketORM.id)).where(
                        TicketORM.status == TicketStatus.CONFIRMED.value
                    )
                )
                or 0
            )
            cancelled_tickets = int(
                session.scalar(
                    select(func.count(TicketORM.id)).where(
                        TicketORM.status == TicketStatus.CANCELLED.value
                    )
                )
                or 0
            )
            pending_refunds = int(
                session.scalar(
                    select(func.count(RefundORM.id)).where(
                        RefundORM.status == RefundStatus.PENDING.value
                    )
                )
                or 0
            )

            gross_revenue = float(
                session.scalar(
                    select(func.coalesce(func.sum(BookingORM.total_fare), 0.0)).where(
                        BookingORM.status == BookingStatus.CONFIRMED.value
                    )
                )
                or 0.0
            )
            cancellation_fees = float(
                session.scalar(
                    select(func.coalesce(func.sum(CancellationORM.cancellation_charge), 0.0))
                )
                or 0.0
            )
            overall_revenue = round(gross_revenue + cancellation_fees, 2)

            # Booking trends (last 14 days by journey/booking date)
            cutoff = today - timedelta(days=13)
            bookings = session.scalars(
                select(BookingORM).where(BookingORM.booked_at >= datetime.combine(cutoff, datetime.min.time()))
            ).all()
            trend_map: Dict[str, int] = {
                (cutoff + timedelta(days=i)).isoformat(): 0 for i in range(14)
            }
            for b in bookings:
                key = b.booked_at.date().isoformat()
                if key in trend_map:
                    trend_map[key] += 1

            # Class-wise occupancy from actual SeatORM rows
            seat_rows = session.execute(
                select(SeatORM.travel_class, SeatORM.status, func.count(SeatORM.id)).group_by(
                    SeatORM.travel_class, SeatORM.status
                )
            ).all()
            class_stats: Dict[str, Dict[str, int]] = {}
            for tclass, status, cnt in seat_rows:
                entry = class_stats.setdefault(tclass, {"BOOKED": 0, "AVAILABLE": 0, "TOTAL": 0})
                if status == "BOOKED":
                    entry["BOOKED"] += int(cnt)
                elif status == "AVAILABLE":
                    entry["AVAILABLE"] += int(cnt)
                entry["TOTAL"] += int(cnt)

            class_occupancy = []
            for tclass, vals in class_stats.items():
                pct = round((vals["BOOKED"] / vals["TOTAL"]) * 100, 1) if vals["TOTAL"] else 0.0
                class_occupancy.append(
                    {
                        "travel_class": tclass,
                        "booked": vals["BOOKED"],
                        "total": vals["TOTAL"],
                        "occupancy_pct": pct,
                    }
                )

            # Train status overview
            train_status_rows = session.execute(
                select(TrainORM.status, func.count(TrainORM.id)).group_by(TrainORM.status)
            ).all()
            train_status_overview = {row[0]: int(row[1]) for row in train_status_rows}

            recent_bookings = session.scalars(
                select(BookingORM).order_by(BookingORM.booked_at.desc()).limit(8)
            ).all()
            # Force-load relationships needed in templates
            for rb in recent_bookings:
                _ = rb.schedule.train.train_number
                _ = rb.ticket

            recent_cancellations = session.scalars(
                select(CancellationORM).order_by(CancellationORM.cancelled_at.desc()).limit(6)
            ).all()
            for rc in recent_cancellations:
                _ = rc.booking.schedule.train.train_number
                _ = rc.refund

            return {
                "kpis": {
                    "total_passengers": total_passengers,
                    "total_trains": total_trains,
                    "total_bookings": total_bookings,
                    "todays_bookings": todays_bookings,
                    "confirmed_tickets": confirmed_tickets,
                    "cancelled_tickets": cancelled_tickets,
                    "pending_refunds": pending_refunds,
                    "overall_revenue": overall_revenue,
                },
                "booking_trend": {
                    "labels": list(trend_map.keys()),
                    "counts": list(trend_map.values()),
                },
                "class_occupancy": class_occupancy,
                "train_status_overview": train_status_overview,
                "recent_bookings": recent_bookings,
                "recent_cancellations": recent_cancellations,
            }

    def generate_report(
        self,
        *,
        report_type: str = "daily_bookings",
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        search: str = "",
        sort_by: str = "date_desc",
    ) -> Dict[str, Any]:
        """Generate structured rows + columns + summary from real database records."""
        start_dt = datetime.combine(start_date, datetime.min.time()) if start_date else None
        end_dt = datetime.combine(end_date + timedelta(days=1), datetime.min.time()) if end_date else None
        q = (search or "").strip().lower()

        with self.db.session_scope() as session:
            columns: List[str] = []
            rows: List[Dict[str, Any]] = []
            summary: Dict[str, Any] = {}

            if report_type in ("daily_bookings", "monthly_bookings", "revenue"):
                stmt = select(BookingORM).order_by(BookingORM.booked_at.desc())
                if start_dt:
                    stmt = stmt.where(BookingORM.booked_at >= start_dt)
                if end_dt:
                    stmt = stmt.where(BookingORM.booked_at < end_dt)
                bookings = session.scalars(stmt).all()

                grouped: Dict[str, Dict[str, Any]] = {}
                for b in bookings:
                    train = b.schedule.train
                    if q and q not in train.train_number.lower() and q not in train.train_name.lower() and q not in b.travel_class.lower():
                        continue
                    period = (
                        b.booked_at.strftime("%Y-%m")
                        if report_type == "monthly_bookings"
                        else b.booked_at.date().isoformat()
                    )
                    bucket = grouped.setdefault(
                        period,
                        {"period": period, "bookings": 0, "confirmed": 0, "cancelled": 0, "revenue": 0.0},
                    )
                    bucket["bookings"] += 1
                    if b.status == BookingStatus.CONFIRMED.value:
                        bucket["confirmed"] += 1
                        bucket["revenue"] = round(bucket["revenue"] + b.total_fare, 2)
                    elif b.status == BookingStatus.CANCELLED.value:
                        bucket["cancelled"] += 1
                        if b.cancellation:
                            bucket["revenue"] = round(
                                bucket["revenue"] + b.cancellation.cancellation_charge, 2
                            )

                columns = ["Period", "Total Bookings", "Confirmed", "Cancelled", "Net Revenue (₹)"]
                rows = [
                    {
                        "Period": v["period"],
                        "Total Bookings": v["bookings"],
                        "Confirmed": v["confirmed"],
                        "Cancelled": v["cancelled"],
                        "Net Revenue (₹)": f"{v['revenue']:.2f}",
                        "_sort_val": v["revenue"],
                    }
                    for v in grouped.values()
                ]
                summary = {
                    "total_records": sum(v["bookings"] for v in grouped.values()),
                    "total_revenue": round(sum(v["revenue"] for v in grouped.values()), 2),
                }

            elif report_type == "train_occupancy":
                schedules = session.scalars(select(ScheduleORM).order_by(ScheduleORM.journey_date.asc())).all()
                columns = ["Schedule Code", "Train", "Journey Date", "Booked Seats", "Total Seats", "Occupancy %"]
                for s in schedules:
                    if start_date and s.journey_date < start_date:
                        continue
                    if end_date and s.journey_date > end_date:
                        continue
                    train_label = f"{s.train.train_number} {s.train.train_name}"
                    if q and q not in train_label.lower() and q not in s.schedule_code.lower():
                        continue
                    total_seats = len(s.seats)
                    booked = sum(1 for seat in s.seats if seat.status == "BOOKED")
                    pct = round((booked / total_seats) * 100, 1) if total_seats else 0.0
                    rows.append(
                        {
                            "Schedule Code": s.schedule_code,
                            "Train": train_label,
                            "Journey Date": s.journey_date.isoformat(),
                            "Booked Seats": booked,
                            "Total Seats": total_seats,
                            "Occupancy %": f"{pct:.1f}%",
                            "_sort_val": pct,
                        }
                    )
                summary = {"total_schedules": len(rows)}

            elif report_type in ("cancellations", "refunds"):
                cancels = session.scalars(select(CancellationORM).order_by(CancellationORM.cancelled_at.desc())).all()
                columns = [
                    "Cancellation Code",
                    "Booking Code",
                    "Train",
                    "Cancel Fee (₹)",
                    "Refund Amount (₹)",
                    "Refund Status",
                    "Cancelled At",
                ]
                for c in cancels:
                    if start_dt and c.cancelled_at < start_dt:
                        continue
                    if end_dt and c.cancelled_at >= end_dt:
                        continue
                    tlabel = f"{c.booking.schedule.train.train_number} {c.booking.schedule.train.train_name}"
                    rstatus = c.refund.status if c.refund else "N/A"
                    if q and q not in c.cancellation_code.lower() and q not in tlabel.lower() and q not in rstatus.lower():
                        continue
                    rows.append(
                        {
                            "Cancellation Code": c.cancellation_code,
                            "Booking Code": c.booking.booking_code,
                            "Train": tlabel,
                            "Cancel Fee (₹)": f"{c.cancellation_charge:.2f}",
                            "Refund Amount (₹)": f"{c.refund_amount:.2f}",
                            "Refund Status": rstatus,
                            "Cancelled At": c.cancelled_at.strftime("%Y-%m-%d %H:%M"),
                            "_sort_val": c.refund_amount,
                        }
                    )
                summary = {
                    "total_cancellations": len(rows),
                    "total_refunds": round(sum(float(r["Refund Amount (₹)"]) for r in rows), 2),
                }

            elif report_type == "class_demand":
                bookings = session.scalars(select(BookingORM)).all()
                grouped_cls: Dict[str, Dict[str, Any]] = {}
                for b in bookings:
                    if start_dt and b.booked_at < start_dt:
                        continue
                    if end_dt and b.booked_at >= end_dt:
                        continue
                    if q and q not in b.travel_class.lower():
                        continue
                    entry = grouped_cls.setdefault(
                        b.travel_class, {"bookings": 0, "confirmed": 0, "revenue": 0.0}
                    )
                    entry["bookings"] += 1
                    if b.status == BookingStatus.CONFIRMED.value:
                        entry["confirmed"] += 1
                        entry["revenue"] = round(entry["revenue"] + b.total_fare, 2)
                columns = ["Travel Class", "Total Bookings", "Confirmed", "Revenue (₹)"]
                rows = [
                    {
                        "Travel Class": k,
                        "Total Bookings": v["bookings"],
                        "Confirmed": v["confirmed"],
                        "Revenue (₹)": f"{v['revenue']:.2f}",
                        "_sort_val": v["bookings"],
                    }
                    for k, v in grouped_cls.items()
                ]
                summary = {"classes_covered": len(rows)}

            elif report_type == "passenger_stats":
                passengers = session.scalars(select(PassengerORM).order_by(PassengerORM.registered_at.desc())).all()
                columns = ["Passenger ID", "Full Name", "Email", "Status", "Total Bookings", "Confirmed Bookings"]
                for p in passengers:
                    if q and q not in p.full_name.lower() and q not in p.passenger_code.lower() and q not in p.email.lower():
                        continue
                    total_b = len(p.bookings)
                    conf_b = sum(1 for b in p.bookings if b.status == BookingStatus.CONFIRMED.value)
                    rows.append(
                        {
                            "Passenger ID": p.passenger_code,
                            "Full Name": p.full_name,
                            "Email": p.email,
                            "Status": p.status,
                            "Total Bookings": total_b,
                            "Confirmed Bookings": conf_b,
                            "_sort_val": total_b,
                        }
                    )
                summary = {"total_passengers": len(rows)}

            if sort_by == "value_desc":
                rows.sort(key=lambda r: r.get("_sort_val", 0), reverse=True)
            elif sort_by == "value_asc":
                rows.sort(key=lambda r: r.get("_sort_val", 0))

            for r in rows:
                r.pop("_sort_val", None)

            return {
                "report_type": report_type,
                "columns": columns,
                "rows": rows,
                "summary": summary,
            }

    @staticmethod
    def export_csv(report_data: Dict[str, Any]) -> bytes:
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=report_data["columns"])
        writer.writeheader()
        for row in report_data["rows"]:
            writer.writerow(row)
        return output.getvalue().encode("utf-8-sig")
