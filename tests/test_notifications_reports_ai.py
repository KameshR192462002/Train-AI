"""Tests for notifications, PDF generation, reports, and AI demand prediction."""

from __future__ import annotations

from datetime import date, timedelta

from domain.enums import ScheduleStatus, TravelClass


def test_notifications_delay_alert_and_mark_read(isolated_app):
    svc = isolated_app.extensions["services"]
    p = svc.passenger.list_passengers()[0]
    future_date = date.today() + timedelta(days=2)
    sched = svc.train.list_schedules(journey_date=future_date)[0]

    booking = svc.reservation.create_booking(
        passenger_id=p.id,
        schedule_id=sched.id,
        travel_class=TravelClass.SLEEPER.value,
        traveler_name=p.full_name,
        traveler_age=29,
        traveler_gender="Male",
        contact_mobile=p.mobile,
    )
    # Trigger delay notification
    svc.train.update_schedule(
        sched.id,
        status=ScheduleStatus.DELAYED.value,
        delay_minutes=45,
        remarks="Signal clearance delay",
    )

    notifs = svc.notification.list_for_passenger(p.id)
    assert any(n.notification_type == "BOOKING_CONFIRMED" for n in notifs)
    assert any(n.notification_type == "TRAIN_DELAY" for n in notifs)

    unread_before = svc.notification.count_unread_for_passenger(p.id)
    assert unread_before >= 2

    svc.notification.mark_as_read(notifs[0].id, p.id)
    assert svc.notification.count_unread_for_passenger(p.id) == unread_before - 1

    # PDF Ticket generation check
    ticket = svc.reservation.get_ticket_by_id(booking.ticket.id)
    pdf_bytes = svc.pdf.generate_ticket_pdf(ticket)
    assert pdf_bytes.startswith(b"%PDF")


def test_ai_baseline_when_sparse_and_ml_when_seeded(isolated_app, seeded_app):
    # Sparse DB uses transparent baseline rather than faking ML accuracy
    sparse_svc = isolated_app.extensions["services"]
    sparse_forecast = sparse_svc.ai.generate_forecast_and_recommendations()
    assert sparse_forecast.model_mode == "BASELINE_MOVING_AVERAGE"
    assert sparse_forecast.evaluation_metrics["available"] is False

    # Seeded DB has >= 20 observations -> Scikit-learn RandomForestRegressor trains & evaluates
    seeded_svc = seeded_app.extensions["services"]
    before_schedules = len(seeded_svc.train.list_schedules())
    ml_forecast = seeded_svc.ai.generate_forecast_and_recommendations(persist_predictions=True)
    after_schedules = len(seeded_svc.train.list_schedules())

    assert ml_forecast.model_mode == "SCIKIT_LEARN_RF"
    assert ml_forecast.evaluation_metrics["available"] is True
    assert "mae" in ml_forecast.evaluation_metrics
    assert ml_forecast.sample_booking_count > 0
    assert before_schedules == after_schedules  # Advisory only, never mutates schedules


def test_reports_csv_and_pdf_exports(seeded_app):
    svc = seeded_app.extensions["services"]
    for rtype in ("daily_bookings", "train_occupancy", "cancellations", "class_demand", "passenger_stats"):
        rep = svc.report.generate_report(report_type=rtype)
        assert len(rep["columns"]) > 0
        csv_bytes = svc.report.export_csv(rep)
        assert len(csv_bytes) > 0
        pdf_bytes = svc.pdf.generate_report_pdf(rep, title=rtype)
        assert pdf_bytes.startswith(b"%PDF")
