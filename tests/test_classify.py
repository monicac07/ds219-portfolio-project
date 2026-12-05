from datetime import date, datetime

from inbox_tracker.classify import classify, find_deadline
from inbox_tracker.models import APPLIED, CODING, HIREVUE, ONLINE, Email

SENT = datetime(2026, 11, 20, 10, 0)


def make(subject="", body="", sender="Someone <a@example.com>", sent=SENT):
    return Email(id="t", sender=sender, subject=subject, date=sent, body=body)


def test_application_confirmation():
    event = classify(make(
        "Thank you for applying",
        "Thank you for applying to Acme Data. We received your application "
        "for the Data Engineering Intern position.",
    ))
    assert event.kind == APPLIED
    assert event.company == "Acme Data"
    assert event.role == "Data Engineering Intern"
    assert event.deadline is None


def test_confirmation_never_gets_a_deadline():
    event = classify(make(
        "Application received",
        "Thanks for applying to Acme Data for the Data Intern role. "
        "We will reply by December 20, 2026.",
    ))
    assert event.kind == APPLIED
    assert event.deadline is None


def test_hackerrank_invite_from_platform_sender():
    event = classify(make(
        "Coding test invitation",
        "Acme Data has invited you to a test for the Software Engineering Intern role. "
        "Please complete it by Dec 4.",
        sender="HackerRank <invites@hackerrank.example.com>",
    ))
    assert event.kind == CODING
    assert event.company == "Acme Data"
    assert event.role == "Software Engineering Intern"
    assert event.deadline == date(2026, 12, 4)
    assert event.deadline_from_email_date is False


def test_hirevue_invite():
    event = classify(make(
        "Your HireVue interview",
        "Acme Data would like to invite you to a HireVue interview for the "
        "Product Design Intern position.",
    ))
    assert event.kind == HIREVUE
    assert event.role == "Product Design Intern"


def test_online_assessment():
    event = classify(make("Online assessment", "Please complete the online assessment."))
    assert event.kind == ONLINE


def test_not_recruiting_is_ignored():
    assert classify(make("Housing application open", "Apply by Dec 15.")) is None
    assert classify(make("Pizza order", "Your order is on its way.")) is None


def test_rejection_is_ignored_in_mvp():
    email = make(
        "Update on your application",
        "Thank you for applying to Acme Data. Unfortunately, we will not be moving forward.",
    )
    assert classify(email) is None


def test_unclear_role_is_not_guessed():
    event = classify(make(
        "Coding assessment",
        "On behalf of Acme Data, please take this coding assessment for our "
        "Summer 2027 Internship program.",
    ))
    assert event.company == "Acme Data"
    assert event.role is None


def test_platform_name_is_not_used_as_company():
    event = classify(make(
        "Your coding assessment", "Please take the coding assessment.",
        sender="CodeSignal <no-reply@codesignal.example.com>",
    ))
    assert event.company is None


def test_company_from_sender_display_name():
    event = classify(make(
        "Thank you for your application",
        "We received your application for the Data Intern role.",
        sender="Cobalt Labs Recruiting <jobs@cobalt.example.com>",
    ))
    assert event.company == "Cobalt Labs"


def test_deadline_relative_days_uses_email_date():
    deadline, derived = find_deadline(make("x", "Please complete it within 5 days."))
    assert deadline == date(2026, 11, 25)
    assert derived is True


def test_deadline_business_days_skip_weekend():
    # Fri Nov 20 2026 + 3 business days = Wed Nov 25
    deadline, _ = find_deadline(make("x", "Complete within 3 business days."))
    assert deadline == date(2026, 11, 25)


def test_deadline_without_year_rolls_into_next_year():
    deadline, _ = find_deadline(make("x", "Due by Jan 5.", sent=datetime(2026, 12, 20)))
    assert deadline == date(2027, 1, 5)


def test_date_without_deadline_word_is_not_a_deadline():
    deadline, _ = find_deadline(make("x", "We sent this on November 18, 2026."))
    assert deadline is None


def test_no_date_and_no_year_means_no_deadline():
    deadline, _ = find_deadline(make("x", "Complete by Dec 4.", sent=None))
    assert deadline is None


# --- Patterns seen in a real inbox (rewritten with a made-up company) -----

from inbox_tracker.models import COMPLETED  # noqa: E402

CODESIGNAL = "CodeSignal <no-reply@codesignal.example.com>"


def test_company_from_the_company_coding_assessment():
    event = classify(make(
        "[Reminder] Action Required: Complete the Northwind coding assessment",
        "Your assessment link is below.", sender=CODESIGNAL,
    ))
    assert event.kind == CODING and event.company == "Northwind"


def test_company_from_your_company_assessment_expires():
    event = classify(make(
        "Final Reminder: Your Northwind coding assessment expires soon!",
        "Don't miss the deadline.", sender=CODESIGNAL,
    ))
    assert event.company == "Northwind"


def test_company_and_role_from_your_company_role_application():
    event = classify(make(
        "Quick update on your Northwind Software Engineering Intern application",
        "Please complete the coding assessment on CodeSignal.",
    ))
    assert event.company == "Northwind"
    assert event.role == "Software Engineering Intern"


def test_password_reset_is_not_an_invite():
    assert classify(make("Reset password link", "Click to reset your password.", sender=CODESIGNAL)) is None


def test_completed_assessment_is_its_own_status():
    event = classify(make(
        "Assessment completed: General Coding Assessment",
        "You have completed the General Coding Assessment.", sender=CODESIGNAL,
    ))
    assert event.kind == COMPLETED


def test_job_id_is_removed_from_role():
    event = classify(make(
        "Application received",
        "Thank you for applying to Northwind. Role: R-2630029 Summer 2027 Software Engineering Intern",
    ))
    assert "2630029" not in event.role
    assert event.role.endswith("Software Engineering Intern")


def test_company_name_alone_does_not_start_with_a_job_word():
    # "your Data Analyst Intern application" must not make "Data" a company.
    event = classify(make("Thanks", "Thank you for your Data Analyst Intern application."))
    assert event is None or event.company != "Data"
