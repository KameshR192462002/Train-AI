"""Authentication routes: passenger registration, login, admin login, and logout."""

from __future__ import annotations

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from domain.enums import UserRole
from services.exceptions import AppError

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id") and session.get("role") == UserRole.PASSENGER.value:
        return redirect(url_for("passenger.home"))

    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        try:
            services = current_app.extensions["services"]
            user, passenger = services.auth.authenticate_passenger(email, password)
            session.clear()
            session.permanent = True
            session["user_id"] = user.id
            session["role"] = UserRole.PASSENGER.value
            session["passenger_id"] = passenger.id
            session["display_name"] = passenger.full_name
            session["display_code"] = passenger.passenger_code
            flash(f"Welcome back, {passenger.full_name}.", "success")
            next_url = request.args.get("next") or url_for("passenger.home")
            return redirect(next_url)
        except AppError as err:
            flash(err.message, "error")

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id") and session.get("role") == UserRole.PASSENGER.value:
        return redirect(url_for("passenger.home"))

    form_data = {}
    if request.method == "POST":
        form_data = {
            "full_name": request.form.get("full_name", ""),
            "email": request.form.get("email", ""),
            "mobile": request.form.get("mobile", ""),
            "address": request.form.get("address", ""),
        }
        try:
            services = current_app.extensions["services"]
            passenger = services.auth.register_passenger(
                full_name=request.form.get("full_name", ""),
                email=request.form.get("email", ""),
                mobile=request.form.get("mobile", ""),
                password=request.form.get("password", ""),
                confirm_password=request.form.get("confirm_password", ""),
                address=request.form.get("address", ""),
            )
            flash(
                f"Account created successfully! Your Passenger ID is {passenger.passenger_code}. Please sign in.",
                "success",
            )
            return redirect(url_for("auth.login"))
        except AppError as err:
            flash(err.message, "error")

    return render_template("auth/register.html", form_data=form_data)


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("user_id") and session.get("role") == UserRole.ADMIN.value:
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        try:
            services = current_app.extensions["services"]
            user, admin = services.auth.authenticate_admin(email, password)
            session.clear()
            session.permanent = True
            session["user_id"] = user.id
            session["role"] = UserRole.ADMIN.value
            session["admin_id"] = admin.id
            session["display_name"] = admin.full_name
            session["display_code"] = admin.admin_code
            flash(f"Signed in to Operations Console as {admin.full_name}.", "success")
            next_url = request.args.get("next") or url_for("admin.dashboard")
            return redirect(next_url)
        except AppError as err:
            flash(err.message, "error")

    return render_template("auth/admin_login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    was_admin = session.get("role") == UserRole.ADMIN.value
    session.clear()
    flash("You have been signed out securely.", "success")
    return redirect(url_for("auth.admin_login" if was_admin else "auth.login"))
