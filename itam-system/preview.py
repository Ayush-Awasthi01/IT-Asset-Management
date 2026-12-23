"""Serve an isolated local PostgreSQL preview behind cloudflared."""
from dotenv import load_dotenv
from waitress import serve
from werkzeug.middleware.proxy_fix import ProxyFix

if __name__ == "__main__":
    if not load_dotenv("instance/preview.env", override=True):
        raise SystemExit("Create instance/preview.env before starting the preview.")
    from app import create_app
    app = create_app()
    if not app.config.get("PRODUCTION") or not app.config["SESSION_COOKIE_SECURE"]:
        raise SystemExit("Preview requires production configuration and secure cookies.")
    # Only cloudflared and local processes can reach this loopback socket.
    serve(ProxyFix(app, x_for=1, x_proto=1), host="127.0.0.1", port=8357,
          threads=4, max_request_body_size=app.config["MAX_CONTENT_LENGTH"],
          trusted_proxy="127.0.0.1", trusted_proxy_headers={"x-forwarded-proto", "x-forwarded-for"})
