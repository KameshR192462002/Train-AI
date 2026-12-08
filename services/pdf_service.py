"""PDF generation service for digital railway tickets and administrative reports."""

from __future__ import annotations

import io
from typing import Any, Dict

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from database.orm_models import TicketORM


class PDFService:
    """Generates clean Apple-inspired PDF tickets and tabular reports via ReportLab."""

    @staticmethod
    def generate_ticket_pdf(ticket: TicketORM, system_name: str = "RailReserve AI") -> bytes:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=16 * mm,
            bottomMargin=16 * mm,
        )
        styles = getSampleStyleSheet()
        booking = ticket.booking
        schedule = booking.schedule
        train = schedule.train
        passenger = booking.passenger

        elements = []
        elements.append(Paragraph(f"<b>{system_name} · Electronic Railway Ticket</b>", styles["Title"]))
        elements.append(Spacer(1, 6))

        meta_table = Table(
            [
                ["PNR / Ticket ID", ticket.pnr_number, "Booking ID", booking.booking_code],
                ["Booking Status", ticket.status, "Travel Class", ticket.travel_class],
                ["Passenger Name", booking.passenger_name_snapshot, "Passenger ID", passenger.passenger_code],
                ["Age / Gender", f"{booking.passenger_age} / {booking.passenger_gender}", "Contact Mobile", booking.contact_mobile],
            ],
            colWidths=[35 * mm, 52 * mm, 35 * mm, 52 * mm],
        )
        meta_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F5F5F7")),
                    ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F5F5F7")),
                    ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1D1D1F")),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E5EA")),
                    ("PADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        elements.append(meta_table)
        elements.append(Spacer(1, 14))

        journey_table = Table(
            [
                ["Train", f"{train.train_number} · {train.train_name}", "Journey Date", schedule.journey_date.isoformat()],
                ["From", f"{train.source_station.name} ({train.source_station.code})", "To", f"{train.destination_station.name} ({train.destination_station.code})"],
                ["Departure", schedule.departure_datetime.strftime("%d %b %Y, %H:%M"), "Arrival", schedule.arrival_datetime.strftime("%d %b %Y, %H:%M")],
                ["Coach & Seat", f"Coach {ticket.coach_code} · Seat {ticket.seat_number}", "Total Fare", f"INR {ticket.fare:.2f}"],
            ],
            colWidths=[35 * mm, 52 * mm, 35 * mm, 52 * mm],
        )
        journey_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F5F5F7")),
                    ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F5F5F7")),
                    ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1D1D1F")),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E5EA")),
                    ("PADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        elements.append(journey_table)
        elements.append(Spacer(1, 16))
        elements.append(
            Paragraph(
                "Please carry a valid government photo ID during travel. Generated electronically by RailReserve AI.",
                styles["Normal"],
            )
        )

        doc.build(elements)
        return buffer.getvalue()

    @staticmethod
    def generate_report_pdf(report_data: Dict[str, Any], title: str) -> bytes:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=14 * mm,
            rightMargin=14 * mm,
            topMargin=14 * mm,
            bottomMargin=14 * mm,
        )
        styles = getSampleStyleSheet()
        elements = [Paragraph(f"<b>RailReserve AI · {title}</b>", styles["Title"]), Spacer(1, 8)]

        cols = report_data["columns"]
        if not cols or not report_data["rows"]:
            elements.append(Paragraph("No matching records found for the selected filters.", styles["Normal"]))
        else:
            table_data = [cols] + [[str(row.get(c, "")) for c in cols] for row in report_data["rows"]]
            col_width = (182 * mm) / max(1, len(cols))
            table = Table(table_data, colWidths=[col_width] * len(cols), repeatRows=1)
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E5EA")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F5F7")]),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            elements.append(table)

        doc.build(elements)
        return buffer.getvalue()
