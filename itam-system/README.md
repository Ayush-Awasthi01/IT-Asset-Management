# Enterprise IT Asset Management System (ITAM)

Read [Operations setup and release notes](OPERATIONS.md) before using the expanded modules, MFA, employee links, alerts or encrypted backup tools. Older setup notes below describe the baseline.

See the [security review](SECURITY-REVIEW.md) for the assessment, verified controls and remaining production work.

Open **IP assignments** to search recorded IPv4 and IPv6 addresses by device, employee or location. Asset managers can assign or clear an address. Repeated addresses within the same unit are review flags. The app does not discover devices or configure DHCP. The address follows its asset when custody changes.

On the existing Windows preview use `.venv-next\Scripts\python.exe` for the updated packages. Use the ignored `instance/migration.env` only for schema migrations and `instance/preview.env` for the runtime account. Grant the runtime role only the permissions required for any new tables. Do not copy local credentials to other environments.

A Flask IT Asset Management System for tracking the full lifecycle of
IT assets across companies, units, and locations — from purchase and assignment
through returns, transfers, repairs, and disposal. Built with Flask, SQLAlchemy,
and Bootstrap 5.

The system enforces real-world business rules (an assigned asset cannot be
re-assigned without first being returned or transferred; resigned employees
require asset clearance; historical records are never destroyed), records an
immutable audit trail of every important operation, and ships with a fully
worked demo scenario and a passing test suite.

---

## Table of contents

