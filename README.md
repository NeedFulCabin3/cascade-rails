# Cascade Rails

**Multi-class rail booking, cascading waitlist promotion, and coach occupancy tracking in Flask and SQLite.**

## Overview

Booking a train ticket with split status tiers (`CONFIRMED`, `RAC`, `WL`), shared group PNRs, and pre-departure chart lockouts involves state transitions that get messy fast on paper. When someone cancels a confirmed seat, lower queues don't shift by magic—the system has to backfill confirmed slots from `RAC` and backfill `RAC` slots from `WL` without overbooking or touching finalized charts.

`cascade-rails` models those mechanics directly in a local SQLite database behind a Flask web app. You can add trains with per-class capacities and fares, book single or multi-passenger manifests under one PNR, cancel tickets with automatic queue promotion, inspect PNRs for printing, lock charts to freeze bookings, and check seat occupancy by class.

## How It Works

1. **Schema & Connection Setup (`database.py`):** `init_db()` creates two SQLite tables in `railway.db` if they don't exist: `trains` (storing `train_no`, route endpoints, per-class `conf`, `rac`, `wl`, and `fare` columns for `SL`, `AC1`, `AC2`, `AC3`, and `CC`, plus `chart_prepared`) and `bookings` (storing `pnr`, passenger details, `seat_type`, `status`, `seat_number`, `berth_type`, `fare`, and `booking_time`). `get_db()` opens a connection with `sqlite3.Row` enabled for column-name access.
2. **Booking & Berth Assignment (`app.py`):** `/book` checks that the target train exists and `chart_prepared == 0`. It generates a random six-digit `PNR` string, loops through submitted passenger rows, counts active `CONFIRMED`, `RAC`, and `WL` rows for that train and class, and assigns the next available slot (`CONFIRMED` gets a berth from `allocate_berth()`, `RAC` gets `berth_type = 'RAC'`, `WL` gets `berth_type = 'WL'`). If all three buckets are full, the loop stops.
3. **Two-Step Queue Promotion (`app.py`):** `/cancel/<booking_id>` marks a non-cancelled booking as `CANCELLED` (setting `seat_number = '0'` and `berth_type = '-'`) and calls `promote_passengers()`. That helper skips trains where `chart_prepared == 1`, checks if confirmed count is below `max_conf`, promotes the oldest `RAC` passenger (FIFO by `id`) to `CONFIRMED` with a newly computed seat and berth, and then—if `RAC` count is now below `max_rac`—promotes the oldest `WL` passenger into `RAC`.
4. **Chart Lockout & Matrix Views (`app.py` & `templates/`):** `/admin/prepare_chart/<train_no>` sets `chart_prepared = 1`, hiding the train from new bookings on `/` and blocking `/book` and `promote_passengers()`. `/coach-layout/<train_no>/<seat_type>` maps non-cancelled seat numbers to passenger records across `1..max_seats`.

## Key Features

* **Multi-Class Fleet Configuration:** Add trains via `/admin/add_train` with custom `CONF`, `RAC`, `WL`, and fare values across `SL`, `AC1`, `AC2`, `AC3`, and `CC`.
* **Group PNR Booking:** Book multiple passengers at once with dynamic form rows (`addPassengerRow()` in `templates/index.html`) sharing a single generated `PNR`.
* **Automatic RAC-to-Confirmed & WL-to-RAC Promotion:** Cancelling an active ticket triggers FIFO promotion through `promote_passengers()` when a train's chart hasn't been prepared.
* **PNR Lookup & Print View:** Query any PNR on `/pnr-status` to view passenger statuses, berths, fares, and route details, with a print button (`window.print()`).
* **Admin Revenue & Chart Control:** View gross revenue across non-cancelled bookings (`SUM(fare)`), lock charts per train, and open `/coach-layout/<train_no>/<seat_type>` to see occupied vs. free seats.

## Tech Stack & Core Dependencies Breakdown

* **Python 3.10+:** Uses standard-library `sqlite3` for relational persistence and `random` for PNR generation.
* **Flask:** Handles HTTP routing, form and query parsing (`request.form`, `request.form.getlist`, `request.args`), flash messages, redirects, and Jinja2 template rendering (`render_template`).
* **SQLite (`sqlite3`):** Keeps storage local in `railway.db` with zero external database server setup needed during development.
* **Jinja2, HTML, CSS & Bootstrap 5.3:** Renders the user portal (`index.html`), PNR lookup (`pnr_status.html`), admin dashboard (`admin.html`), and seat grid (`coach_layout.html`) with inline `<style>` rules and a small inline script for adding passenger rows.

## Environment & Web-Based Quick Start

1. **Open in GitHub Codespaces:** Open the repository in GitHub Codespaces (or the GitHub web editor + Codespaces terminal) so you don't need a local machine setup.
2. **Create a Virtual Environment & Install Flask:**
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install flask
   ```
3. **Environment Configuration (.env):** The current code sets app.secret_key = "railway_secret_key" and DB_NAME = "railway.db" directly in code. If you externalize them later, create a .env file locally (keep it out of git) with variables like:
   ```bash
   FLASK_SECRET_KEY=change-me-in-dev
   RAILWAY_DB_PATH=railway.db
   ```
4. **Initialize & Run the App:**
     ```bash
     python database.py
     python app.py
     ```

Open http://localhost:5000 in your browser (or forward port 5000 in Codespaces).

## Repository Structure

```bash
├── app.py                   # Flask routes, berth allocation, booking, cancellation, and RAC/WL promotion
├── database.py              # SQLite connection helper (get_db) and schema setup (init_db)
├── .gitignore               # Ignores Python artifacts, virtualenvs, and local railway.db
├── .github/
│   └── workflows/
│       └── ci.yml           # GitHub Actions syntax, import, and database initialization check
└── templates/
    ├── index.html           # Passenger lookup, group booking form, and active ticket list
    ├── pnr_status.html      # PNR search form, manifest table, and print trigger
    ├── admin.html           # Train creation form, revenue readout, chart lock, and master log
    └── coach_layout.html    # Seat-by-seat occupancy grid for a given train and class tier
```

## Roadmap

**[ ] Externalize Config & Secrets:** Move app.secret_key and DB_NAME into environment variables (e.g., via os.getenv) instead of hardcoding "railway_secret_key" and "railway.db".

**[ ] Add Automated Unit & Route Tests:** Add pytest tests covering allocate_berth(), group booking capacity limits, multi-step RAC and WL promotion on cancellation, and chart-prepared lockouts.

**[ ] Tighten Input & Transaction Safety:** Validate integer conversions (int(ages[i])) and seat/fare inputs cleanly, and wrap multi-step booking and promotion updates in explicit transactions so partial states don't occur on errors.
