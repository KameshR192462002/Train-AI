"""JSON API endpoints for live seat inventory and notification badges."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, session

from controllers.security import login_required
from services.exceptions import AppError

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/schedules/<int:schedule_id>/availability", methods=["GET"])
def schedule_availability(schedule_id: int):
    services = current_app.extensions["services"]
    try:
        schedule, seats, summary = services.train.get_schedule_seat_map(schedule_id)
    except AppError as err:
        return jsonify({"error": err.message}), err.status_code

    return jsonify(
        {
            "schedule_id": schedule.id,
            "schedule_code": schedule.schedule_code,
            "status": schedule.status,
            "summary": summary,
            "seats": [
                {
                    "id": s.id,
                    "coach_code": s.coach_code,
                    "seat_number": s.seat_number,
                    "travel_class": s.travel_class,
                    "berth_type": s.berth_type,
                    "status": s.status,
                }
                for s in seats
            ],
        }
    )


@api_bp.route("/notifications/unread-count", methods=["GET"])
@login_required
def unread_notifications_count():
    services = current_app.extensions["services"]
    pid = session.get("passenger_id")
    if not pid:
        return jsonify({"unread_count": 0})
    return jsonify({"unread_count": services.notification.count_unread_for_passenger(int(pid))})
