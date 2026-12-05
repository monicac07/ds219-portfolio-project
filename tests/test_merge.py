from datetime import date, datetime

from inbox_tracker.classify import classify
from inbox_tracker.demo_source import load_demo_emails
from inbox_tracker.merge import merge, normalize
from inbox_tracker.models import APPLIED, CODING, COMPLETED, HIREVUE, NEEDS_REVIEW, Email, Event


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
        ("Northwind Analytics", "Data Engineering Intern", "Coding Assessment requested", date(2026, 12, 12), 3),
        ("Bluefin Robotics", "Software Engineering Intern", "HireVue requested", None, 2),
        ("Cobalt Labs", "Data Science Intern", "Applied", None, 1),
        ("Cobalt Labs", "Machine Learning Intern", "Applied", None, 1),
        ("Harborview Health", "Data Analyst Intern", "Applied", None, 1),
    ]


def test_reminders_without_company_group_under_known_company():
    """Several reminder emails for one company become one row, not many."""
    def email(i, subject, body=""):
        return Email(id=f"r{i}", sender="CodeSignal <x@codesignal.example.com>",
                     subject=subject, date=datetime(2026, 11, 10 + i), body=body)

    emails = [
        Email(id="a", sender="Northwind <jobs@northwind.example.com>",
              subject="Thank you for applying", date=datetime(2026, 11, 1),
              body="Thank you for applying to Northwind for the Software Engineering Intern role."),
        email(1, "Next Step: Complete the Northwind General Coding Assessment on CodeSignal"),
        email(2, "[Reminder] Action Required: Complete the Northwind coding assessment"),
        email(3, "Final Reminder: Your Northwind coding assessment expires soon!"),
        email(4, "Reset password link", "Reset your password here."),
        email(5, "Assessment completed: General Coding Assessment",
              "You have completed the Northwind General Coding Assessment."),
    ]
    rows = merge([e for e in map(classify, emails) if e])
    assert len(rows) == 2
    review, applied = rows
    assert review.company == "Northwind" and review.status == NEEDS_REVIEW
    assert len(review.emails) == 4  # 3 invites + the completion email; reset is ignored
    assert applied.role == "Software Engineering Intern" and applied.status == "Applied"


def test_completion_email_with_role_updates_the_row():
    rows = merge([
        event(CODING, "Acme", "Data Intern", 10),
        event(COMPLETED, "Acme", "Data Intern", 20),
    ])
    assert rows[0].status == "Assessment completed"


# --- Reminders (tester feedback: duplicate rows from reminder emails) -----


def reminder(kind, company, day, subject="Reminder: complete your assessment"):
    email = Email(id=f"rem-{day}", sender="x", subject=subject, date=datetime(2026, 11, day), body="")
    return Event(kind, company, None, None, False, email)


def test_reminder_joins_the_one_application_at_that_stage():
    rows = merge([
        event(APPLIED, "Acme", "Data Intern", 1),
        event(CODING, "Acme", "Data Intern", 5, date(2026, 12, 1)),
        reminder(CODING, "Acme", 9),
    ])
    assert len(rows) == 1
    assert rows[0].status == "Coding Assessment requested"
    assert len(rows[0].emails) == 3


def test_reminder_stays_needs_review_when_two_applications_match():
    rows = merge([
        event(CODING, "Acme", "Data Intern", 5),
        event(CODING, "Acme", "ML Intern", 6),
        reminder(CODING, "Acme", 9),
    ])
    assert [r.status for r in rows].count(NEEDS_REVIEW) == 1


def test_reminder_for_a_stage_not_yet_seen_needs_review():
    rows = merge([
        event(APPLIED, "Acme", "Data Intern", 1),
        reminder(HIREVUE, "Acme", 9, "Reminder: your HireVue interview"),
    ])
    assert rows[0].status == NEEDS_REVIEW


def test_new_invite_without_role_is_not_treated_as_reminder():
    rows = merge([
        event(CODING, "Acme", "Data Intern", 5),
        reminder(CODING, "Acme", 9, subject="Complete your coding assessment"),
    ])
    assert len(rows) == 2  # not a reminder, so it isn't attached
