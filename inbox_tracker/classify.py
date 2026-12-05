"""Turn one Email into an Event, or None if it is not a recruiting email.

Pure functions only: no network, Flask, or Google imports. Demo emails and
Gmail messages both come through here.

The rule throughout: report only what the email says. If the role, company,
or deadline is not clearly stated, leave it as None.
"""

import re
from datetime import date, datetime, timedelta

from dateutil import parser as dateparser

from .models import APPLIED, CODING, COMPLETED, HIREVUE, ONLINE, Email, Event

# --- What kind of email is it? -------------------------------------------

REJECTION_SIGNS = (
    "unfortunately",
    "not to move forward",
    "not be moving forward",
    "decided to move forward with other",
    "pursue other candidates",
    "position has been filled",
)
# Platform account emails (password resets, sign-in codes) are not invites.
ACCOUNT_SIGNS = (
    "reset your password",
    "password reset",
    "reset password",
    "verify your email",
    "confirm your email",
    "verification code",
    "sign-in code",
    "login code",
    "activate your account",
    "account has been created",
)
# The email itself says the assessment was finished.
COMPLETED_SIGNS = (
    "assessment completed",
    "assessment complete",
    "completed the assessment",
    "completed your assessment",
    "you have completed",
    "you've completed",
    "thank you for completing",
    "thanks for completing",
    "assessment has been submitted",
    "successfully submitted your assessment",
    "successfully completed",
)
HIREVUE_SIGNS = ("hirevue",)
CODING_SIGNS = (
    "hackerrank",
    "codesignal",
    "codility",
    "coderpad",
    "coding challenge",
    "coding assessment",
    "coding test",
    "technical assessment",
    "technical challenge",
    "programming challenge",
)
ONLINE_SIGNS = (
    "online assessment",
    "assessment invitation",
    "invitation to complete an assessment",
    "complete the assessment",
    "complete an assessment",
    "aptitude test",
    "cognitive assessment",
    "personality assessment",
    "game-based assessment",
    "pymetrics",
)
APPLIED_SIGNS = (
    "thank you for applying",
    "thanks for applying",
    "thank you for your application",
    "thanks for your application",
    "received your application",
    "application has been received",
    "application was received",
    "application received",
    "application submitted",
    "successfully applied",
    "successfully submitted your application",
)


def email_kind(email: Email) -> str | None:
    """Return APPLIED, CODING, HIREVUE, ONLINE, COMPLETED, or None (not recruiting)."""
    text = f"{email.sender}\n{email.subject}\n{email.body}".lower()
    if any(sign in text for sign in REJECTION_SIGNS):
        return None  # Rejections are out of scope for the MVP.
    if any(sign in text for sign in ACCOUNT_SIGNS):
        return None
    is_assessment = any(
        sign in text for sign in HIREVUE_SIGNS + CODING_SIGNS + ONLINE_SIGNS
    ) or "assessment" in text
    if is_assessment and any(sign in text for sign in COMPLETED_SIGNS):
        return COMPLETED
    if any(sign in text for sign in HIREVUE_SIGNS):
        return HIREVUE
    if any(sign in text for sign in CODING_SIGNS):
        return CODING
    if any(sign in text for sign in ONLINE_SIGNS):
        return ONLINE
    if any(sign in text for sign in APPLIED_SIGNS):
        return APPLIED
    return None


# --- Company ---------------------------------------------------------------

# Sender names that belong to a hiring platform, not the company.
PLATFORM_NAMES = {
    "hackerrank", "codesignal", "codility", "coderpad", "hirevue",
    "greenhouse", "lever", "workday", "ashby", "smartrecruiters", "icims",
    "handshake", "pymetrics", "no reply", "noreply", "do not reply",
    "donotreply", "notifications", "recruiting", "careers", "talent",
}
SENDER_SUFFIXES = (
    "university recruiting", "campus recruiting", "recruiting team",
    "talent acquisition", "recruiting", "careers", "talent team", "talent",
    "hiring team", "hr", "team",
)

