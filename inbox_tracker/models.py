"""Data shapes shared by the demo, Gmail, the classifier, and the page."""

from dataclasses import dataclass, field
from datetime import date, datetime

# Email kinds the classifier can return.
APPLIED = "applied"
CODING = "coding"
HIREVUE = "hirevue"
ONLINE = "online"
COMPLETED = "completed"

# Status labels shown in the table. Invites are "requested", never "completed".
STATUS_LABELS = {
    APPLIED: "Applied",
    CODING: "Coding Assessment requested",
    HIREVUE: "HireVue requested",
    ONLINE: "Online Assessment requested",
    COMPLETED: "Assessment completed",
}
NEEDS_REVIEW = "Needs Review"

INVITE_NAMES = {
    APPLIED: "application confirmation",
    CODING: "coding assessment invite",
    HIREVUE: "HireVue invite",
    ONLINE: "online assessment invite",
    COMPLETED: "assessment completion email",
}


@dataclass(frozen=True)
class Email:
    """One email, from the demo file or from Gmail."""

    id: str
    sender: str
    subject: str
    date: datetime | None
    body: str
    link: str | None = None


@dataclass
class Event:
    """What one recruiting email tells us."""

    kind: str
    company: str | None
    role: str | None
    deadline: date | None
    deadline_from_email_date: bool
    email: Email


@dataclass
class Row:
    """One line in the table."""

    company: str
    role: str
    status: str
    deadline: date | None = None
    deadline_from_email_date: bool = False
    note: str = ""
    emails: list[Email] = field(default_factory=list)

    @property
    def needs_review(self) -> bool:
        return self.status == NEEDS_REVIEW
