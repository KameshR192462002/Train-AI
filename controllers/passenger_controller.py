"""Passenger portal routes: Home, Search, Reservation, Bookings, Tickets, Notifications, Profile."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from controllers.security import passenger_required
from domain.enums import TravelClass, UserRole
from services.exceptions import AppError, ValidationError

passenger_bp = Blueprint("passenger", __name__)


def _parse_date(raw: str) -> Optional[date]:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValidationError("Invalid journey date format. Please pick a valid date.") from exc


@passenger_bp.route("/")
@passenger_bp.route("/home")
def home():
    if session.get("role") == UserRole.ADMIN.value:
        return redirect(url_for("admin.dashboard"))

    services = current_app.extensions["services"]
    stations = services.train.list_stations(active_only=True)
    default_date = (date.today() + timedelta(days=1)).isoformat()

    upcoming_bookings = []
    recent_notifications = []
    unread_count = 0
    if session.get("passenger_id"):
        pid = int(session["passenger_id"])
        all_bookings = services.reservation.list_passenger_bookings(pid)
        upcoming_bookings = [b for b in all_bookings if b.status == "CONFIRMED"][:4]
        recent_notifications = services.notification.list_for_passenger(pid)[:4]
        unread_count = services.notification.count_unread_for_passenger(pid)

    return render_template(
        "passenger/home.html",
        stations=stations,
        travel_classes=[tc.value for tc in TravelClass],
        default_date=default_date,
        min_date=date.today().isoformat(),
        upcoming_bookings=upcoming_bookings,
        recent_notifications=recent_notifications,
        unread_count=unread_count,
    )


@passenger_bp.route("/search", methods=["GET"])
def search():
    services = current_app.extensions["services"]
    stations = services.train.list_stations(active_only=True)
    default_date = (date.today() + timedelta(days=1)).isoformat()

    source_id = request.args.get("source_id", type=int)
    destination_id = request.args.get("destination_id", type=int)
    date_str = request.args.get("journey_date", "")
    travel_class = request.args.get("travel_class", "")
    sort_by = request.args.get("sort_by", "departure")
    only_available = request.args.get("only_available") == "1"

    results = []
    searched = False
    error_message = None

    if source_id or destination_id or date_str:
        searched = True
        try:
            jdate = _parse_date(date_str)
            if not jdate:
                raise ValidationError("Please select a journey date.")
            results = services.train.search_trains(
                source_station_id=source_id or 0,
                destination_station_id=destination_id or 0,
                journey_date=jdate,
                travel_class=travel_class,
                sort_by=sort_by,
                only_available=only_available,
            )
        except AppError as err:
            error_message = err.message
            flash(err.message, "error")

    return render_template(
        "passenger/search.html",
        stations=stations,
        travel_classes=[tc.value for tc in TravelClass],
        results=results,
        searched=searched,
        error_message=error_message,
        filters={
            "source_id": source_id,
            "destination_id": destination_id,
            "journey_date": date_str or default_date,
            "travel_class": travel_class,
            "sort_by": sort_by,
            "only_available": only_available,
        },
        min_date=date.today().isoformat(),
    )


@passenger_bp.route("/book/<int:schedule_id>", methods=["GET", "POST"])
@passenger_required
def book(schedule_id: int):
    services = current_app.extensions["services"]
    passenger_id = int(session["passenger_id"])
    passenger = services.passenger.get_passenger(passenger_id)

    selected_class = request.values.get("travel_class", "")
    try:
        schedule, seats, summary = services.train.get_schedule_seat_map(schedule_id)
    except AppError as err:
        flash(err.message, "error")
        return redirect(url_for("passenger.search"))

    # Build fare mapping per class
    class_options = {}
    for coach in schedule.train.coaches:
        if coach.travel_class not in class_options:
            counts = summary.get(coach.travel_class, {"AVAILABLE": 0, "TOTAL": 0})
            class_options[coach.travel_class] = {
                "fare": services.train.calculate_class_fare(
                    schedule.train.base_fare, coach.fare_multiplier
                ),
                "available": counts["AVAILABLE"],
                "total": counts["TOTAL"],
            }

    if not selected_class or selected_class not in class_options:
        selected_class = next(iter(class_options.keys()), TravelClass.SLEEPER.value)

    if request.method == "POST":
        travel_class = request.form.get("travel_class", selected_class)
        traveler_name = request.form.get("traveler_name", "")
        traveler_age_raw = request.form.get("traveler_age", "0")
        traveler_gender = request.form.get("traveler_gender", "Prefer not to say")
        contact_mobile = request.form.get("contact_mobile", "")
        preferred_seat_raw = request.form.get("preferred_seat_id", "")
        payment_method = request.form.get("payment_method", "SIMULATED_CARD")

        try:
            traveler_age = int(traveler_age_raw)
        except ValueError:
            traveler_age = 0

        preferred_seat_id = int(preferred_seat_raw) if preferred_seat_raw.isdigit() else None

        try:
            booking = services.reservation.create_booking(
                passenger_id=passenger_id,
                schedule_id=schedule_id,
                travel_class=travel_class,
                traveler_name=traveler_name,
                traveler_age=traveler_age,
                traveler_gender=traveler_gender,
                contact_mobile=contact_mobile,
                preferred_seat_id=preferred_seat_id,
                payment_method=payment_method,
            )
            flash(
                f"Booking confirmed! Booking ID: {booking.booking_code} · PNR: {booking.ticket.pnr_number}",
                "success",
            )
            return redirect(url_for("passenger.view_ticket", ticket_id=booking.ticket.id))
        except AppError as err:
            flash(err.message, "error")
            schedule, seats, summary = services.train.get_schedule_seat_map(schedule_id)

    filtered_seats = [s for s in seats if s.travel_class == selected_class]
    return render_template(
        "passenger/book.html",
        schedule=schedule,
        passenger=passenger,
        class_options=class_options,
        selected_class=selected_class,
        seats=filtered_seats,
    )


@passenger_bp.route("/bookings")
@passenger_required
def bookings():
    services = current_app.extensions["services"]
    pid = int(session["passenger_id"])
    all_bookings = services.reservation.list_passenger_bookings(pid)
    return render_template("passenger/bookings.html", bookings=all_bookings)


@passenger_bp.route("/bookings/<int:booking_id>/cancel", methods=["GET", "POST"])
@passenger_required
def cancel_booking(booking_id: int):
    services = current_app.extensions["services"]
    pid = int(session["passenger_id"])

    if request.method == "POST":
        reason = request.form.get("reason", "Passenger requested cancellation")
        try:
            cancellation = services.cancellation.cancel_booking(
                booking_id=booking_id,
                reason=reason,
                passenger_id=pid,
                cancelled_by_user_id=int(session["user_id"]),
            )
            flash(
                f"Ticket cancelled ({cancellation.cancellation_code}). "
                f"Refund of ₹{cancellation.refund_amount:.2f} queued ({cancellation.refund.refund_reference}).",
                "success",
            )
            return redirect(url_for("passenger.bookings"))
        except AppError as err:
            flash(err.message, "error")
            return redirect(url_for("passenger.bookings"))

    try:
        preview = services.cancellation.preview_cancellation(booking_id, passenger_id=pid)
    except AppError as err:
        flash(err.message, "error")
        return redirect(url_for("passenger.bookings"))

    return render_template("passenger/cancel_confirm.html", preview=preview)


@passenger_bp.route("/tickets")
@passenger_required
def tickets():
    services = current_app.extensions["services"]
    pid = int(session["passenger_id"])
    ticket_list = services.reservation.list_passenger_tickets(pid)
    return render_template("passenger/tickets.html", tickets=ticket_list)


@passenger_bp.route("/tickets/<int:ticket_id>")
@passenger_required
def view_ticket(ticket_id: int):
    services = current_app.extensions["services"]
    pid = int(session["passenger_id"])
    try:
        ticket = services.reservation.get_ticket_by_id(ticket_id, passenger_id=pid)
    except AppError as err:
        flash(err.message, "error")
        return redirect(url_for("passenger.tickets"))
    return render_template("passenger/ticket_detail.html", ticket=ticket)


@passenger_bp.route("/tickets/<int:ticket_id>/pdf")
@passenger_required
def download_ticket_pdf(ticket_id: int):
    services = current_app.extensions["services"]
    pid = int(session["passenger_id"])
    try:
        ticket = services.reservation.get_ticket_by_id(ticket_id, passenger_id=pid)
        pdf_bytes = services.pdf.generate_ticket_pdf(
            ticket, system_name=current_app.config.get("APP_NAME", "RailReserve AI")
        )
    except AppError as err:
        flash(err.message, "error")
        return redirect(url_for("passenger.tickets"))

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={ticket.pnr_number}.pdf"},
    )


@passenger_bp.route("/notifications", methods=["GET", "POST"])
@passenger_required
def notifications():
    services = current_app.extensions["services"]
    pid = int(session["passenger_id"])

    if request.method == "POST":
        action = request.form.get("action", "")
        if action == "mark_all_read":
            updated = services.notification.mark_all_read(pid)
            flash(f"Marked {updated} notifications as read.", "success")
        elif action == "mark_read":
            nid = request.form.get("notification_id", type=int)
            if nid:
                services.notification.mark_as_read(nid, pid)
        return redirect(url_for("passenger.notifications"))

    items = services.notification.list_for_passenger(pid)
    return render_template("passenger/notifications.html", notifications=items)


@passenger_bp.route("/profile", methods=["GET", "POST"])
@passenger_required
def profile():
    services = current_app.extensions["services"]
    pid = int(session["passenger_id"])
    uid = int(session["user_id"])

    if request.method == "POST":
        action = request.form.get("action", "update_profile")
        try:
            if action == "change_password":
                services.auth.change_password(
                    uid,
                    request.form.get("current_password", ""),
                    request.form.get("new_password", ""),
                    request.form.get("confirm_password", ""),
                )
                flash("Password updated successfully.", "success")
            else:
                updated = services.passenger.update_passenger(
                    pid,
                    full_name=request.form.get("full_name", ""),
                    email=request.form.get("email", ""),
                    mobile=request.form.get("mobile", ""),
                    address=request.form.get("address", ""),
                    date_of_birth=request.form.get("date_of_birth", ""),
                )
                session["display_name"] = updated.full_name
                flash("Profile updated successfully.", "success")
        except AppError as err:
            flash(err.message, "error")
        return redirect(url_for("passenger.profile"))

    passenger = services.passenger.get_passenger(pid)
    return render_template("passenger/profile.html", passenger=passenger)
