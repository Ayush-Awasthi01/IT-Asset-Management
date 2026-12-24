"""Serve an isolated local PostgreSQL preview behind cloudflared."""
from dotenv import load_dotenv
from waitress import serve

if __name__ == "__main__":
    if not load_dotenv("instance/preview.env", override=True):
        raise SystemExit("Create instance/preview.env before starting the preview.")
    from app import create_app
    app = create_app()
    if not app.config.get("PRODUCTION") or not app.config["SESSION_COOKIE_SECURE"]:
        raise SystemExit("Preview requires production configuration and secure cookies.")
    # Only cloudflared and local processes can reach this loopback socket.
    if __import__("os").getenv("ENABLE_ALERTS")=="1":
        from threading import Thread
        import time
        from app.operations.intelligence import reminders
        def monitor():
            while True:
                with app.app_context():
                    try:
                        reminders()
                    except Exception:
                        from app.extensions import db
                        db.session.rollback()
                        app.logger.error("Scheduled notification check failed")
                time.sleep(3600)
        Thread(target=monitor,daemon=True).start()
    serve(app, host="127.0.0.1", port=8357,
          threads=4, max_request_body_size=app.config["MAX_CONTENT_LENGTH"],
          trusted_proxy="127.0.0.1", trusted_proxy_headers={"x-forwarded-proto", "x-forwarded-for"})
