# AGENTS.md

Instructions for any AI coding agent working in this repository. I (Monica)
decide what gets built; the agent proposes and writes code, and I review it.

## Project

Internship Inbox Tracker: a one-page Flask app that turns recruiting emails
(from a demo file or read-only Gmail) into one row per application with its
latest status and any stated deadline. [SPEC.md](SPEC.md) is the source of truth
for scope. If a request conflicts with SPEC.md, stop and ask.

## Stack

- Python 3.11+, Flask, Jinja templates, plain CSS. No JavaScript framework.
- Gmail: `google-api-python-client`, `google-auth-oauthlib`.
- Dates: `python-dateutil`. Tests: `pytest`.
- Do not add other dependencies without asking. Pin versions in
  `requirements.txt`.

## Keep it small

- One page. Manual scan only. No database, no background jobs, no user
  accounts, no hosting.
- Do not build anything listed under "Not in the MVP" in SPEC.md.
- Prefer a few short, readable functions over clever abstractions.

## Correctness rules

- **Report only what the emails establish.** Never guess a role, company, or
  deadline. Unknown is shown as unknown.
- An invite means "requested", never "completed".
- An assessment or HireVue invite with no clear role becomes `Needs Review`. Do
  not attach it to an existing application.
- Demo emails and Gmail messages must go through the same `classify()` and
  `merge()` functions. No demo-only shortcuts.
- `classify()` and `merge()` stay pure: no network, Flask, or Google imports.

## Security and privacy

- Gmail scope is `gmail.readonly` only. Never request send, modify, or full
  mail access.
- **No secrets in the repo.** Never commit `client_secret*.json`, tokens,
  `.env`, or real emails. Read settings from environment variables; document
  each one in `.env.example` with a placeholder value.
- Keep OAuth credentials and email content in memory only. Do not write them to
  disk, log them, or print email bodies in errors.
- Demo data and test fixtures must be fictional (made-up companies, people, and
  `example.com` addresses).

## Errors

- The app must not crash on: missing client file, cancelled or expired sign-in,
  Gmail API or network errors, unreadable emails, or zero results. Show a short
  message on the page instead.

## Testing

- Every change to `classify.py` or `merge.py` comes with a test.
- Tests never call Google. Use fake Gmail responses.
- Run `pytest` and make sure it passes before saying a task is done.

## Git

- Work on a branch, merge to `main` through a pull request. Never commit to
  `main` directly.
- Small commits with descriptive messages that say what and why.
- One issue or feature per pull request.
