"""Gmail parsing tests. All messages are fictional and shaped like Gmail API
responses; nothing here calls Google."""

import base64

from inbox_tracker.app import build_rows
from inbox_tracker.gmail_source import build_query, fetch_emails, parse_message


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def message(msg_id, parts, headers=None, internal_date=None):
    headers = headers if headers is not None else [
        {"name": "From", "value": "Acme Data Recruiting <jobs@acme.example.com>"},
        {"name": "Subject", "value": "Thank you for applying"},
        {"name": "Date", "value": "Tue, 10 Nov 2026 09:15:00 -0500"},
    ]
    msg = {"id": msg_id, "payload": {"mimeType": "multipart/alternative", "headers": headers, "parts": parts}}
    if internal_date:
        msg["internalDate"] = internal_date
    return msg


PLAIN = {"mimeType": "text/plain", "body": {"data": b64(
    "Thank you for applying to Acme Data for the Data Engineering Intern role."
)}}
HTML = {"mimeType": "text/html", "body": {"data": b64(
    "<p>Thank you for applying to <b>Acme Data</b>.</p><p>Role: Data Engineering Intern</p>"
)}}


def test_plain_text_message():
    email = parse_message(message("m1", [PLAIN, HTML]))
    assert "Data Engineering Intern" in email.body
    assert "<" not in email.body
    assert email.date.year == 2026
    assert email.link.endswith("#all/m1")


def test_html_only_message_is_converted_to_text():
    email = parse_message(message("m2", [HTML]))
    assert "Acme Data" in email.body and "<b>" not in email.body


def test_nested_multipart():
    nested = {"mimeType": "multipart/mixed", "parts": [{"mimeType": "multipart/alternative", "parts": [PLAIN]}]}
    email = parse_message(message("m3", [nested]))
    assert "Data Engineering Intern" in email.body


def test_missing_date_header_uses_internal_date():
    headers = [{"name": "Subject", "value": "Thank you for applying"}]
    email = parse_message(message("m4", [PLAIN], headers=headers, internal_date="1795000000000"))
    assert email.date is not None


def test_empty_message_is_skipped():
    assert parse_message(message("m5", [])) is None


def test_gmail_and_demo_use_same_rows():
    rows = build_rows([parse_message(message("m1", [PLAIN]))])
    assert rows[0].company == "Acme Data"
    assert rows[0].status == "Applied"


class FakeRequest:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result


class FakeGmail:
    """Just enough of the Gmail client for fetch_emails()."""

    def __init__(self, pages, messages):
        self.pages, self.stored, self.list_calls = pages, messages, []

    def users(self):
        return self

    def list(self, **kwargs):
        self.list_calls.append(kwargs)
        return FakeRequest(self.pages[len(self.list_calls) - 1])

    def get(self, userId, id, format):
        return FakeRequest(self.stored[id])

    def messages(self):
        return self


def test_fetch_emails_pages_and_counts_skipped():
    pages = [
        {"messages": [{"id": "m1"}], "nextPageToken": "p2"},
        {"messages": [{"id": "m5"}]},
    ]
    service = FakeGmail(pages, {"m1": message("m1", [PLAIN]), "m5": message("m5", [])})
    emails, skipped = fetch_emails(service, days=30, max_messages=10)
    assert [e.id for e in emails] == ["m1"]
    assert skipped == 1
    assert service.list_calls[0]["q"].startswith("newer_than:30d")


def test_query_is_limited_to_recent_mail():
    assert build_query(14).startswith("newer_than:14d ")