_WORD = r"[A-Z][A-Za-z0-9&'\-]*"
_COMPANY = rf"(?P<company>{_WORD}(?: (?:{_WORD}|&|of)){{0,4}})"
# Lead-in words are case-insensitive ((?i:...)); the company itself must be
# capitalized, which keeps ordinary words out.
COMPANY_PATTERNS = [
    re.compile(rf"\b(?i:applying|applied|application|apply) (?i:to|with|at) {_COMPANY}"),
    re.compile(
        rf"\b(?i:position|role|internship|intern|opening|program) (?i:at|with) {_COMPANY}"
    ),
    re.compile(rf"{_COMPANY} (?i:has invited you|invited you|would like to invite you)"),
    re.compile(rf"\b(?i:on behalf of) {_COMPANY}"),
    re.compile(rf"\b(?i:interest in|careers at|team at|joining) {_COMPANY}"),
]
# Looser pattern, tried last: "Complete the Airbnb coding assessment",
# "your Airbnb Software Engineering Intern application". The match can run
# into job words, so the name is cut at the first one.
LOOSE_COMPANY_PATTERNS = [
    re.compile(
        rf"\b(?i:the|your) {_COMPANY} "
        r"(?i:general |technical |online |coding |software |data )*"
        r"(?i:coding|assessment|hirevue|technical|online|interview|application|test|challenge)"
    ),
]
# Words that describe a job or a test, not a company. A company name is cut
# at the first of these ("Airbnb Software Engineering Intern" -> "Airbnb"),
# and a name that starts with one is rejected ("Data" is not a company).
GENERIC_WORDS = {
    "general", "coding", "technical", "online", "assessment", "assessments",
    "hirevue", "interview", "application", "applications", "software",
    "engineering", "engineer", "data", "science", "analyst", "analytics",
    "intern", "internship", "summer", "fall", "spring", "winter", "test",
    "challenge", "program", "position", "role", "team", "next", "step",
    "final", "reminder", "action", "required", "quick", "update", "your",
    "machine", "learning", "product", "design", "research", "quantitative",
}
_ROLE_END = re.compile(r"\b(?:Intern|Internship|Co-op)$")


def _clean_company(name: str, cut_job_words: bool = False) -> str | None:
    name = name.strip(" .,:;!-")
    words = name.split()
    if cut_job_words:
        if not words or words[0].lower() in GENERIC_WORDS:
            return None
        for i, word in enumerate(words[1:], start=1):
            if word.lower() in GENERIC_WORDS:
                words = words[:i]
                break
    name = re.sub(r"\s+(?:of|&)$", "", " ".join(words))
    if not name or _ROLE_END.search(name):
        return None
    if name.lower() in PLATFORM_NAMES:
        return None
    return name


def _sender_name(sender: str) -> str:
    """'Cobalt Labs Recruiting <jobs@x.com>' -> 'Cobalt Labs Recruiting'."""
    match = re.match(r'\s*"?([^"<]*?)"?\s*<', sender)
    return match.group(1).strip() if match else ""


def find_company(email: Email) -> str | None:
    text = f"{email.subject}\n{email.body}"
    for pattern in COMPANY_PATTERNS:
        for match in pattern.finditer(text):
            company = _clean_company(match.group("company"))
            if company:
                return company
    for pattern in LOOSE_COMPANY_PATTERNS:
        for match in pattern.finditer(text):
            company = _clean_company(match.group("company"), cut_job_words=True)
            if company:
                return company

    # Fall back to the sender's display name, unless it is a platform.
    name = _sender_name(email.sender)
    name = re.split(r"\s+via\s+", name, flags=re.I)[0]
    lowered = name.lower()
    for suffix in SENDER_SUFFIXES:
        if lowered.endswith(" " + suffix):
            name = name[: -len(suffix)].strip(" -|,")
            break
    return _clean_company(name)


# --- Role ------------------------------------------------------------------

_ROLE_WORD = r"[A-Z0-9][A-Za-z0-9/&+\-]*"
_ROLE = rf"(?P<role>(?:{_ROLE_WORD} ){{0,6}}?(?:Intern|Internship|Co-op))\b"
ROLE_PATTERNS = [
    re.compile(r"(?:Position|Role|Job Title)\s*:\s*(?P<role>[^\n]+)"),
    re.compile(rf"\bfor (?:the |our |a |an )?{_ROLE}"),
    re.compile(rf"\b{_ROLE} (?:position|role|opening)"),
    re.compile(_ROLE),
]
# Words that can start a matched phrase but are not part of the role.
ROLE_LEADING_JUNK = {
    "re", "fwd", "fw", "your", "our", "the", "a", "an", "for", "to", "thank",
    "thanks", "you", "applying", "application", "invitation", "invite",
    "next", "steps", "update", "hirevue", "hackerrank", "codesignal",
    "assessment", "coding", "online",
}
# A role made only of these words is too vague to count ("Summer 2027 Internship").
VAGUE_ROLE_WORDS = {
    "summer", "fall", "spring", "winter", "intern", "internship", "co-op",
    "program", "student", "university", "campus", "general",
}


