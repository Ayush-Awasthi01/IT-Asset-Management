"""Production entry point for the Cloudflare-fronted service."""
import os
from app import create_app
from app.origin import protect

app = create_app()
if not app.config.get("PRODUCTION") or not app.config["SESSION_COOKIE_SECURE"]:
    raise RuntimeError("Production mode and TLS cookies required")
for key in ("MFA_ENCRYPTION_KEY", "AUDIT_SIGNING_KEY"):
    if len(os.getenv(key, "")) < 32:
        raise RuntimeError(f"Missing {key}")
def run_reminders():
    from app.operations.intelligence import reminders
    with app.app_context():
        reminders()


app.wsgi_app = protect(app.wsgi_app, os.environ["PUBLIC_ORIGIN"], os.environ["EDGE_SECRET"], run_reminders)
