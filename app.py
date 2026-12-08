"""Flask Application Factory wiring all architectural layers together."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from flask import Flask, render_template, session

from ai.demand_predictor import DemandPredictor
from config import Config
from controllers import admin_bp, api_bp, auth_bp, passenger_bp
from controllers.security import get_csrf_token, verify_csrf_token
from database import DatabaseManager, initialize_schema
from database.seed import seed_database
from notifications import NotificationService
from services import (
    AuthService,
    CancellationService,
    PDFService,
    PassengerService,
    ReportService,
    ReservationService,
    TrainService,
)


@dataclass
class ServiceContainer:
    db: DatabaseManager
    notification: NotificationService
    auth: AuthService
    passenger: PassengerService
    train: TrainService
    reservation: ReservationService
    cancellation: CancellationService
    report: ReportService
    pdf: PDFService
    ai: DemandPredictor


def create_app(config_class: type[Config] = Config, *, auto_seed: bool = True) -> Flask:
    app = Flask(
        __name__,
        template_folder="presentation/templates",
        static_folder="presentation/static",
    )
    app.config.from_object(config_class)

    db = DatabaseManager(app.config["SQLALCHEMY_DATABASE_URI"])
    initialize_schema(db)
    if auto_seed:
        seed_database(db, include_sample_history=True)

    notification_svc = NotificationService(db)
    services = ServiceContainer(
        db=db,
        notification=notification_svc,
        auth=AuthService(db, notification_svc),
        passenger=PassengerService(db, notification_svc),
        train=TrainService(db, notification_svc),
        reservation=ReservationService(db, notification_svc),
        cancellation=CancellationService(db, notification_svc),
        report=ReportService(db),
        pdf=PDFService(),
        ai=DemandPredictor(db),
    )
    app.extensions["services"] = services

    app.register_blueprint(auth_bp)
    app.register_blueprint(passenger_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)

    @app.before_request
    def _csrf_protect() -> None:
        verify_csrf_token()

    @app.context_processor
    def inject_globals():
        unread = 0
        pid: Optional[int] = session.get("passenger_id")
        if pid:
            try:
                unread = services.notification.count_unread_for_passenger(int(pid))
            except Exception:
                unread = 0
        return {
            "app_name": app.config.get("APP_NAME", "RailReserve AI"),
            "csrf_token": get_csrf_token,
            "unread_notifications_count": unread,
        }

    @app.errorhandler(403)
    def handle_403(err):
        return (
            render_template(
                "errors/error.html",
                status_code=403,
                error_title="Access Forbidden",
                error_message=getattr(err, "description", "You do not have permission to perform this action."),
            ),
            403,
        )

    @app.errorhandler(404)
    def handle_404(_err):
        return (
            render_template(
                "errors/error.html",
                status_code=404,
                error_title="Page Not Found",
                error_message="The requested page or record could not be located.",
            ),
            404,
        )

    @app.errorhandler(500)
    def handle_500(_err):
        return (
            render_template(
                "errors/error.html",
                status_code=500,
                error_title="Unexpected Application Error",
                error_message="An internal error occurred while processing your request. No partial changes were saved.",
            ),
            500,
        )

    return app


def _detect_lan_ip() -> str | None:
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        try:
            ip = socket.gethostbyname(socket.gethostname())
            return None if ip.startswith("127.") else ip
        except OSError:
            return None


if __name__ == "__main__":
    import os

    host = os.getenv("RAILRESERVE_HOST", "0.0.0.0")
    port = int(os.getenv("RAILRESERVE_PORT", "5000"))
    application = create_app()
    lan_ip = _detect_lan_ip()
    print("\n" + "=" * 60)
    print("  RailReserve AI - Server Running")
    print("=" * 60)
    print(f"  Local URL:       http://127.0.0.1:{port}")
    if lan_ip:
        print(f"  Network URL:     http://{lan_ip}:{port}")
        print(f"  Admin (Network): http://{lan_ip}:{port}/admin/login")
    print(f"  Admin (Local):   http://127.0.0.1:{port}/admin/login")
    print("  Demo Passenger:  aarav.demo@railreserve.local / Passenger@2026")
    print("  Demo Admin:      admin@railreserve.local / Admin@Rail2026!")
    print("=" * 60 + "\n", flush=True)
    application.run(host=host, port=port, debug=False)
