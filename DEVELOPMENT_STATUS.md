# DEVELOPMENT_STATUS — RailReserve AI

## Architecture Overview

RailReserve AI follows a strict layered architecture with OOAD domain modeling:

- **Domain Layer (`domain/`)**: `BaseEntity`, `Person` (abstract base), `Passenger`, `Administrator`, `User`, `Station`, `Train`, `TrainRouteStop`, `Coach`, `Schedule`, `Seat`, `Booking`, `Ticket`, `Payment`, `Cancellation`, `Refund`, `Notification`, `DemandPrediction`, `ScheduleRecommendation`, and domain `enums`.
- **Database & Repository Layer (`database/`)**: Normalized 16-table SQLite/SQLAlchemy schema (`orm_models.py`), `DatabaseManager` with `PRAGMA foreign_keys=ON`, `WAL`, `busy_timeout=15000`, `BEGIN IMMEDIATE` transaction support (`engine.py`), idempotent schema initializer (`schema_init.py`), repositories (`repositories.py`), and sample data seeder (`seed.py`).
- **Business Logic / Service Layer (`services/`)**: `AuthService`, `PassengerService`, `TrainService`, `ReservationService`, `CancellationService`, `ReportService`, `PDFService`, and typed safe exceptions (`exceptions.py`).
- **Notification Layer (`notifications/`)**: `NotificationChannel` polymorphic channels (`InAppChannel`, `MockEmailChannel`, `MockSMSChannel`) and `NotificationService`.
- **AI & Analytics Layer (`ai/`)**: `DemandPredictor` using Pandas and Scikit-learn (`RandomForestRegressor`) with holdout evaluation metrics (`MAE`, `RMSE`, `R²`), transparent moving-average baseline fallback for sparse datasets, explicit separation of actual vs. sample data, and advisory-only schedule recommendations.
- **Controller / Routing Layer (`controllers/`)**: Flask Blueprints (`auth_bp`, `passenger_bp`, `admin_bp`, `api_bp`) with CSRF validation and role-based access control (`security.py`).
- **Presentation Layer (`presentation/`)**: Apple HIG-inspired flat UI (`app.css`, `app.js`, local `lucide.min.js` & `chart.umd.min.js`) with passenger top navigation and consistent 11-module administrator sidebar.

## Completed Modules

- [x] Normalized 16-table SQLite database + active-ticket partial unique index (`uq_active_ticket_schedule_seat`)
- [x] Passenger registration, login, admin login, logout, scrypt password hashing, session expiry, CSRF protection, RBAC
- [x] Passenger management CRUD, search, activation/deactivation preserving historical bookings
- [x] Train, station, route stop, coach, and schedule management with operating-day validation
- [x] Train search with date/station validation, operating-day filtering, and sorting
- [x] Race-safe transactional seat reservation (`BEGIN IMMEDIATE`) and interactive seat selection
- [x] Digital PNR ticket view, browser print layout, and ReportLab PDF ticket download
- [x] Atomic cancellation workflow, tiered fee/refund calculation, seat release, and simulated refund status workflow
- [x] In-app notifications (plus mocked email/SMS logs) with unread badge and mark-as-read
- [x] Live database-driven Admin Dashboard with Chart.js visualizations
- [x] AI Demand Prediction & Advisory Scheduling (Scikit-learn + baseline fallback)
- [x] Operational & financial reports with date/search/sort filters and CSV + PDF exports
- [x] Automated unit, concurrency, rollback, and end-to-end HTTP tests

## Pending Modules

- None (all core and academic demonstration requirements implemented).

## Known Issues & Academic Scope Notes

- Email, SMS, and payment/refund gateways are intentionally simulated/mocked for academic prototype demonstration.
- The local database (`instance/railreserve.db`) is pre-seeded on startup with sample stations, trains, schedules, and historical sample bookings (`is_sample_data = True`) so AI analytics and reports work immediately.

## Test Results

Executed `d:\aitrain\.venv\Scripts\python.exe -m pytest -v`:
- **15 passed, 0 failed** (39.13s) covering:
  - Passenger registration, scrypt password hashing, duplicate email/mobile rejection, inactive account login block, CSRF & RBAC enforcement (`tests/test_auth.py`)
  - Train validation, operating-day schedule enforcement, search validation & filtering (`tests/test_trains_and_search.py`)
  - Simultaneous two-thread booking contention on the final seat (exactly 1 confirmed, 1 rejected) and failed booking rollback (`tests/test_reservation_concurrency.py`)
  - Cancellation refund formula, seat release & subsequent re-booking, duplicate cancellation prevention, failed cancellation rollback, and duplicate refund prevention (`tests/test_cancellation_refund.py`)
  - Delay & booking notifications, mark-as-read, PDF ticket generation, AI baseline fallback vs. Scikit-learn RandomForest mode, and CSV/PDF report exports (`tests/test_notifications_reports_ai.py`)
  - End-to-end HTTP workflows for both passenger and administrator portals (`tests/test_e2e_workflows.py`)

## How to Run the Application

1. (Optional) Copy `.env.example` to `.env` and customize `RAILRESERVE_SECRET_KEY` and admin credentials.
2. Start the server using the virtual environment:
   ```powershell
   d:\aitrain\.venv\Scripts\python.exe app.py
   ```
3. Open `http://127.0.0.1:5000` in a browser.

### Demo Accounts (Seeded Automatically)
- **Demo Passenger**: `aarav.demo@railreserve.local` / `Passenger@2026`
- **Demo Administrator**: `admin@railreserve.local` / `Admin@Rail2026!` (at `/admin/login`)
