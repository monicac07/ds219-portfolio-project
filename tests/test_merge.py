from datetime import date, datetime

from inbox_tracker.classify import classify
from inbox_tracker.demo_source import load_demo_emails
from inbox_tracker.merge import merge, normalize
from inbox_tracker.models import APPLIED, CODING, HIREVUE, NEEDS_REVIEW, Email, Event


def event(kind, company, role, day, deadline=None):
    email = Email(id=f"{kind}-{day}", sender="x", subject="s", date=datetime(2026, 11, day), body="")
    return Event(kind, company, role, deadline, False, email)


def test_applied_then_coding_is_one_row():
    rows = merge([
        event(APPLIED, "Northwind", "Data Engineering Intern", 10),
        event(CODING, "Northwind", "Data Engineering Intern", 18, date(2026, 12, 12)),
    ])
    assert len(rows) == 1
    assert rows[0].status == "Coding Assessment requested"
    assert rows[0].deadline == date(2026, 12, 12)
    assert len(rows[0].emails) == 2


def test_latest_email_wins_even_if_given_out_of_order():
    rows = merge([
        event(HIREVUE, "Bluefin", "SWE Intern", 20),
        event(APPLIED, "Bluefin", "SWE Intern", 12),
    ])
    assert rows[0].status == "HireVue requested"


def test_new_stage_drops_old_deadline():
    rows = merge([
        event(CODING, "Acme", "Data Intern", 10, date(2026, 11, 15)),
        event(HIREVUE, "Acme", "Data Intern", 20),
    ])
    assert rows[0].status == "HireVue requested"
    assert rows[0].deadline is None


def test_invite_without_role_needs_review_and_lists_possible_match():
    rows = merge([
        event(APPLIED, "Harborview", "Data Analyst Intern", 14),
        event(CODING, "Harborview", None, 28),
    ])
    assert len(rows) == 2
    review = rows[0]
    assert review.status == NEEDS_REVIEW
    assert review.role == "(unclear)"
    assert "Possible match: Data Analyst Intern" in review.note
    assert rows[1].status == "Applied"  # the application is not changed


def test_invite_without_company_needs_review():
    rows = merge([event(CODING, None, None, 5)])
    assert rows[0].status == NEEDS_REVIEW
    assert rows[0].company == "(unclear)"


def test_two_roles_at_one_company_stay_separate():
    rows = merge([
        event(APPLIED, "Cobalt Labs", "Data Science Intern", 1),
        event(APPLIED, "Cobalt Labs", "Machine Learning Intern", 2),
    ])
    assert len(rows) == 2


def test_normalize_ignores_case_suffixes_and_years():
    assert normalize("Northwind Analytics, Inc.") == normalize("northwind analytics")
    assert normalize("Summer 2027 Data Internship") == normalize("Data Intern")


def test_demo_table_matches_expected():
    """The demo and the README example must stay in sync with this table."""
    events = [e for e in map(classify, load_demo_emails()) if e]
    table = [
        (r.company, r.role, r.status, r.deadline, len(r.emails)) for r in merge(events)
    ]
    assert table == [
        ("Harborview Health", "(unclear)", NEEDS_REVIEW, date(2026, 12, 5), 1),
        ("Juniper Bank", "Quantitative Analyst Intern", "Online Assessment requested", date(2026, 12, 8), 1),
        ("Northwind Analytics", "Data Engineering Intern", "Coding Assessment requested", date(2026, 12, 12), 2),
        ("Bluefin Robotics", "Software Engineering Intern", "HireVue requested", None, 2),
        ("Cobalt Labs", "Data Science Intern", "Applied", None, 1),
        ("Cobalt Labs", "Machine Learning Intern", "Applied", None, 1),
        ("Harborview Health", "Data Analyst Intern", "Applied", None, 1),
    ]
