# Internship Inbox Tracker

> **Students applying to many internships** waste time digging through email to
> remember which roles they applied to, which ones sent a coding assessment or
> HireVue, and when each is due. The smallest version is **one web page** that
> **scans recent Gmail (read-only) and shows one row per application with its
> latest status and any stated deadline**.

See [SPEC.md](SPEC.md) for the full plan and [AGENTS.md](AGENTS.md) for the
rules the coding agent follows.

## What it does

1. **Try demo** runs a set of fictional recruiting emails through the tracker.
   No Google account needed.
2. **Connect Gmail** signs in with Google using read-only access
   (`gmail.readonly`).
3. **Scan inbox** looks at recent recruiting emails and builds the table.

## Example

One of the demo emails (input):

```text
From:    Northwind Analytics via HackerRank <invites@hackerrank.example.com>
Subject: Northwind Analytics has invited you to a HackerRank test
Date:    Nov 18, 2026

Northwind Analytics has invited you to complete a coding assessment for the
Data Engineering Intern role. ... Please complete it by December 12, 2026.
```

An earlier email confirmed the application for the same role, and a later
HackerRank reminder repeats the invite, so all three land in one row. Clicking **Try demo** shows this (output):

![Demo results: one email to check, then six applications with their stage and deadline](docs/demo-screenshot.png)

The same table as text ("days left" depends on today's date):

| Company | Role | Status | Deadline | Source emails |
| --- | --- | --- | --- | --- |
| Harborview Health | *(unclear)* | **Needs Review**: coding assessment invite; role not stated. Possible match: Data Analyst Intern | Dec 5, 2026 *(from email date)* | 1 |
| Juniper Bank | Quantitative Analyst Intern | Online Assessment requested | Dec 8, 2026 | 1 |
| Northwind Analytics | Data Engineering Intern | Coding Assessment requested | Dec 12, 2026 | 3 |
| Bluefin Robotics | Software Engineering Intern | HireVue requested | — | 2 |
| Cobalt Labs | Data Science Intern | Applied | — | 1 |
| Cobalt Labs | Machine Learning Intern | Applied | — | 1 |
| Harborview Health | Data Analyst Intern | Applied | — | 1 |

The two non-recruiting demo emails (a housing notice and a career-fair
newsletter) are ignored. Each row's **Source emails** cell expands to show the
emails behind it, so you can check the app's work.

The tracker only reports what the emails say. "Coding Assessment requested"
means an invite arrived; the app does not know whether you finished it.

## Tech stack

| Part | Choice |
| --- | --- |
| Language | Python 3.11+ |
| Web page | Flask with one HTML template (no JavaScript framework) |
| Gmail | Gmail API (`google-api-python-client`, `google-auth-oauthlib`), scope `gmail.readonly` |
| Dates | `python-dateutil` |
| Classifying emails | Plain Python rules (keywords, sender domains, regular expressions). No LLM. |
| Tests | `pytest` |
| Container | `Containerfile` for Podman |

## Prerequisites

- Python 3.11 or newer
- Git
- Podman (only for the container steps)
- For **Connect Gmail** only: a Google Cloud project with an OAuth client
  (setup steps below). **Try demo** needs none of this.

## Run it

### Without a container

```bash
git clone https://github.com/monicac07/ds219-portfolio-project.git
cd ds219-portfolio-project
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m inbox_tracker            # then open http://localhost:5000
```

Press **Ctrl+C** to stop. On Windows, use `python` instead of `python3`.

### With a container

```bash
podman build -t inbox-tracker .
podman run --rm -p 5000:5000 inbox-tracker
# open http://localhost:5000 and click Try demo
```

To use Gmail from the container, mount your OAuth client file read-only:

```bash
podman run --rm -p 5000:5000 \
  -v ./credentials:/app/credentials:ro,Z \
  inbox-tracker
```

Add `--env-file .env` to pass your settings into the container.

### Run the tests

```bash
pytest        # inside the activated .venv
```

The tests use fictional emails and fake Gmail responses; they never contact
Google.

## Settings

Copy `.env.example` to `.env` and edit if needed. `.env` is never committed.

| Setting | Default | What it does |
| --- | --- | --- |
| `GOOGLE_CLIENT_SECRETS` | `credentials/client_secret.json` | Path to your Google OAuth client file |
| `SCAN_DAYS` | `120` | How many days back **Scan inbox** looks (up to 365) |
| `MAX_MESSAGES` | `300` | Most emails read per scan (up to 500). A full scan can take up to a minute. |
| `PORT` | `5000` | Port the web page runs on |
| `HOST` | `127.0.0.1` (`0.0.0.0` in the container) | Address the server listens on |
| `FLASK_SECRET_KEY` | random each start | Signs the browser session |
| `TRUST_PROXY` | off | Set to `1` when hosted behind an HTTPS proxy such as Render, so Gmail sign-in uses `https://` |

If the client file is missing, the page still works in demo mode and
**Connect Gmail** explains how to set it up instead of crashing. A setting that
isn't a number (for example `SCAN_DAYS=abc`) prints a warning and falls back to
its default.

## Set up Gmail access (only for your own inbox)

1. In [Google Cloud Console](https://console.cloud.google.com/), create a
   project and enable the **Gmail API**.
2. Under **Google Auth Platform**, set the audience to **External**, leave the
   publishing status as **Testing**, and add your own Gmail address as a
   **test user**.
3. Add the scope `https://www.googleapis.com/auth/gmail.readonly`.
4. Create an **OAuth client ID** of type **Web application** with the
   redirect URI `http://localhost:5000/oauth2callback`.
5. Download the JSON file and save it as `credentials/client_secret.json`.
   The `credentials/` folder is in `.gitignore`.
6. Start the app, open **http://localhost:5000** (use `localhost`, not
   `127.0.0.1`, so it matches the redirect URI), click **Connect Gmail**, then
   **Scan inbox**.

Because the app is in Testing mode, Google only lets the listed test users sign
in, and a sign-in lasts at most 7 days. The app asks for short-lived access
only and keeps it in memory, so you reconnect after about an hour or after
restarting the app.

## Public demo

The demo is hosted on Render's free plan at
https://ds219-portfolio-project.onrender.com. It sleeps after 15 minutes
without visitors, so the first load can take about a minute.

Gmail sign-in there works only for Google accounts added as **test users** in
the Google Cloud project. Hosting setup:

- Render: Docker service with Dockerfile path `./Containerfile`, free plan.
- Environment variables: `TRUST_PROXY=1` and
  `GOOGLE_CLIENT_SECRETS=/etc/secrets/client_secret.json`.
- Secret file `client_secret.json` uploaded in Render (never committed).
- Google Cloud client redirect URI:
  `https://ds219-portfolio-project.onrender.com/oauth2callback`.

## Privacy

- Read-only Gmail access; the app cannot send, delete, or change email.
- Emails and tokens are kept in memory for the current session and are never
  written to disk or logged.
- No credentials, tokens, or real emails are committed. Demo emails are
  fictional.
