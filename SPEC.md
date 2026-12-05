# SPEC: Internship Inbox Tracker (MVP)

## Problem

I apply to internships on many sites, but every confirmation and next step
arrives by email. I lose track of which roles I applied to, which companies
sent a coding assessment or HireVue, and when those are due. Keeping a
spreadsheet by hand is the chore this replaces.

## Scope sentence

Students applying to many internships waste time digging through email to
track applications and assessments. The smallest version is one web page that
scans recent Gmail (read-only) and shows one row per application with its
latest status and any stated deadline.

## MVP: what it does

One page with three buttons and one table.

| Button | Result |
| --- | --- |
| **Try demo** | Loads `demo_emails.json` (fictional) and fills the table. |
| **Connect Gmail** | Google sign-in with `gmail.readonly` only. |
| **Scan inbox** | Reads up to `MAX_MESSAGES` recruiting emails from the last `SCAN_DAYS` days and fills the table. Manual only. |

Demo emails and Gmail messages are both turned into the same `Email` object
and go through the **same** classifier and merger. The only difference is
where the emails come from.

### Email types it recognizes

| Type | Examples of signals |
| --- | --- |
| Application confirmation | "Thank you for applying", "we received your application"; senders such as Greenhouse, Lever, Workday, Ashby |
| Coding assessment | HackerRank, CodeSignal, Codility, CoderPad; "coding challenge", "technical assessment" |
| HireVue | HireVue sender or "HireVue" plus "interview" or "assessment" |
| Other online assessment | "online assessment", "OA", aptitude or personality test platforms |
| Assessment completed | The email says the assessment was finished: "Assessment completed", "Thank you for completing" |
| Not recruiting | Anything else, including platform account emails (password resets, sign-in codes). It is ignored and not shown. |

### Table columns

- **Company**: from the email text ("applying to Cobalt Labs"), or the
  sender's display name when the text doesn't say.
- **Role**: from phrases like "for the *Data Engineering Intern* position".
  Blank if not stated.
- **Status**: one of `Applied`, `Coding Assessment requested`,
  `HireVue requested`, `Online Assessment requested`, `Assessment completed`,
  `Needs Review`.
- **Deadline**: only if the email states one. An exact date ("by December 12")
  is shown as is. A window ("within 5 days") is computed from the email's date
  and marked *(from email date)*. No deadline is ever guessed.
- **Source emails**: subject and date of each email behind the row (with a
  Gmail link when scanned from Gmail), so I can check the app's work.

### Rules for combining emails

1. Emails are grouped by **company + role**, after normalizing case,
   punctuation, and words like "Inc." or "2027".
2. A row's status is taken from its **most recent** email.
   Example: a confirmation for *Data Engineering Intern* at Northwind, then a
   HackerRank invite for the same role → one row, status
   `Coding Assessment requested`.
3. If an assessment or HireVue invite names a company but **no role**, it gets
   its own `Needs Review` row. The app does not guess which application it
   belongs to, even if the company has only one known role. The row notes the
   possible matches.
4. An invite only ever means "requested". A row shows `Assessment completed`
   only when an email says the assessment was finished.
5. If an email names no company the rules can parse, but its text contains a
   company that another email established (for example a reminder that says
   "the Northwind coding assessment"), it is grouped under that company. All
   reminders for one company land in one row instead of one row each.
