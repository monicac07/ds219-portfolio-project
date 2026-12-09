"""Settings, read from environment variables (and .env if present)."""

import os
import secrets
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: str = ".env") -> None:
    """Minimal .env reader. Real environment variables win over the file."""
    env_file = Path(path)
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def _int_setting(name: str, default: int, low: int, high: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        print(f"Warning: {name}={raw!r} is not a whole number; using {default}.")
        return default
    if not low <= value <= high:
        clamped = min(max(value, low), high)
        print(f"Warning: {name}={value} is outside {low}-{high}; using {clamped}.")
        return clamped
    return value


@dataclass
class Settings:
    client_secrets: str
    scan_days: int
    max_messages: int
    host: str
    port: int
    secret_key: str
    trust_proxy: bool = False


def get_settings() -> Settings:
    return Settings(
        client_secrets=os.environ.get("GOOGLE_CLIENT_SECRETS") or "credentials/client_secret.json",
        scan_days=_int_setting("SCAN_DAYS", 120, 1, 365),
        max_messages=_int_setting("MAX_MESSAGES", 300, 1, 500),
        host=os.environ.get("HOST") or "127.0.0.1",
        port=_int_setting("PORT", 5000, 1, 65535),
        secret_key=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        trust_proxy=os.environ.get("TRUST_PROXY", "").strip().lower() in ("1", "true", "yes"),
    )
