"""Controller blueprint exports."""

from controllers.admin_controller import admin_bp
from controllers.api_controller import api_bp
from controllers.auth_controller import auth_bp
from controllers.passenger_controller import passenger_bp

__all__ = ["admin_bp", "api_bp", "auth_bp", "passenger_bp"]