6. A reminder that names the company but not the role ("Reminder: complete
   your coding assessment") joins the application at that company that is
   already at that stage, if there is exactly one. With zero or several
   possible matches it stays `Needs Review`. (From tester feedback about
   duplicate rows.)

### Errors it handles without crashing

- No `client_secret.json` → demo still works; **Connect Gmail** shows setup
  steps.
- Sign-in cancelled, expired, or revoked → message and a reconnect button.
- **Scan inbox** before connecting → asks you to connect first.
- Gmail API error or no network → message; the previous table stays.
- An email with no readable text or odd encoding → skipped and counted
  ("3 emails could not be read"). An email with no `Date` header uses the time
  Gmail received it.
- Bad settings (`SCAN_DAYS=abc`) → warning and the default value.
- Zero recruiting emails found → "No recruiting emails in the last 120 days."

## Not in the MVP

- Rejections, interview scheduling, offers (rejection emails are ignored, so
  the row keeps its last status)
- Marking an assessment as completed, notes, or editing rows
- Saving results between runs (no database, no files)
- Automatic or scheduled scans
- Other email providers (Outlook, IMAP)
- An LLM for classification
- Multiple users, hosting online, logins other than Google
- Exporting to CSV or a calendar

## How a user runs it

```bash
pip install -r requirements.txt
python -m inbox_tracker        # open http://localhost:5000
```

Click **Try demo**, or set up Gmail access (README) and click
**Connect Gmail** then **Scan inbox**.

## Design

### Layout

```
inbox_tracker/
  __main__.py        starts Flask
  config.py          settings from environment variables and .env
  app.py             routes: /, /demo, /connect, /oauth2callback, /scan, /disconnect
  models.py          Email, Event, Row dataclasses
  classify.py        Email -> Event (type, company, role, deadline)
  merge.py           list[Event] -> list[Row]
  gmail_source.py    Gmail API messages -> list[Email]
  demo_source.py     demo_emails.json -> list[Email]
  demo_emails.json   fictional emails
  templates/index.html
tests/
  test_classify.py
  test_merge.py
  test_gmail_source.py
  test_app.py
```

### Data flow

```
demo_emails.json ─┐
                  ├─> list[Email] ─> classify() ─> list[Event] ─> merge() ─> list[Row] ─> table
Gmail API ────────┘
```

`classify` and `merge` are pure functions: no network, no Flask, no Google
libraries. That's what makes them easy to test and lets the demo exercise
exactly the logic Gmail scans use.

### Gmail details

- Scope: `https://www.googleapis.com/auth/gmail.readonly` only.
- OAuth: Google's web-server flow with redirect
  `http://localhost:5000/oauth2callback` and `access_type=online` (no
  long-lived refresh token). The PKCE code verifier and `state`
  are kept in the Flask session between `/connect` and the callback.
  `OAUTHLIB_INSECURE_TRANSPORT` is allowed only when the host is `localhost`.
- Search: `messages.list` with a query that narrows to likely recruiting mail,
  for example
  `newer_than:30d (from:(greenhouse.io OR lever.co OR myworkday.com OR ashbyhq.com OR hackerrank.com OR codesignal.com OR hirevue.com) OR subject:(application OR assessment OR hirevue OR "coding challenge"))`.
  The classifier still decides what counts.
- Each hit is fetched with `messages.get(format="full")`. The app reads the
  `From`, `Subject`, and `Date` headers and the `text/plain` part, falling back
  to `text/html` with the tags removed.
- Credentials and email text are held in memory only.

## Tech choices

| Choice | Why |
| --- | --- |
| Python + Flask | Used in class; Flask handles the OAuth redirect simply. |
| Rules, not an LLM | Deterministic, testable, works offline, and never invents a deadline. |
| No database | One manual scan per visit is enough for the MVP. |
| `gmail.readonly` | Least access that does the job. |

## Testing plan

1. **Unit tests, no network** (`pytest`, run in GitHub Actions):
   - `classify`: one test per email type, plus a non-recruiting email; role and
     company extraction; deadlines (exact date, "within N days", none stated).
   - `merge`: Applied → Coding Assessment becomes one row; missing role →
     `Needs Review`; two roles at one company stay separate; out-of-order
     emails still give the latest status.
   - `gmail_source`: hand-written, fictional JSON shaped like Gmail API
     responses (base64url bodies, multipart, HTML-only, missing date) parsed into
     `Email` objects. The Gmail service is a fake object; tests never call Google.
   - `app`: Flask test client. Demo button renders the expected rows; scan
     without connecting shows a message; missing client file shows setup steps.
2. **Demo check:** the expected table for `demo_emails.json` is written down
   in a test, so the demo and the tests cannot drift apart.
3. **Real Gmail check (me only):** connect my own inbox, scan, and compare
   against the emails by hand. I record counts and mistakes ("2 of 14 roles
   missed") in an issue, never email content.
4. **Outside tester:** a classmate clones the repo, follows the README, uses
   **Try demo**, and files feedback as a GitHub issue.
