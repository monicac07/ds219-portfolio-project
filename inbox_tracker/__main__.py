"""Start the app: python -m inbox_tracker"""

from .app import create_app
from .config import get_settings, load_dotenv


def main() -> None:
    load_dotenv()
    settings = get_settings()
    app = create_app(settings)
    shown_host = "localhost" if settings.host in ("127.0.0.1", "0.0.0.0") else settings.host
    print(f"Internship Inbox Tracker: open http://{shown_host}:{settings.port}")
    app.run(host=settings.host, port=settings.port, debug=False)


if __name__ == "__main__":
    main()
