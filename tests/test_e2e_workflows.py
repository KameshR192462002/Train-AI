"""Full end-to-end HTTP workflows for Passenger and Administrator portals."""

from __future__ import annotations

from datetime import date, timedelta


def test_full_passenger_e2e_workflow(isolated_app):
    client = isolated_app.test_client()
    svc = isolated_app.extensions["services"]
    stations = {s.code: s for s in svc.train.list_stations()}
    travel_date = (date.today() + timedelta(days=2)).isoformat()

    # 1. Register new passenger via HTTP
    reg_resp = client.post(
        "/register",
        data={
            "full_name": "E2E Traveler",
            "email": "e2e@example.com",
            "mobile": "9812345670",
            "address": "Bengaluru",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        follow_redirects=True,
    )
    assert reg_resp.status_code == 200
    assert b"Account created successfully" in reg_resp.data

    # 2. Sign in
    login_resp = client.post(
        "/login",
        data={"email": "e2e@example.com", "password": "Password123"},
        follow_redirects=True,
    )
    assert login_resp.status_code == 200
    assert b"Welcome back, E2E Traveler" in login_resp.data

    # 3. Search trains
    search_resp = client.get(
        f"/search?source_id={stations['MAS'].id}&destination_id={stations['SBC'].id}&journey_date={travel_date}"
    )
    assert search_resp.status_code == 200
    assert b"12607" in search_resp.data

    # Find matching schedule id
    results = svc.train.search_trains(
        source_station_id=stations["MAS"].id,
        destination_station_id=stations["SBC"].id,
        journey_date=date.fromisoformat(travel_date),
    )
    sched_id = results[0].schedule_id

    # 4. Book a ticket
    book_resp = client.post(
        f"/book/{sched_id}",
        data={
            "travel_class": "Sleeper",
            "traveler_name": "E2E Traveler",
            "traveler_age": "30",
            "traveler_gender": "Male",
            "contact_mobile": "9812345670",
            "payment_method": "SIMULATED_CARD",
        },
        follow_redirects=True,
    )
    assert book_resp.status_code == 200
    assert b"Booking confirmed!" in book_resp.data
    assert b"Electronic Railway Ticket" in book_resp.data

    # 5. Download PDF ticket & check bookings
    tickets = svc.reservation.list_passenger_tickets(
        svc.passenger.list_passengers(query="e2e@example.com")[0].id
    )
    assert len(tickets) == 1
    pdf_resp = client.get(f"/tickets/{tickets[0].id}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.data.startswith(b"%PDF")

    # 6. Cancel booking via HTTP
    cancel_resp = client.post(
        f"/bookings/{tickets[0].booking_id}/cancel",
        data={"reason": "E2E verification cancellation"},
        follow_redirects=True,
    )
    assert cancel_resp.status_code == 200
    assert b"Ticket cancelled" in cancel_resp.data

    # 7. Check notifications page
    notif_resp = client.get("/notifications")
    assert notif_resp.status_code == 200
    assert b"Booking Confirmed" in notif_resp.data
    assert b"Ticket Cancelled" in notif_resp.data


def test_full_admin_e2e_workflow(seeded_app):
    client = seeded_app.test_client()

    # 1. Admin login
    resp = client.post(
        "/admin/login",
        data={"email": "admin@railreserve.local", "password": "Admin@Rail2026!"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Operations Dashboard" in resp.data

    # 2. Verify all 11 admin pages render 200 OK
    admin_routes = [
        "/admin/dashboard",
        "/admin/passengers",
        "/admin/trains",
        "/admin/schedules",
        "/admin/seats",
        "/admin/reservations",
        "/admin/cancellations",
        "/admin/notifications",
        "/admin/ai-analytics",
        "/admin/reports",
        "/admin/settings",
    ]
    for route in admin_routes:
        page = client.get(route)
        assert page.status_code == 200, f"Admin route {route} failed with {page.status_code}"

    # 3. Export CSV & PDF report
    csv_resp = client.get("/admin/reports?report_type=daily_bookings&export=csv")
    assert csv_resp.status_code == 200
    assert b"Total Bookings" in csv_resp.data

    pdf_resp = client.get("/admin/reports?report_type=train_occupancy&export=pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.data.startswith(b"%PDF")
