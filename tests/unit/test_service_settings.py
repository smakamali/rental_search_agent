"""Settings of the web service come from the environment and are checked at start-up."""

import pytest

from rental_search_agent.service_settings import ServiceSettings, StartupError

GOOD = {
    "APP_ENV": "local",
    "DATABASE_URL": "postgresql+psycopg://homes:db-pass-word@localhost:5433/homes",
    "PUBLIC_ORIGIN": "http://localhost:3100/",
    "SESSION_SECRET": "s" * 32,
    "GOOGLE_SIGN_IN_CLIENT_SECRET": "google-secret",
}


def test_reads_the_environment():
    settings = ServiceSettings.from_env({**GOOD, "LIMIT_CITY_SEARCHES_USER": "7", "DEV_SIGN_IN": "true"})
    assert settings.public_origin == "http://localhost:3100"
    assert (settings.city_searches_user, settings.city_searches_app) == (7, 300)
    assert (settings.rankings_user, settings.rankings_app) == (100, 1000)
    assert settings.dev_sign_in is True
    assert settings.signup_mode == "invite"
    assert settings.worker_threads == 2


@pytest.mark.parametrize("name", ["DATABASE_URL", "PUBLIC_ORIGIN", "SESSION_SECRET"])
def test_names_what_is_missing(name):
    with pytest.raises(StartupError, match=name):
        ServiceSettings.from_env({k: v for k, v in GOOD.items() if k != name})


def test_needs_a_long_session_secret():
    with pytest.raises(StartupError, match="SESSION_SECRET"):
        ServiceSettings.from_env({**GOOD, "SESSION_SECRET": "short"})


@pytest.mark.parametrize(
    "name, value",
    [
        ("APP_ENV", "prod"),
        ("SIGNUP_MODE", "open"),
        ("LIMIT_CITY_SEARCHES_USER", "many"),
        ("LIMIT_RANKINGS_APP", "-1"),
        ("WORKER_THREADS", "0"),
        ("DEV_SIGN_IN", "maybe"),
    ],
)
def test_refuses_a_value_it_does_not_understand(name, value):
    """A mistyped limit must not quietly become the default."""
    with pytest.raises(StartupError, match=name):
        ServiceSettings.from_env({**GOOD, name: value})


def test_is_hosted_unless_told_otherwise():
    assert ServiceSettings.from_env({k: v for k, v in GOOD.items() if k != "APP_ENV"}).app_env == "hosted"


def test_settings_hide_secrets():
    shown = repr(ServiceSettings.from_env(GOOD))
    for secret in (GOOD["SESSION_SECRET"], "google-secret", "db-pass-word"):
        assert secret not in shown
