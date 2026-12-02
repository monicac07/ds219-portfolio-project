"""Read recent recruiting emails from Gmail (read-only) as Email objects.

Nothing here writes to disk. Credentials and messages stay in memory.
"""

import base64
import binascii
import html
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .models import Email

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

# Narrows the search to likely recruiting mail; classify() still decides.
SEARCH = (
    "(from:(greenhouse.io OR lever.co OR myworkday.com OR ashbyhq.com OR "
    "hackerrank.com OR codesignal.com OR codility.com OR hirevue.com) OR "
    'subject:(application OR applying OR assessment OR hirevue OR "coding challenge" '
    "OR invitation))"
)


def build_query(days: int) -> str:
    return f"newer_than:{days}d {SEARCH}"


# --- Sign-in ---------------------------------------------------------------


def make_flow(client_file, redirect_uri, state=None, code_verifier=None):
    """Google OAuth flow for gmail.readonly. Imported lazily so tests and the
    demo never need Google's libraries to be configured."""
    from google_auth_oauthlib.flow import Flow

    return Flow.from_client_secrets_file(
        client_file,
        scopes=SCOPES,
        redirect_uri=redirect_uri,
        state=state,
        code_verifier=code_verifier,
    )


def build_service(credentials):
    from googleapiclient.discovery import build

    return build("gmail", "v1", credentials=credentials, cache_discovery=False)


# --- Turning Gmail messages into Emails ------------------------------------


def _decode(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")


def _parts(part: dict):
    yield part
    for child in part.get("parts") or []:
        yield from _parts(child)


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*", "\n", text).strip()


def parse_message(message: dict) -> Email | None:
    """Gmail API message (format='full') -> Email, or None if unreadable."""
    payload = message.get("payload") or {}
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}

    plain, rich = [], []
    for part in _parts(payload):
        data = (part.get("body") or {}).get("data")
        if not data:
            continue
        try:
            text = _decode(data)
        except (ValueError, binascii.Error):
            continue
        mime = part.get("mimeType", "")
        if mime == "text/plain":
            plain.append(text)
        elif mime == "text/html":
            rich.append(html_to_text(text))

    body = "\n".join(plain) or "\n".join(rich)
    subject = headers.get("subject", "")
    if not body.strip():
        return None

    sent = None
    try:
        sent = parsedate_to_datetime(headers["date"])
    except (KeyError, TypeError, ValueError, IndexError):
        if message.get("internalDate"):
            sent = datetime.fromtimestamp(int(message["internalDate"]) / 1000, tz=timezone.utc)

    return Email(
        id=message["id"],
        sender=headers.get("from", ""),
        subject=subject,
        date=sent,
        body=body,
        link=f"https://mail.google.com/mail/u/0/#all/{message['id']}",
    )


def fetch_emails(service, days: int, max_messages: int) -> tuple[list[Email], int]:
    """Return (emails, number_skipped). Raises Google API errors to the caller."""
    ids: list[str] = []
    page_token = None
    while len(ids) < max_messages:
        response = (
            service.users()
            .messages()
            .list(
                userId="me",
                q=build_query(days),
                maxResults=min(100, max_messages - len(ids)),
                pageToken=page_token,
            )
            .execute()
        )
        ids += [m["id"] for m in response.get("messages", [])]
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    emails, skipped = [], 0
    for message_id in ids[:max_messages]:
        message = (
            service.users().messages().get(userId="me", id=message_id, format="full").execute()
        )
        try:
            email = parse_message(message)
        except (KeyError, TypeError, ValueError):
            email = None
        if email:
            emails.append(email)
        else:
            skipped += 1
    return emails, skipped
