"""Authenticate the Cloudflare Worker before Flask parses sessions or forms."""
from hmac import compare_digest
from ipaddress import ip_address
from urllib.parse import urlsplit
from werkzeug.wrappers import Response


def protect(application, origin, secret, reminders=None):
    host = urlsplit(origin).hostname
    if not host or origin != "https://" + host or len(secret) < 32:
        raise ValueError("Canonical HTTPS origin and strong edge key required")

    def gate(environ, start):
        if environ["PATH_INFO"] == "/live" and environ["REQUEST_METHOD"] in ("HEAD", "GET"):
            return Response("ok")(environ, start)
        key = environ.pop("HTTP_X_ASSETOPS_KEY", "")
        if not compare_digest(key.encode(), secret.encode()):
            return Response(status=403)(environ, start)
        if environ.pop("HTTP_X_ASSETOPS_JOB", "") == "reminders" and reminders:
            if environ["PATH_INFO"] != "/internal/reminders" or environ["REQUEST_METHOD"] != "POST":
                return Response(status=403)(environ, start)
            reminders()
            return Response(status=204)(environ, start)
        try:
            client = ip_address(environ.pop("HTTP_X_ASSETOPS_IP", ""))
        except ValueError:
            return Response(status=400)(environ, start)
        for name in list(environ):
            if name.startswith(("HTTP_FORWARDED", "HTTP_X_FORWARDED", "HTTP_CF_", "HTTP_X_REAL_IP")):
                del environ[name]
        environ.update(HTTP_HOST=host, SERVER_NAME=host, SERVER_PORT="443", REMOTE_ADDR=str(client))
        environ["wsgi.url_scheme"] = "https"
        return application(environ, start)

    return gate
