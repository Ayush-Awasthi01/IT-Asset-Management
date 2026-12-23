"""Authentication flow tests."""


def test_login_page_renders(client):
    resp = client.get("/login")
    assert resp.status_code == 200
    assert b"Sign in" in resp.data


def test_login_success_reaches_dashboard(client, login):
    resp = login()
    assert resp.status_code == 200
    # landed on an authenticated page
    assert b"AssetOps" in resp.data


def test_login_rejects_bad_password(client, login):
    resp = login(password="wrong-password")
    assert resp.status_code == 200
    assert b"Invalid credentials" in resp.data
    # still unauthenticated: dashboard bounces to login
    follow = client.get("/dashboard/", follow_redirects=False)
    assert follow.status_code == 302
    assert "/login" in follow.headers["Location"]


def test_anonymous_is_redirected_to_login(client):
    resp = client.get("/dashboard/", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_logout_clears_session(client, login):
    login()
    client.post("/logout")
    resp = client.get("/dashboard/", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_root_redirects(client):
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
