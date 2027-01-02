"""Settings of the web service, read once from the environment and checked at start-up."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from rental_search_agent.backends.base import SourcePermissions


class StartupError(Exception):
    """The service must not start. The message says which setting to change."""


@dataclass(frozen=True)
class ServiceSettings:
    app_env: str
    database_url: str = field(repr=False)
    public_origin: str
    session_secret: str = field(repr=False)
    google_client_id: str
    google_client_secret: str = field(repr=False)
    dev_sign_in: bool
    signup_mode: str
    city_searches_user: int
    city_searches_app: int
    rankings_user: int
    rankings_app: int
    chat_messages_user: int
    chat_messages_app: int
    summaries_user: int
    summaries_app: int
    routes_user: int
    routes_app: int
    worker_threads: int

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> ServiceSettings:
        read = _Reader(environ)
        secret = read.required("SESSION_SECRET")
        if len(secret) < 32:
            raise StartupError("SESSION_SECRET must be at least 32 characters long.")
        return cls(
            app_env=read.choice("APP_ENV", ("hosted", "local")),
            database_url=read.required("DATABASE_URL"),
            public_origin=read.required("PUBLIC_ORIGIN").rstrip("/"),
            session_secret=secret,
            google_client_id=read.text("GOOGLE_SIGN_IN_CLIENT_ID"),
            google_client_secret=read.text("GOOGLE_SIGN_IN_CLIENT_SECRET"),
            dev_sign_in=read.choice("DEV_SIGN_IN", ("false", "true")) == "true",
            signup_mode=read.choice("SIGNUP_MODE", ("invite", "public")),
            city_searches_user=read.count("LIMIT_CITY_SEARCHES_USER", 30),
            city_searches_app=read.count("LIMIT_CITY_SEARCHES_APP", 300),
            rankings_user=read.count("LIMIT_RANKINGS_USER", 100),
            rankings_app=read.count("LIMIT_RANKINGS_APP", 1000),
            chat_messages_user=read.count("LIMIT_CHAT_MESSAGES_USER", 100),
            chat_messages_app=read.count("LIMIT_CHAT_MESSAGES_APP", 1000),
            summaries_user=read.count("LIMIT_SUMMARIES_USER", 30),
            summaries_app=read.count("LIMIT_SUMMARIES_APP", 300),
            routes_user=read.count("LIMIT_ROUTES_USER", 100),
            routes_app=read.count("LIMIT_ROUTES_APP", 1000),
            worker_threads=read.count("WORKER_THREADS", 4, least=1),
        )


class _Reader:
    def __init__(self, environ: Mapping[str, str]) -> None:
        self._environ = environ

    def text(self, name: str) -> str:
        return (self._environ.get(name) or "").strip()

    def required(self, name: str) -> str:
        value = self.text(name)
        if not value:
            raise StartupError(f"{name} is not set.")
        return value

    def choice(self, name: str, allowed: tuple[str, ...]) -> str:
        """The first allowed value is the default."""
        value = self.text(name).lower() or allowed[0]
        if value not in allowed:
            raise StartupError(f"{name} must be one of: {', '.join(allowed)}.")
        return value

    def count(self, name: str, default: int, least: int = 0) -> int:
        value = self.text(name)
        if not value:
            return default
        if not value.isdecimal() or int(value) < least:
            raise StartupError(f"{name} must be a whole number, {least} or more.")
        return int(value)


def check_startup(settings: ServiceSettings, permissions: SourcePermissions) -> None:
    """Refuse settings that would expose the app, or its listings, by accident."""
    address = urlsplit(settings.public_origin)
    if not address.hostname or settings.public_origin != f"{address.scheme}://{address.netloc}":
        raise StartupError("PUBLIC_ORIGIN must be an address without a path, such as https://homes.example.")
    if settings.signup_mode == "public" and not permissions.licensed_for_public:
        raise StartupError(
            "SIGNUP_MODE=public needs a listing source licensed for public display. "
            f"The current source, {permissions.attribution}, is not. Use SIGNUP_MODE=invite."
        )
    if not permissions.ai_text_allowed:
        raise StartupError("This listing source does not allow AI use of its text. Running without it is not built yet.")
    if settings.app_env == "local":
        if settings.dev_sign_in and address.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise StartupError("DEV_SIGN_IN lets anyone in as anyone. It works only with PUBLIC_ORIGIN on localhost.")
        return
    if settings.dev_sign_in:
        raise StartupError("DEV_SIGN_IN lets anyone in as anyone. It works only with APP_ENV=local.")
    if address.scheme != "https":
        raise StartupError("PUBLIC_ORIGIN must start with https:// unless APP_ENV=local.")
    if not settings.google_client_id:
        raise StartupError("GOOGLE_SIGN_IN_CLIENT_ID is not set.")
    if not settings.google_client_secret:
        raise StartupError("GOOGLE_SIGN_IN_CLIENT_SECRET is not set.")
