"""The one-page web app: Try demo, Connect Gmail, Scan inbox."""

import os
import secrets
from datetime import date
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from . import gmail_source
from .classify import classify
from .config import Settings, get_settings
from .demo_source import load_demo_emails
from .merge import merge

SETUP_HELP = (
    "Gmail isn't set up yet: no OAuth client file at {path}. "
    "Follow 'Set up Gmail access' in the README, or click Try demo."
)


SCOPE_HELP = (
    "Google didn't give the app permission to read your email. Click Connect Gmail "
    "again and tick the box that lets it view your email messages."
)


def explain_gmail_error(status, reason, details, account=None):
    """Turn a Gmail API error into (message, should_disconnect).

    Uses only Google's error code and reason text, never email content."""
    reason = (reason or "").strip()
    codes = " ".join(
        str(d.get("reason", "")) for d in (details or []) if isinstance(d, dict)
    )
    text = f"{reason} {codes}".lower()
    who = account or "This Google account"

    if any(s in text for s in ("accessnotconfigured", "service_disabled", "has not been used")):
        return (
            "The Gmail API is turned off in your Google Cloud project. Enable it "
            "(APIs & Services, Gmail API, Enable), wait a few minutes, then scan again.",
            False,
        )
    if any(s in text for s in ("insufficient", "scope")):
        return SCOPE_HELP, True
    if any(s in text for s in ("admin", "policy", "not allowed", "restricted", "domain")):
        return (
            f"{who} is managed by an organization, such as a school, that blocks this "
            "app. Disconnect and connect a personal Gmail account instead.",
            True,
        )
    if status in (401, 403):
        detail = f": {reason}" if reason else ""
        return (
            f"Gmail refused access (error {status}{detail}). If this is a school or work "
            "account, try a personal Gmail account. Otherwise click Connect Gmail again.",
            True,
        )
    detail = f": {reason}" if reason else ""
    return f"Gmail returned an error ({status}{detail}). Your previous table was kept.", False


def build_rows(emails):
    """The single path both the demo and Gmail use."""
    events = [event for event in map(classify, emails) if event]
    return merge(events)


