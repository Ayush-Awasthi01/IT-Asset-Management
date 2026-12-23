## AssetOps Flask release

This branch adds [AssetOps](itam-system/README.md) alongside the existing Django project. Run all Flask commands from `itam-system`. Use a separate PostgreSQL database. The original dataset stays in the Django project and is excluded from the AssetOps deployment.

# IT Asset Management System — Django + PostgreSQL

A professional internal IT Asset Management foundation built around the uploaded 500-row asset dataset. It replaces flat CSV storage with normalized PostgreSQL entities and provides a responsive administrative UI.

## Core modules

- Secure Django authentication and admin console
- Dashboard with asset status and department analytics
- Asset register with search/filter and full asset details
- Employee, department, location and vendor master data
- Assignment history model for traceable custody changes
- Maintenance records and cost tracking
- Support tickets linked to assets and employees
- Audit log model for administrative activity
- PostgreSQL-ready configuration through environment variables
- CSV import command that maps the supplied dataset into normalized tables
- Responsive UI with generated IT/server-room visual background

## 1. Create environment

```bash
python -m venv .venv
# Windows
.venv\\Scripts\\activate
# macOS/Linux
source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env   # Windows
# cp .env.example .env  # macOS/Linux
```

## 2. Start PostgreSQL

Recommended for local development:

```bash
docker compose up -d postgres
```

You can also point `.env` to an existing company PostgreSQL server.

## 3. Build database schema

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py seed_demo
```

Demo account created by `seed_demo`:

- Username: `admin`
- Password: `ChangeMe@123`

Change the password immediately for any real environment.

## 4. Import the provided CSV

From the project directory:

```bash
python manage.py import_assets_csv "../IT_Asset_Management_Dataset_500 (1).csv"
```

The importer creates/updates departments, locations, vendors and employees and then imports/updates each asset using `Asset ID` as the stable unique identifier.

## 5. Run

```bash
python manage.py runserver
```

Open `http://127.0.0.1:8000/accounts/login/`.

## Production hardening to add before company-wide deployment

Use a real `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, HTTPS, secure cookies, database backups, a managed PostgreSQL instance, corporate SSO/LDAP or OIDC, role-based permission groups, email notifications for warranty/license expiries, file attachments, approval workflows for transfers/disposals, scheduled backups, and centralized monitoring.
