# Internship Inbox Tracker

> **Students applying to many internships** waste time digging through email to
> remember which roles they applied to, which ones sent a coding assessment or
> HireVue, and when each is due. The smallest version is **one web page** that
> **scans recent Gmail (read-only) and shows one row per application with its
> latest status and any stated deadline**.

> **Status:** planning. The docs below describe the first version; the app code
> is not written yet. See [SPEC.md](SPEC.md) for the full plan and
> [AGENTS.md](AGENTS.md) for the rules the coding agent follows.

## What it does

1. **Try demo** runs a set of fictional recruiting emails through the tracker.
   No Google account needed.
2. **Connect Gmail** signs in with Google using read-only access
   (`gmail.readonly`).
3. **Scan inbox** looks at recent recruiting emails and builds the table:

| Company | Role | Status | Deadline | Source emails |
| --- | --- | --- | --- | --- |
| Northwind Analytics | Data Engineering Intern | Coding Assessment requested | Dec 12, 2026 | 2 |
| Bluefin Robotics | Software Engineering Intern | HireVue requested | — | 1 |
| Harborview Health | *(unclear)* | **Needs Review** | Dec 10, 2026 | 1 |
| Cobalt Labs | Data Science Intern | Applied | — | 1 |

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

## Run it (planned commands)

### Without a container

```bash
git clone https://github.com/monicac07/ds219-portfolio-project.git
cd ds219-portfolio-project
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m inbox_tracker            # then open http://localhost:5000
```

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

### Run the tests

```bash
pytest
```

## Settings

Copy `.env.example` to `.env` and edit if needed. `.env` is never committed.

| Setting | Default | What it does |
| --- | --- | --- |
| `GOOGLE_CLIENT_SECRETS` | `credentials/client_secret.json` | Path to your Google OAuth client file |
| `SCAN_DAYS` | `30` | How many days back **Scan inbox** looks |
| `MAX_MESSAGES` | `100` | Most emails read per scan |
| `PORT` | `5000` | Port the web page runs on |
| `FLASK_SECRET_KEY` | random each start | Signs the browser session |

If `GOOGLE_CLIENT_SECRETS` is missing, the page still works in demo mode and
**Connect Gmail** explains how to set it up instead of crashing.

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

Because the app is in Testing mode, Google only lets the listed test users sign
in, and a sign-in lasts at most 7 days. The app keeps your sign-in in memory
only, so you reconnect after restarting it.

## Privacy

- Read-only Gmail access; the app cannot send, delete, or change email.
- Emails and tokens are kept in memory for the current session and are never
  written to disk or logged.
- No credentials, tokens, or real emails are committed. Demo emails are
  fictional.
