# syntax=docker/dockerfile:1

FROM python:3.12-slim

# psycopg2-binary and Pillow ship self-contained manylinux wheels, so no build
# toolchain or system libraries are required at build time.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FLASK_APP=run.py \
    FLASK_ENV=production

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Run as a non-root user; ensure writable dirs for the SQLite fallback,
# uploads, and instance logs.
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p instance uploads \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Default command; docker-compose overrides this to first apply migrations and
# seed data. For a standalone container you must run `flask db upgrade`
# (and optionally `flask seed-data`) against your database first.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "3", "wsgi:app"]
