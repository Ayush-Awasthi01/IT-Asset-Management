import pytest
from werkzeug.test import Client
from werkzeug.wrappers import Request, Response
from app.origin import protect


@Request.application
def echo(request):
    assert "X-Assetops-Key" not in request.headers
    return Response(request.url_root + request.remote_addr)


def test_origin():
    secret = "a" * 64
    with pytest.raises(ValueError):
        protect(echo, "http://example.org", secret)
    with pytest.raises(ValueError):
        protect(echo, "https://example.org", "")
    jobs = []
    client = Client(protect(echo, "https://example.org", secret, lambda: jobs.append(True)))
    job = {"X-Assetops-Key": secret, "X-Assetops-Job": "reminders"}
    assert client.get("/internal/reminders", headers=job).status_code == 403
    assert client.post("/internal/reminders", headers=job).status_code == 204
    assert jobs == [True]
    assert client.get("/live").status_code == 200
    assert client.post("/live").status_code == 403
    assert client.get("/login").status_code == 403
    headers = {"X-Assetops-Key": secret, "X-Forwarded-For": "192.0.2.2"}
    assert client.get("/", headers=headers).status_code == 400
    headers["X-Assetops-IP"] = "2001:db8::1"
    assert client.get("/", headers=headers).text == "https://example.org/2001:db8::1"