def create_app(settings: Settings | None = None) -> Flask:
    settings = settings or get_settings()
    app = Flask(__name__)
    app.secret_key = settings.secret_key
    app.config["SETTINGS"] = settings
    if settings.trust_proxy:
        # Hosted behind an HTTPS proxy (for example Render): use the proxy's
        # scheme and host so Google's redirect address is https://...
        app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
        app.config["SESSION_COOKIE_SECURE"] = True

    # Results and Google credentials live only in this process's memory,
    # keyed by a random id in the browser session. Nothing goes to disk.
    store: dict[str, dict] = {}
    app.extensions["inbox_store"] = store

    def state() -> dict:
        sid = session.get("sid")
        if sid not in store:
            sid = secrets.token_hex(16)
            session["sid"] = sid
            store[sid] = {"rows": [], "source": "", "creds": None, "account": None}
        return store[sid]

    @app.template_filter("nice_date")
    def nice_date(value):
        return f"{value:%b} {value.day}, {value.year}" if value else ""

    @app.template_filter("days_left")
    def days_left(value):
        if not value:
            return ""
        days = (value - date.today()).days
        if days < 0:
            return "passed"
        if days == 0:
            return "due today"
        return "1 day left" if days == 1 else f"{days} days left"

    @app.get("/")
    def index():
        st = state()
        rows = st["rows"]
        return render_template(
            "index.html",
            review_rows=[r for r in rows if r.needs_review],
            tracked_rows=[r for r in rows if not r.needs_review],
            rows=rows,
            source=st["source"],
            connected=st["creds"] is not None,
            account=st.get("account"),
            today=date.today(),
            settings=settings,
        )

    @app.post("/demo")
    def demo():
        st = state()
        emails = load_demo_emails()
        st["rows"] = build_rows(emails)
        st["source"] = "Demo: fictional emails"
        flash(f"Demo loaded: {len(emails)} fictional emails, {len(st['rows'])} rows.")
        return redirect(url_for("index"))

    @app.get("/connect")
    def connect():
        client_file = settings.client_secrets
        if not Path(client_file).is_file():
            flash(SETUP_HELP.format(path=client_file), "error")
            return redirect(url_for("index"))
        _allow_http_on_localhost()
        try:
            flow = gmail_source.make_flow(client_file, url_for("oauth2callback", _external=True))
            auth_url, oauth_state = flow.authorization_url(access_type="online", prompt="select_account")
        except (ValueError, KeyError, OSError):
            flash(f"Couldn't read {client_file}. Is it the JSON file Google gave you?", "error")
            return redirect(url_for("index"))
        session["oauth_state"] = oauth_state
        session["code_verifier"] = flow.code_verifier
        return redirect(auth_url)

    @app.get("/oauth2callback")
    def oauth2callback():
        error = request.args.get("error")
        if error == "admin_policy_enforced":
            flash(
                "Your organization, such as your school, blocks this app for that account. "
                "Connect a personal Gmail account instead.",
                "error",
            )
            return redirect(url_for("index"))
        if error:
            flash("Gmail sign-in was cancelled. Nothing was connected.", "error")
            return redirect(url_for("index"))
        expected = session.pop("oauth_state", None)
        verifier = session.pop("code_verifier", None)
        if not expected or request.args.get("state") != expected:
            flash("That sign-in link expired. Click Connect Gmail again.", "error")
            return redirect(url_for("index"))
        _allow_http_on_localhost()
        try:
            flow = gmail_source.make_flow(
                settings.client_secrets,
                url_for("oauth2callback", _external=True),
                state=expected,
                code_verifier=verifier,
            )
            flow.fetch_token(authorization_response=request.url)
        except Exception as exc:  # oauthlib raises many error types
            flash(f"Google sign-in failed ({type(exc).__name__}). Try again.", "error")
            return redirect(url_for("index"))
        creds = flow.credentials
        granted = getattr(creds, "granted_scopes", None)
        if granted is not None and gmail_source.SCOPES[0] not in granted:
            flash(SCOPE_HELP, "error")
            return redirect(url_for("index"))
        st = state()
        st["creds"], st["account"] = creds, _account_email(creds)
        who = f" as {st['account']}" if st["account"] else ""
        flash(f"Gmail connected{who} (read-only). Click Scan inbox.")
        return redirect(url_for("index"))

    @app.post("/scan")
    def scan():
        st = state()
        if st["creds"] is None:
            flash("Connect Gmail first, or click Try demo.", "error")
            return redirect(url_for("index"))
        try:
            service = gmail_source.build_service(st["creds"])
            emails, skipped = gmail_source.fetch_emails(
                service, settings.scan_days, settings.max_messages
            )
        except Exception as exc:
            _handle_scan_error(st, exc)
            return redirect(url_for("index"))

        st["rows"] = build_rows(emails)
        st["source"] = f"Gmail: last {settings.scan_days} days"
        if st["rows"]:
            flash(f"Scanned {len(emails)} emails; {len(st['rows'])} rows.")
        else:
            flash(f"No recruiting emails found in the last {settings.scan_days} days.")
        if skipped:
            flash(f"{skipped} emails could not be read and were skipped.", "error")
        return redirect(url_for("index"))

    @app.post("/disconnect")
    def disconnect():
        st = state()
        st["creds"], st["account"] = None, None
        if st["source"].startswith("Gmail"):
            st["rows"], st["source"] = [], ""
        flash("Gmail disconnected. Results from your inbox were cleared.")
        return redirect(url_for("index"))

    return app


def _account_email(creds) -> str | None:
    """The signed-in Gmail address, shown so you can tell which account is
    connected. Kept in memory only."""
    try:
        service = gmail_source.build_service(creds)
        return service.users().getProfile(userId="me").execute().get("emailAddress")
    except Exception:
        return None


def _allow_http_on_localhost() -> None:
    """oauthlib refuses plain http unless told otherwise. Only allow that for
    a page opened on this computer."""
    host = request.host.split(":")[0]
    if host in ("localhost", "127.0.0.1"):
        os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"


def _handle_scan_error(st: dict, exc: Exception) -> None:
    from google.auth.exceptions import RefreshError, TransportError
    from googleapiclient.errors import HttpError

    if isinstance(exc, RefreshError):
        st["creds"], st["account"] = None, None
        flash("Your Google sign-in expired. Click Connect Gmail again.", "error")
    elif isinstance(exc, HttpError):
        message, disconnect = explain_gmail_error(
            exc.status_code, exc.reason, exc.error_details, st.get("account")
        )
        if disconnect:
            st["creds"], st["account"] = None, None
        flash(message, "error")
    elif isinstance(exc, (TransportError, OSError)):
        flash("Couldn't reach Gmail. Check your internet connection and try again.", "error")
    else:
        flash(f"Scan failed ({type(exc).__name__}). Your previous table was kept.", "error")
