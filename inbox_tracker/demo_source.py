"""Load the fictional demo emails as Email objects."""

import json
from datetime import datetime
from pathlib import Path

from .models import Email

DEMO_FILE = Path(__file__).with_name("demo_emails.json")


def load_demo_emails(path: Path = DEMO_FILE) -> list[Email]:
    with open(path, encoding="utf-8") as f:
        items = json.load(f)
    return [
        Email(
            id=item["id"],
            sender=item["from"],
            subject=item["subject"],
            date=datetime.fromisoformat(item["date"]) if item.get("date") else None,
            body=item["body"],
        )
        for item in items
    ]
