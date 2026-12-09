from datetime import datetime

import pytest

from inbox_tracker import gmail_source
from inbox_tracker.app import create_app
from inbox_tracker.config import Settings
from inbox_tracker.models import Email


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        client_secrets=str(tmp_path / "missing.json"),
        scan_days=30,
        max_messages=10,
        host="127.0.0.1",
        port=5000,
        secret_key="test",
    )
    app = create_app(settings)
    app.config["TESTING"] = True
    return app.test_client()


def page(client):
    return client.get("/").get_data(as_text=True)


def test_home_page_loads(client):
    html = page(client)
    assert "Try demo" in html and "Connect Gmail" in html


def test_try_demo_fills_table(client):
    client.post("/demo")
    html = page(client)
    assert "Northwind Analytics" in html
    assert "Coding Assessment requested" in html
    assert "Needs Review" in html
    assert "Dec 12, 2026" in html
    assert "(from email date)" in html
    assert "Spring housing" not in html  # non-recruiting email ignored


def test_scan_before_connecting_explains(client):
    client.post("/scan")
    assert "Connect Gmail first" in page(client)


def test_connect_without_client_file_shows_setup_help(client):
    response = client.get("/connect")
    assert response.status_code == 302
    assert "Gmail isn&#39;t set up yet" in page(client)


def test_cancelled_sign_in(client):
    client.get("/oauth2callback?error=access_denied")
    assert "sign-in was cancelled" in page(client)


def test_callback_with_wrong_state_is_rejected(client):
    client.get("/oauth2callback?state=forged&code=abc")
    assert "expired" in page(client)


def test_scan_uses_same_logic_and_handles_errors(client, monkeypatch):
    from google.auth.exceptions import RefreshError

    email = Email(
        id="g1", sender="Acme <a@example.com>", subject="Thank you for applying",
        date=datetime(2026, 11, 10),
        body="Thank you for applying to Acme Data for the Data Intern role.",
    )
    monkeypatch.setattr(gmail_source, "build_service", lambda creds: object())

    client.get("/")
    _set_creds(client, "fake-creds")

    monkeypatch.setattr(gmail_source, "fetch_emails", lambda *a: ([email], 2))
    client.post("/scan")
    html = page(client)
    assert "Acme Data" in html and "Applied" in html
    assert "2 emails could not be read" in html

    def expired(*args):
        raise RefreshError("expired")

    monkeypatch.setattr(gmail_source, "fetch_emails", expired)
    client.post("/scan")
    html = page(client)
    assert "sign-in expired" in html
    assert "Acme Data" in html  # previous table kept
    assert "Connect Gmail" in html  # disconnected


def test_scan_with_no_results(client, monkeypatch):
    monkeypatch.setattr(gmail_source, "build_service", lambda creds: object())
    monkeypatch.setattr(gmail_source, "fetch_emails", lambda *a: ([], 0))
    client.get("/")
    _set_creds(client, "fake-creds")
    client.post("/scan")
    assert "No recruiting emails found in the last 30 days" in page(client)


def _set_creds(client, creds):
    """Mark this browser session as signed in (test only)."""
    with client.session_transaction() as sess:
        sid = sess["sid"]
    client.application.extensions["inbox_store"][sid]["creds"] = creds


# --- Plain-language Gmail errors -----------------------------------------

from inbox_tracker.app import SCOPE_HELP, explain_gmail_error  # noqa: E402


def test_api_turned_off_keeps_connection():
    message, disconnect = explain_gmail_error(
        403, "Gmail API has not been used in project 123 before or it is disabled.",
        [{"reason": "SERVICE_DISABLED"}],
    )
    assert "turned off" in message and disconnect is False


def test_missing_permission_box():
    message, disconnect = explain_gmail_error(
        403, "Request had insufficient authentication scopes.",
        [{"reason": "ACCESS_TOKEN_SCOPE_INSUFFICIENT"}],
    )
    assert message == SCOPE_HELP and disconnect is True


def test_school_account_blocked_names_the_account():
    message, disconnect = explain_gmail_error(
        403, "Access blocked by your administrator's policy.", [], "student@school.example.edu"
    )
    assert "student@school.example.edu is managed by an organization" in message
    assert disconnect is True


def test_unknown_403_shows_googles_reason():
    message, disconnect = explain_gmail_error(403, "Something new", [])
    assert "error 403: Something new" in message and disconnect is True


def test_admin_block_at_sign_in(client):
    client.get("/oauth2callback?error=admin_policy_enforced")
    assert "blocks this app" in page(client)


def test_scan_403_shows_reason_on_page(client, monkeypatch):
    import json

    import httplib2
    from googleapiclient.errors import HttpError

    body = {"error": {"code": 403, "message": "Request had insufficient authentication scopes.",
                      "errors": [{"reason": "insufficientPermissions"}]}}

    def refused(*args):
        raise HttpError(httplib2.Response({"status": 403}), json.dumps(body).encode())

    monkeypatch.setattr(gmail_source, "build_service", lambda creds: object())
    monkeypatch.setattr(gmail_source, "fetch_emails", refused)
    client.get("/")
    _set_creds(client, "fake-creds")
    client.post("/scan")
    html = page(client)
    assert "tick the box" in html
    assert "Connect Gmail" in html  # disconnected so you can reconnect


def test_behind_https_proxy_redirect_uses_https(tmp_path):
    client_file = tmp_path / "client_secret.json"
    client_file.write_text(
        '{"web": {"client_id": "id.example", "client_secret": "not-real", '
        '"auth_uri": "https://accounts.google.com/o/oauth2/auth", '
        '"token_uri": "https://oauth2.googleapis.com/token"}}'
    )
    settings = Settings(str(client_file), 30, 10, "0.0.0.0", 5000, "test", trust_proxy=True)
    app = create_app(settings)
    response = app.test_client().get(
        "/connect",
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "tracker.example.com"},
    )
    assert response.status_code == 302
    assert "redirect_uri=https%3A%2F%2Ftracker.example.com%2Foauth2callback" in response.location