def _clean_role(role: str, company: str | None) -> str | None:
    role = re.sub(r"\(.*?\)", "", role)          # drop "(Req #123)"
    role = re.sub(r"\b(?:[A-Z]{1,3}-?)?\d{4,}\b", "", role)  # drop "R-2630029"
    role = re.split(r"\s+[-|–]\s+|,|;", role)[0]  # drop text after a dash
    words = role.strip(" .:").split()
    while words and words[0].lower().strip(":") in ROLE_LEADING_JUNK:
        words.pop(0)
    if company:
        company_words = company.lower().split()
        if [w.lower() for w in words[: len(company_words)]] == company_words:
            words = words[len(company_words):]
    meaningful = [
        w for w in words if w.lower() not in VAGUE_ROLE_WORDS and not w.isdigit()
    ]
    if not meaningful:
        return None
    return " ".join(words)


def find_role(email: Email, company: str | None) -> str | None:
    text = f"{email.subject}\n{email.body}"
    for pattern in ROLE_PATTERNS:
        for match in pattern.finditer(text):
            role = _clean_role(match.group("role"), company)
            if role:
                return role
    return None


# --- Deadline --------------------------------------------------------------

_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|"
    r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
)
DATE_RE = re.compile(
    rf"\b(?:{_MONTH} \d{{1,2}}(?:st|nd|rd|th)?(?:,? \d{{4}})?"
    r"|\d{1,2}/\d{1,2}(?:/\d{2,4})?"
    r"|\d{4}-\d{2}-\d{2})\b"
)
DEADLINE_WORDS = re.compile(
    r"\b(?:by|before|due|deadline|expires?|expiration|no later than|until|closes)\b",
    re.I,
)
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fourteen": 14,
}
_N = r"(?P<n>\d{1,2}|" + "|".join(NUMBER_WORDS) + r")"
RELATIVE_RE = re.compile(
    rf"\b(?:within|in the next|expires in|you have|in) (?:the next )?{_N} "
    r"(?P<business>business |calendar )?(?P<unit>days|hours)\b",
    re.I,
)


def _parse_date(text: str, sent: datetime | None) -> date | None:
    has_year = bool(re.search(r"\d{4}|/\d{2,4}$", text))
    if not has_year and sent is None:
        return None  # Can't know the year, so don't guess.
    default = datetime(sent.year if sent else 2000, 1, 1)
    try:
        parsed = dateparser.parse(text.replace(".", ""), default=default).date()
    except (ValueError, OverflowError):
        return None
    if not has_year and sent and parsed < sent.date() - timedelta(days=30):
        parsed = parsed.replace(year=parsed.year + 1)  # "Jan 5" sent in December
    return parsed


def _add_business_days(start: date, days: int) -> date:
    current = start
    while days > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:
            days -= 1
    return current


def find_deadline(email: Email) -> tuple[date | None, bool]:
    """Return (deadline, computed_from_email_date)."""
    text = f"{email.subject}\n{email.body}"

    # 1. An exact date that follows a deadline word in the same sentence.
    for match in DATE_RE.finditer(text):
        before = text[max(0, match.start() - 60): match.start()]
        before = re.split(r"[.!?]\s|\n", before)[-1]
        if DEADLINE_WORDS.search(before):
            parsed = _parse_date(match.group(0), email.date)
            if parsed:
                return parsed, False

    # 2. A window like "within 5 days", counted from the email's date.
    match = RELATIVE_RE.search(text)
    if match and email.date:
        raw = match.group("n").lower()
        n = int(raw) if raw.isdigit() else NUMBER_WORDS[raw]
        start = email.date.date()
        if match.group("unit").lower() == "hours":
            return start + timedelta(days=-(-n // 24)), True
        if match.group("business") and match.group("business").lower().startswith("business"):
            return _add_business_days(start, n), True
        return start + timedelta(days=n), True

    return None, False


# --- Put it together -------------------------------------------------------


def classify(email: Email) -> Event | None:
    kind = email_kind(email)
    if kind is None:
        return None
    company = find_company(email)
    role = find_role(email, company)
    if kind == APPLIED:
        deadline, derived = None, False  # Confirmations don't set my deadlines.
    else:
        deadline, derived = find_deadline(email)
    return Event(
        kind=kind,
        company=company,
        role=role,
        deadline=deadline,
        deadline_from_email_date=derived,
        email=email,
    )