1. [Features](#features)
2. [Technology stack](#technology-stack)
3. [Roles and permissions](#roles-and-permissions)
4. [Business rules enforced](#business-rules-enforced)
5. [Project structure](#project-structure)
6. [Prerequisites](#prerequisites)
7. [Installation](#installation)
8. [Configuration](#configuration)
9. [Database migrations](#database-migrations)
10. [Seeding demo data](#seeding-demo-data)
11. [Running the application](#running-the-application)
12. [Demo credentials](#demo-credentials)
13. [Running the tests](#running-the-tests)
14. [The worked lifecycle scenario](#the-worked-lifecycle-scenario)
15. [Running with Docker](#running-with-docker)
16. [Security notes](#security-notes)
17. [Known limitations](#known-limitations)

---

## Features

- **Asset register** — full technical spec per asset (serial, tag, category,
  brand/model, CPU/RAM/storage/OS, hostname, MAC, purchase & warranty data),
  QR code generation (per-asset PNG, printable sheet, download).
- **Employee register** — company / unit / location / department hierarchy,
  employment status, joining and resignation dates.
- **Assignment workflow** — assign an available asset to an employee; the asset
  becomes `Assigned` and cannot be re-allocated until it is returned or
  transferred.
- **Return workflow** — returns require a condition; `Good` returns the asset to
  `Available`, damaged/repair conditions route it to `Under Repair`.
- **Transfer workflow** — asset-to-employee transfers and employee unit/location
  transfers (optionally moving all held assets with the employee).
- **Maintenance / repair** — open a repair record, complete it, and return the
  asset to service.
- **Resignation & clearance** — resigning an employee flags any assets still in
  their possession as pending clearance; clearance completes once every asset is
  returned.
- **Dashboard** — live metric cards and Chart.js visualisations (status,
  category, unit, location, department, monthly activity).
- **Reports & exports** — filterable reports exported to **Excel (.xlsx)**,
  **PDF**, and **CSV**; employee asset-clearance PDF.
- **Bulk import** — CSV/Excel import for employees and assets with downloadable
  templates.
- **Audit log** — every important operation writes an immutable audit entry
  (actor, action, entity, before/after snapshot, timestamp).
- **Asset history timeline** — every assignment, return, transfer, and repair is
  preserved as a permanent history record, visible on the asset detail page.
- **RBAC** — five configurable roles backed by string permissions; the
  permission-to-role mapping is editable in the admin UI.
- **REST API** — JSON endpoints under `/api` for assets, employees, and the
  assign/return/transfer operations.
- **Soft deletion** — records are flagged `is_deleted` rather than physically
  removed, so history is never lost.

## Technology stack

| Layer | Technology |
|-------|-----------|
| Language | Python 3.12+ |
| Web framework | Flask 3.0 (application factory + blueprints) |
| ORM / migrations | SQLAlchemy 2 (Flask-SQLAlchemy 3.1), Flask-Migrate / Alembic |
| Auth | Flask-Login, Werkzeug password hashing |
| Forms / CSRF | Flask-WTF, WTForms |
| Database | PostgreSQL (production) / SQLite (local default) |
| Frontend | Jinja2, Bootstrap 5, Bootstrap Icons, Chart.js |
| Excel / PDF / QR | OpenPyXL, ReportLab, qrcode + Pillow |
| WSGI server | Gunicorn |
| Testing | Pytest, pytest-cov |

## Roles and permissions

Permissions are simple strings checked with `current_user.has_permission(...)`.
Roles are seeded with the mapping below and can be re-mapped from **Admin →
Roles** without code changes.

| Permission | Super Admin | IT Admin | HR | Unit Manager | Viewer |
|------------|:-----------:|:--------:|:--:|:------------:|:------:|
| `dashboard.view`  | ✔ | ✔ | ✔ | ✔ | ✔ |
| `employees.view`  | ✔ | ✔ | ✔ | ✔ | ✔ |
| `assets.view`     | ✔ | ✔ | ✔ | ✔ | ✔ |
| `reports.view`    | ✔ | ✔ | ✔ | ✔ | ✔ |
| `assets.manage`   | ✔ | ✔ | — | — | — |
| `imports.manage`  | ✔ | ✔ | — | — | — |
| `audit.view`      | ✔ | ✔ | — | — | — |
| `employees.manage`| ✔ | — | ✔ | — | — |
| `users.manage`    | ✔ | — | — | — | — |
| `roles.manage`    | ✔ | — | — | — | — |
| `settings.manage` | ✔ | — | — | — | — |

## Business rules enforced

These are enforced in the service layer (`app/services/lifecycle.py`) and
covered by tests in `tests/test_business_rules.py`:

- An **assigned asset cannot be re-assigned** without first being returned or
  transferred.
- A **return requires a condition**; `Good` → `Available`, damaged/repair
  conditions → `Under Repair`.
- A **transfer requires a reason** and moves the holder atomically.
- A **resigned employee** with assets still in hand is reported as **pending
  clearance**; clearance only completes once all assets are returned.
- An asset **cannot be assigned to a resigned employee**.
- **Historical records are preserved** — assignments, returns, and transfers are
  never deleted when an employee leaves. Deletion is soft (`is_deleted`).
- **Every important operation writes an audit log** entry; the audit log is
  read-only from the normal UI.
- Uniqueness is enforced at the database level for **asset ID, asset tag, serial
  number, employee ID, and user email**.
- Lifecycle operations run inside a **database transaction** and roll back on a
  rule violation.

## Project structure

```
itam-system/
├── app/
│   ├── __init__.py            # create_app() application factory
│   ├── extensions.py          # db, migrate, login_manager, csrf singletons
│   ├── cli.py                 # `init-db`, `seed-data`; seed + demo scenario
│   ├── models/__init__.py     # 22 models (User, Employee, Asset, history, audit…)
│   ├── forms/__init__.py      # 23 WTForms form classes
│   ├── routes/                # blueprints
│   │   ├── auth.py            # login / logout
│   │   ├── dashboard.py       # dashboard + global search
│   │   ├── employees.py       # employees, resign, transfer, clearance PDF
│   │   ├── assets.py          # asset CRUD + QR codes
│   │   ├── workflows.py       # assignments, returns, transfers, maintenance
│   │   ├── reports.py         # reports + xlsx/pdf/csv export
│   │   ├── imports.py         # bulk CSV/Excel import
│   │   ├── admin.py           # users, roles, master data, settings, audit
│   │   ├── api.py             # JSON REST API (session authentication and CSRF)
│   │   ├── errors.py          # error handlers
│   │   └── helpers.py         # shared route helpers
│   ├── services/              # business logic
│   │   ├── lifecycle.py       # assign/return/transfer/resign/maintenance
│   │   ├── audit.py           # log_action(), snapshot()
│   │   ├── reports.py         # report queries + exporters
│   │   ├── imports.py         # import parsing/validation
│   │   └── notifications.py   # in-app notifications
│   ├── utils/
│   │   ├── decorators.py      # @permission_required
│   │   ├── files.py           # safe upload handling
│   │   └── qrcodes.py         # QR PNG generation
│   ├── templates/             # ~33 Jinja2 templates (Bootstrap 5)
│   └── static/
│       ├── css/app.css        # design system
│       └── js/app.js          # charts, sortable tables, filters, confirms
├── migrations/                # Alembic migration environment + versions
├── tests/                     # pytest suite (43 tests) + conftest fixtures
├── instance/                  # SQLite DB + logs (gitignored)
├── uploads/                   # user uploads (gitignored)
├── config.py                  # Development / Testing / Production config
├── run.py                     # dev entry point (python run.py)
├── wsgi.py                    # gunicorn entry point (wsgi:app)
├── requirements.txt
├── pytest.ini
├── .env.example
├── Dockerfile
└── docker-compose.yml
```

## Prerequisites

- **Python 3.12 or newer**
- **pip** and the ability to create a virtual environment
- **PostgreSQL 13+** *(optional — only for the PostgreSQL configuration; the
  default local configuration uses SQLite and needs nothing extra)*
- **Docker & Docker Compose** *(optional — only for the container workflow)*

## Installation

```bash
# 1. Clone / open the project
cd itam-system

# 2. Create and activate a virtual environment
python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Windows (Git Bash):
source .venv/Scripts/activate

# 3. Install dependencies
pip install -r requirements.txt
```

## Configuration

All secrets and connection details are read from **environment variables** —
nothing sensitive is hard-coded. Copy the example file and edit it:

```bash
cp .env.example .env
```

`.env` is loaded automatically at startup (via `python-dotenv`).

| Variable | Purpose | Default |
|----------|---------|---------|
| `SECRET_KEY` | Flask session signing key. **Set a strong random value in production.** | random per process in development |
| `DATABASE_URL` | SQLAlchemy URL. Leave unset to use local SQLite. | SQLite in `instance/` |
| `FLASK_ENV` | `development`, `testing`, or `production` — selects the config class. | `development` |
| `DEFAULT_ADMIN_PASSWORD` | Password given to the seeded `admin` user. | prompted during setup |
| `UPLOAD_FOLDER` | Where uploaded files are stored. | `uploads/` |
| `MAX_CONTENT_LENGTH` | Max upload size in bytes. | `16777216` (16 MB) |
| `MAIL_SERVER` / `MAIL_PORT` / `MAIL_USERNAME` / `MAIL_PASSWORD` / `MAIL_USE_TLS` | Optional SMTP settings for notifications. | unset |

**Generate a production secret key:**

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

For PostgreSQL, set:

```
DATABASE_URL=postgresql+psycopg2://itam:itam_password@localhost:5432/itam
```

## Database migrations

The schema is managed with **Flask-Migrate / Alembic** — tables are created by
applying migrations, not by hand. The `migrations/` environment and an initial
migration are already included.

```bash
# Point Flask at the app (once per shell)
export FLASK_APP=run.py          # PowerShell: $env:FLASK_APP="run.py"

# Apply all migrations to build the schema
flask db upgrade
```

Working with schema changes later:

```bash
flask db migrate -m "describe your change"   # autogenerate a new migration
flask db upgrade                              # apply it
flask db downgrade                            # roll back one revision
flask db current                              # show the current revision
```

## Seeding demo data

Populate the database with roles, permissions, master data, 10 employees, 20
assets, the `admin` user, and the fully worked lifecycle scenario:

```bash
flask seed-data
```

This is idempotent — existing rows are reused, and the demo scenario only runs
on a fresh database.

## Running the application

**Development server:**

```bash
export FLASK_APP=run.py
flask run
# or:
python run.py
```

Then open <http://127.0.0.1:5000> and sign in with the demo credentials below.

**Production (Gunicorn):**

```bash
gunicorn --bind 0.0.0.0:8000 wsgi:app
```

## Demo credentials

Sign in as `admin` with the password you chose during setup. First login requires a replacement of at least 12 characters. The seed command is for fresh development databases only. Never use demo seeding to initialize or update real company data.

## PostgreSQL deployment and recovery

Use a dedicated database and a non-superuser role that owns its schema. Set `FLASK_ENV=production`, `DATABASE_URL` and a unique random `SECRET_KEY` of at least 32 characters before starting any process. On a fresh database run the following.

```sh
flask --app run db upgrade
flask --app run bootstrap
gunicorn --workers 2 --bind 127.0.0.1:8000 wsgi:app
```

Bootstrap creates the roles, permission mappings, categories and first administrator. Enter a unique password of at least 16 characters when prompted. Remove an environment-supplied initial password after rotation. Create the company, units, locations and departments in Locations before adding employees. Assign each Unit Manager a unit. Unassigned managers cannot access application data.

Disable public access during schema changes. Back up with `pg_dump -Fc -f itam.dump itam` using libpq connection settings. Keep encrypted backups separately, including any legacy uploads. Test restoration into an isolated database with `pg_restore --exit-on-error -d itam_restore itam.dump`. Verify row counts, attachments and the Alembic revision before switching traffic. New photos are stored in PostgreSQL. Backups contain personal data.

### Cloudflare preview on Windows

From this directory, use the existing ignored `instance/preview.env` containing production settings. For a new installation generate separate local secrets and point DATABASE_URL at an isolated PostgreSQL database. Run the migration and bootstrap commands above with `--env-file instance/preview.env` after `flask`. Never commit this file. For this PC the local cluster lives in `instance/pgpreview`.

```powershell
# Only when that cluster is stopped
& "C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe" -D instance/pgpreview -l instance/pgpreview.log -o "-p 55441 -h 127.0.0.1" start
# Keep the following command open
.venv\Scripts\python.exe preview.py
# Run in another terminal
.\instance\tools\cloudflared.exe tunnel --no-autoupdate --protocol http2 --url http://127.0.0.1:8357
```

Install the official cloudflared binary separately on other machines. Check `/health` and `/login` on the generated URL. Quick Tunnels are temporary. Do not enter real employee data or print permanent QR labels on a temporary hostname. Use a managed hostname, named tunnel, monitored host and tested backups before business use. Stop cloudflared and Waitress with Ctrl+C, then run pg_ctl with the same data directory and `stop -m fast`.

### Session API

After logging in and changing the initial password, GET `/api/csrf` with the authenticated session. Include the returned token in `X-CSRFToken` on mutations, keep the session cookie, and use a same-origin Referer on HTTPS. Use JSON for writes. Asset and employee detail paths use integer database keys. Lifecycle actions are POST requests to `/api/assignments`, `/api/returns`, and `/api/transfers`. Use the reports screen for filtered CSV, XLSX and PDF exports. Date filters use the recorded event date for transactions and current organizational placement for inventory filters.

## Running the tests

```bash
pytest
# with coverage:
pytest --cov=app --cov-report=term-missing
```

The suite covers models & uniqueness, authentication, the RBAC
permission matrix (including HTTP 403 enforcement), page-load smoke tests, the
lifecycle business rules, the full worked scenario, and the shipped seed data.
Tests run against an isolated in-memory SQLite database and never touch your
development data.

## The worked lifecycle scenario

The seeded demo replays a complete asset lifecycle end-to-end (see
`app/cli.py` and `tests/test_business_rules.py::test_full_scenario`):

1. Laptop **AST001** is assigned to **Rahul** (with monitor, keyboard, mouse,
   headset).
2. Rahul **resigns** → his assets are flagged for **clearance**.
3. AST001 is **returned** in `Good` condition → back to `Available`; clearance
   completes.
4. AST001 is **re-assigned to Mohit**.
5. Mohit is **transferred** to another unit/location; his assets move with him.
6. AST001 is **returned** as `Requires Repair` → `Under Repair`.
7. A **maintenance** record is opened and **completed**.
8. AST001 is **re-assigned to Neha**, its final holder.

Every step is preserved in the asset's history timeline and the audit log —
open **Assets → AST001** after seeding to see the complete chronology.

## Running with Docker

A `Dockerfile`, `docker-compose.yml`, and `.dockerignore` are provided. Compose
brings up the app (Gunicorn) alongside PostgreSQL, applies migrations, and initializes the first administrator on first boot.

```bash
# Build and start (app + PostgreSQL)
docker compose up --build

# App is served at http://localhost:8000
```

Set `SECRET_KEY`, `POSTGRES_PASSWORD` (URL-safe), and `DEFAULT_ADMIN_PASSWORD` before starting Compose. Stop and remove with
`docker compose down` (add `-v` to also drop the database volume).

## Security notes

- **No secrets in source.** `SECRET_KEY`, database credentials, the admin
  password, and SMTP credentials are all read from environment variables.
- **Passwords are hashed** with Werkzeug (PBKDF2); plaintext passwords are never
  stored.
- **CSRF protection** is enabled globally via Flask-WTF for all browser forms.
  Session API writes also require CSRF tokens.
- **RBAC** is enforced server-side on every protected route via the
  `@permission_required` decorator (returns HTTP 403 when the permission is
  missing), independent of what the UI shows.
- **The audit log is immutable** from the normal UI — there is no edit/delete
  route for audit entries.
- **Uploads** are size-limited and served only to authenticated users, with
  path-traversal protection.
- Production config sets `SESSION_COOKIE_SECURE`, `HTTPONLY`, and `SameSite=Lax`.

## Known limitations

- The login throttle is per process. Use shared abuse protection before wider exposure.
- Existing Django records are separate. No automatic migration is performed.
- The default local configuration uses SQLite; PostgreSQL is recommended for
  production (set `DATABASE_URL`).
- Email/SMTP notifications are wired for configuration but require valid
  `MAIL_*` settings to actually send; in-app notifications work without SMTP.
- The REST API authenticates via the browser login session (no token/API-key
  issuance flow yet).
- No background job scheduler is included; warranty-expiry and similar reminders
  are surfaced on demand rather than pushed.
- Horizontal scaling assumes an external session/database; the rotating log file
  is per-instance.
