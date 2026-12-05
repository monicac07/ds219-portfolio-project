"""Combine Events into table Rows: one row per company + role.

Pure functions only: no network, Flask, or Google imports.
"""

import re
from dataclasses import replace
from datetime import datetime, timezone

from .models import APPLIED, INVITE_NAMES, NEEDS_REVIEW, STATUS_LABELS, Event, Row

_DROP_WORDS = {
    "inc", "llc", "ltd", "corp", "corporation", "co", "the", "company",
    "summer", "fall", "spring", "winter",
}
UNCLEAR = "(unclear)"

REMINDER_SIGNS = (
    "reminder", "don't forget", "do not forget", "expires soon", "expiring soon",
    "last chance", "haven't completed", "have not completed", "still waiting",
    "friendly nudge",
)


def is_reminder(event: Event) -> bool:
    text = f"{event.email.subject}\n{event.email.body}".lower()
    return any(sign in text for sign in REMINDER_SIGNS)


def normalize(text: str) -> str:
    """'Northwind Analytics, Inc.' and 'northwind analytics' -> same key."""
    words = re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()
    words = [
        "intern" if w == "internship" else w
        for w in words
        if w not in _DROP_WORDS and not re.fullmatch(r"20\d\d", w)
    ]
    return " ".join(words)


def _sort_time(event: Event) -> datetime:
    sent = event.email.date
    if sent is None:
        return datetime.min
    if sent.tzinfo:  # compare everything in UTC
        sent = sent.astimezone(timezone.utc).replace(tzinfo=None)
    return sent


def fill_known_companies(events: list[Event]) -> list[Event]:
    """If an email names no company we could parse, but its text contains a
    company that another email established, use that name. The email still
    has to say it; nothing is guessed."""
    known = sorted({e.company for e in events if e.company}, key=len, reverse=True)
    filled = []
    for event in events:
        text = f"{event.email.subject}\n{event.email.body}"
        if event.company:
            # "Northwind" parsed, but the email also says "Northwind Analytics",
            # which another email established: use the full name.
            for name in known:
                if (
                    name != event.company
                    and name.lower().startswith(event.company.lower() + " ")
                    and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text)
                ):
                    event = replace(event, company=name)
                    break
        if not event.company:
            for name in known:
                if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text):
                    role = event.role
                    if role and role.lower().startswith(name.lower() + " "):
                        role = role[len(name) + 1:]
                    event = replace(event, company=name, role=role)
                    break
        filled.append(event)
    return filled


def merge(events: list[Event]) -> list[Row]:
    events = sorted(fill_known_companies(events), key=_sort_time)  # oldest first

    rows: dict[tuple, Row] = {}
    known_roles: dict[str, set[str]] = {}  # company key -> role names

    for event in events:
        company_key = normalize(event.company) if event.company else ""
        if event.company and event.role:
            known_roles.setdefault(company_key, set()).add(event.role)

        clear = event.company and (event.role or event.kind == APPLIED)

        if not clear and event.company and event.kind != APPLIED and is_reminder(event):
            # A reminder repeats an invite; it is not a new application. If
            # exactly one application at this company is already at that
            # stage, the reminder belongs to it. Otherwise fall through to
            # Needs Review rather than guess.
            stage = STATUS_LABELS[event.kind]
            matches = [
                r for k, r in rows.items()
                if k[0] == "ok" and k[1] == company_key and r.status == stage
            ]
            if len(matches) == 1:
                matches[0].emails.append(event.email)
                if event.deadline:
                    matches[0].deadline = event.deadline
                    matches[0].deadline_from_email_date = event.deadline_from_email_date
                continue

        if clear:
            key = ("ok", company_key, normalize(event.role or ""))
        else:
            # Invite with no role, or no company: never attach it to a guess.
            key = ("review", company_key or event.email.id)

        row = rows.get(key)
        if row is None:
            row = Row(
                company=event.company or UNCLEAR,
                role=event.role or (UNCLEAR if not clear else "(not stated)"),
                status=NEEDS_REVIEW,
            )
            rows[key] = row
        row.emails.append(event.email)

        if clear:
            new_status = STATUS_LABELS[event.kind]
            if new_status != row.status:
                # A new stage: an older stage's deadline no longer applies.
                row.deadline, row.deadline_from_email_date = None, False
            row.status = new_status
        else:
            what = INVITE_NAMES[event.kind]
            missing = "role" if event.company else "company"
            row.note = f"{what.capitalize()}; {missing} not stated in the email."

        # Within a stage, keep the deadline from the latest email that states one.
        if event.deadline:
            row.deadline = event.deadline
            row.deadline_from_email_date = event.deadline_from_email_date

    # For Needs Review rows, list roles I applied to at that company.
    for key, row in rows.items():
        if key[0] == "review" and key[1] in known_roles:
            roles = ", ".join(sorted(known_roles[key[1]]))
            row.note += f" Possible match: {roles}."

    return sorted(
        rows.values(),
        key=lambda r: (not r.needs_review, r.deadline is None, r.deadline or 0, r.company.lower()),
    )
