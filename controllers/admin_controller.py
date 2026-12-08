"""Administrator portal routes covering all 11 admin modules."""

from __future__ import annotations

from datetime import date, timedelta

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

from controllers.security import admin_required
from database.schema_init import CURRENT_SCHEMA_VERSION
from domain.enums import AccountStatus, ScheduleStatus, TrainStatus, TravelClass
from services.exceptions import AppError

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    services = current_app.extensions["services"]
    metrics = services.report.get_dashboard_metrics()
    return render_template("admin/dashboard.html", metrics=metrics)


@admin_bp.route("/passengers", methods=["GET", "POST"])
@admin_required
def passengers():
    services = current_app.extensions["services"]
    if request.method == "POST":
        action = request.form.get("action", "")
        try:
            if action == "create":
                p = services.passenger.create_passenger_admin(
                    full_name=request.form.get("full_name", ""),
                    email=request.form.get("email", ""),
                    mobile=request.form.get("mobile", ""),
                    password=request.form.get("password", ""),
                    address=request.form.get("address", ""),
                )
                flash(f"Passenger {p.passenger_code} created successfully.", "success")
            elif action == "update":
                pid = int(request.form.get("passenger_id", 0))
                services.passenger.update_passenger(
                    pid,
                    full_name=request.form.get("full_name", ""),
                    email=request.form.get("email", ""),
                    mobile=request.form.get("mobile", ""),
                    address=request.form.get("address", ""),
                )
                flash("Passenger profile updated.", "success")
            elif action == "toggle_status":
                pid = int(request.form.get("passenger_id", 0))
                target = request.form.get("target_status", AccountStatus.INACTIVE.value)
                services.passenger.set_status(pid, target)
                flash(f"Passenger status updated to {target}.", "success")
        except AppError as err:
            flash(err.message, "error")
        return redirect(url_for("admin.passengers"))

    q = request.args.get("q", "")
    status = request.args.get("status", "")
    passenger_list = services.passenger.list_passengers(query=q, status=status)
    return render_template(
        "admin/passengers.html", passengers=passenger_list, q=q, status=status
    )


@admin_bp.route("/trains", methods=["GET", "POST"])
@admin_required
def trains():
    services = current_app.extensions["services"]
    if request.method == "POST":
        action = request.form.get("action", "")
        try:
            if action == "create_station":
                st = services.train.create_station(
                    code=request.form.get("code", ""),
                    name=request.form.get("name", ""),
                    city=request.form.get("city", ""),
                    state=request.form.get("state", ""),
                )
                flash(f"Station {st.code} ({st.name}) added.", "success")
            elif action == "create_train":
                days = request.form.getlist("operating_days")
                tr = services.train.create_train(
                    train_number=request.form.get("train_number", ""),
                    train_name=request.form.get("train_name", ""),
                    source_station_id=int(request.form.get("source_station_id", 0)),
                    destination_station_id=int(request.form.get("destination_station_id", 0)),
                    departure_time_str=request.form.get("departure_time", "06:00"),
                    arrival_time_str=request.form.get("arrival_time", "12:00"),
                    operating_days=days,
                    base_fare=float(request.form.get("base_fare", 300)),
                    distance_km=float(request.form.get("distance_km", 300)),
                    route_summary=request.form.get("route_summary", ""),
                    overnight=request.form.get("overnight") == "1",
                )
                flash(f"Train {tr.train_number} {tr.train_name} created with default coaches.", "success")
            elif action == "update_train":
                tid = int(request.form.get("train_id", 0))
                days = request.form.getlist("operating_days")
                services.train.update_train(
                    tid,
                    train_name=request.form.get("train_name", ""),
                    source_station_id=int(request.form.get("source_station_id", 0)),
                    destination_station_id=int(request.form.get("destination_station_id", 0)),
                    departure_time_str=request.form.get("departure_time", "06:00"),
                    arrival_time_str=request.form.get("arrival_time", "12:00"),
                    operating_days=days,
                    base_fare=float(request.form.get("base_fare", 300)),
                    distance_km=float(request.form.get("distance_km", 300)),
                    route_summary=request.form.get("route_summary", ""),
                    status=request.form.get("status", TrainStatus.ACTIVE.value),
                    overnight=request.form.get("overnight") == "1",
                )
                flash("Train details updated.", "success")
            elif action == "toggle_train_status":
                tid = int(request.form.get("train_id", 0))
                target = request.form.get("target_status", TrainStatus.INACTIVE.value)
                services.train.set_train_status(tid, target)
                flash(f"Train status set to {target}.", "success")
        except (AppError, ValueError) as err:
            msg = err.message if isinstance(err, AppError) else "Please check numeric and station inputs."
            flash(msg, "error")
        return redirect(url_for("admin.trains"))

    q = request.args.get("q", "")
    status = request.args.get("status", "")
    train_list = services.train.list_trains(query=q, status=status)
    stations = services.train.list_stations()
    return render_template(
        "admin/trains.html",
        trains=train_list,
        stations=stations,
        q=q,
        status=status,
        days=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        train_statuses=[s.value for s in TrainStatus],
    )


@admin_bp.route("/schedules", methods=["GET", "POST"])
@admin_required
def schedules():
    services = current_app.extensions["services"]
    if request.method == "POST":
        action = request.form.get("action", "")
        try:
            if action == "create_schedule":
                jdate = date.fromisoformat(request.form.get("journey_date", ""))
                sched = services.train.create_schedule(
                    train_id=int(request.form.get("train_id", 0)),
                    journey_date=jdate,
                    status=request.form.get("status", ScheduleStatus.SCHEDULED.value),
                    delay_minutes=int(request.form.get("delay_minutes", 0)),
                    remarks=request.form.get("remarks", ""),
                )
                flash(f"Schedule {sched.schedule_code} created with full seat inventory.", "success")
            elif action == "update_schedule":
                sid = int(request.form.get("schedule_id", 0))
                services.train.update_schedule(
                    sid,
                    status=request.form.get("status", ScheduleStatus.SCHEDULED.value),
                    delay_minutes=int(request.form.get("delay_minutes", 0)),
                    remarks=request.form.get("remarks", ""),
                )
                flash("Schedule updated and affected passengers notified.", "success")
        except (AppError, ValueError) as err:
            msg = err.message if isinstance(err, AppError) else "Invalid schedule date or parameters."
            flash(msg, "error")
        return redirect(url_for("admin.schedules"))

    date_filter_str = request.args.get("journey_date", "")
    train_id_filter = request.args.get("train_id", type=int)
    jdate_filter = None
    if date_filter_str:
        try:
            jdate_filter = date.fromisoformat(date_filter_str)
        except ValueError:
            flash("Invalid date filter ignored.", "warning")

    schedule_list = services.train.list_schedules(
        journey_date=jdate_filter, train_id=train_id_filter
    )
    trains = services.train.list_trains(status=TrainStatus.ACTIVE.value)
    return render_template(
        "admin/schedules.html",
        schedules=schedule_list,
        trains=trains,
        schedule_statuses=[s.value for s in ScheduleStatus],
        default_date=(date.today() + timedelta(days=1)).isoformat(),
        filters={"journey_date": date_filter_str, "train_id": train_id_filter},
    )


@admin_bp.route("/seats", methods=["GET", "POST"])
@admin_required
def seats():
    services = current_app.extensions["services"]
    if request.method == "POST":
        seat_id = int(request.form.get("seat_id", 0))
        block = request.form.get("block") == "1"
        schedule_id = request.form.get("schedule_id", type=int)
        travel_class = request.form.get("travel_class", "")
        try:
            services.train.block_or_unblock_seat(seat_id, block=block)
            flash("Seat status updated.", "success")
        except AppError as err:
            flash(err.message, "error")
        return redirect(url_for("admin.seats", schedule_id=schedule_id, travel_class=travel_class))

    schedules_list = services.train.list_schedules()
    selected_schedule_id = request.args.get("schedule_id", type=int)
    if not selected_schedule_id and schedules_list:
        upcoming = [s for s in schedules_list if s.journey_date >= date.today()]
        selected_schedule_id = (upcoming[0] if upcoming else schedules_list[0]).id

    selected_class = request.args.get("travel_class", "")
    schedule = None
    seat_rows = []
    summary = {}
    if selected_schedule_id:
        try:
            schedule, seat_rows, summary = services.train.get_schedule_seat_map(
                selected_schedule_id, travel_class=selected_class
            )
        except AppError as err:
            flash(err.message, "error")

    return render_template(
        "admin/seats.html",
        schedules=schedules_list,
        schedule=schedule,
        seats=seat_rows,
        summary=summary,
        selected_schedule_id=selected_schedule_id,
        selected_class=selected_class,
        travel_classes=[tc.value for tc in TravelClass],
    )


@admin_bp.route("/reservations")
@admin_required
def reservations():
    services = current_app.extensions["services"]
    q = request.args.get("q", "")
    status = request.args.get("status", "")
    bookings = services.reservation.list_all_bookings(query=q, status=status)
    return render_template("admin/reservations.html", bookings=bookings, q=q, status=status)


@admin_bp.route("/reservations/ticket/<int:ticket_id>")
@admin_required
def admin_view_ticket(ticket_id: int):
    services = current_app.extensions["services"]
    try:
        ticket = services.reservation.get_ticket_by_id(ticket_id)
    except AppError as err:
        flash(err.message, "error")
        return redirect(url_for("admin.reservations"))
    return render_template("passenger/ticket_detail.html", ticket=ticket, is_admin_view=True)


@admin_bp.route("/cancellations", methods=["GET", "POST"])
@admin_required
def cancellations():
    services = current_app.extensions["services"]
    if request.method == "POST":
        refund_id = int(request.form.get("refund_id", 0))
        target_status = request.form.get("target_status", "PROCESSED")
        notes = request.form.get("notes", "")
        try:
            services.cancellation.update_refund_status(refund_id, target_status, notes=notes)
            flash(f"Refund updated to {target_status}.", "success")
        except AppError as err:
            flash(err.message, "error")
        return redirect(url_for("admin.cancellations"))

    refund_status = request.args.get("refund_status", "")
    items = services.cancellation.list_cancellations(refund_status=refund_status)
    return render_template(
        "admin/cancellations.html", cancellations=items, refund_status=refund_status
    )


@admin_bp.route("/notifications", methods=["GET", "POST"])
@admin_required
def notifications():
    services = current_app.extensions["services"]
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        message = request.form.get("message", "").strip()
        ntype = request.form.get("notification_type", "SYSTEM_ALERT")
        if not title or not message:
            flash("Title and message are required for a broadcast alert.", "error")
        else:
            passengers = services.passenger.list_passengers(status="ACTIVE")
            cnt = services.notification.broadcast_to_passengers(
                passenger_ids=[p.id for p in passengers],
                notification_type=ntype,
                title=title,
                message=message,
            )
            flash(f"Broadcast delivered to {cnt} active passengers (In-App + Mock Email/SMS).", "success")
        return redirect(url_for("admin.notifications"))

    recent = services.notification.list_all_recent(limit=100)
    return render_template("admin/notifications.html", notifications=recent)


@admin_bp.route("/ai-analytics", methods=["GET", "POST"])
@admin_required
def ai_analytics():
    services = current_app.extensions["services"]
    horizon = request.values.get("horizon", 7, type=int) or 7
    persist = request.method == "POST"
    forecast = services.ai.generate_forecast_and_recommendations(
        horizon_days=horizon, persist_predictions=persist
    )
    if persist:
        flash("Demand predictions refreshed and snapshot saved to database.", "success")
    return render_template("admin/ai_analytics.html", forecast=forecast, horizon=horizon)


@admin_bp.route("/reports")
@admin_required
def reports():
    services = current_app.extensions["services"]
    report_type = request.args.get("report_type", "daily_bookings")
    start_str = request.args.get("start_date", "")
    end_str = request.args.get("end_date", "")
    search = request.args.get("q", "")
    sort_by = request.args.get("sort_by", "date_desc")
    export_fmt = request.args.get("export", "")

    start_d = date.fromisoformat(start_str) if start_str else None
    end_d = date.fromisoformat(end_str) if end_str else None

    data = services.report.generate_report(
        report_type=report_type,
        start_date=start_d,
        end_date=end_d,
        search=search,
        sort_by=sort_by,
    )

    if export_fmt == "csv":
        csv_bytes = services.report.export_csv(data)
        return Response(
            csv_bytes,
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={report_type}_report.csv"},
        )
    if export_fmt == "pdf":
        title = report_type.replace("_", " ").title()
        pdf_bytes = services.pdf.generate_report_pdf(data, title=title)
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={report_type}_report.pdf"},
        )

    return render_template(
        "admin/reports.html",
        report=data,
        filters={
            "report_type": report_type,
            "start_date": start_str,
            "end_date": end_str,
            "q": search,
            "sort_by": sort_by,
        },
    )


@admin_bp.route("/settings", methods=["GET", "POST"])
@admin_required
def settings():
    services = current_app.extensions["services"]
    if request.method == "POST":
        try:
            services.auth.change_password(
                int(session["user_id"]),
                request.form.get("current_password", ""),
                request.form.get("new_password", ""),
                request.form.get("confirm_password", ""),
            )
            flash("Administrator password updated successfully.", "success")
        except AppError as err:
            flash(err.message, "error")
        return redirect(url_for("admin.settings"))

    return render_template(
        "admin/settings.html",
        schema_version=CURRENT_SCHEMA_VERSION,
        app_env=current_app.config.get("ENV", "development"),
        db_path=str(current_app.config.get("DB_PATH", "")),
        session_minutes=int(current_app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() // 60),
    )
