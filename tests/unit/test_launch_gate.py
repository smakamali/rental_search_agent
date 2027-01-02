"""The service refuses to start with settings that would expose it by accident."""

from dataclasses import replace

import pytest

from rental_search_agent.backends import get_search_backend
from rental_search_agent.service_settings import ServiceSettings, StartupError, check_startup

HOSTED = ServiceSettings.from_env(
    {
        "APP_ENV": "hosted",
        "DATABASE_URL": "postgresql+psycopg://x",
        "PUBLIC_ORIGIN": "https://homes.example",
        "SESSION_SECRET": "s" * 32,
        "GOOGLE_SIGN_IN_CLIENT_ID": "id",
        "GOOGLE_SIGN_IN_CLIENT_SECRET": "secret",
    }
)
APIFY = get_search_backend().permissions


def test_the_apify_source_is_not_licensed_for_the_public():
    assert APIFY.licensed_for_public is False
    assert APIFY.max_content_age_days == 30
    assert APIFY.listing_types == ("for_rent", "for_sale")


def test_safe_settings_start():
    check_startup(HOSTED, APIFY)
    check_startup(replace(HOSTED, signup_mode="public"), replace(APIFY, licensed_for_public=True))
    check_startup(replace(HOSTED, app_env="local", public_origin="http://localhost:3100", dev_sign_in=True), APIFY)


def test_public_sign_up_needs_a_licensed_source():
    with pytest.raises(StartupError, match="licensed"):
        check_startup(replace(HOSTED, signup_mode="public"), APIFY)


@pytest.mark.parametrize(
    "change, word",
    [
        ({"dev_sign_in": True}, "DEV_SIGN_IN"),
        ({"public_origin": "http://homes.example"}, "https"),
        ({"google_client_id": ""}, "GOOGLE_SIGN_IN_CLIENT_ID"),
        ({"google_client_secret": ""}, "GOOGLE_SIGN_IN_CLIENT_SECRET"),
    ],
)
def test_a_hosted_app_refuses_unsafe_settings(change, word):
    with pytest.raises(StartupError, match=word):
        check_startup(replace(HOSTED, **change), APIFY)


@pytest.mark.parametrize("origin", ["homes.example", "https://homes.example/app", "https://homes.example?x=1"])
def test_the_public_address_is_only_an_address(origin):
    with pytest.raises(StartupError, match="PUBLIC_ORIGIN"):
        check_startup(replace(HOSTED, public_origin=origin), APIFY)


def test_a_source_that_forbids_ai_text_is_refused_until_that_is_built():
    with pytest.raises(StartupError, match="AI"):
        check_startup(HOSTED, replace(APIFY, ai_text_allowed=False))


@pytest.mark.parametrize("origin", ["https://homes.example", "http://192.168.1.20:3100", "http://localhost.homes.example"])
def test_dev_sign_in_stays_on_this_computer(origin):
    with pytest.raises(StartupError, match="DEV_SIGN_IN"):
        check_startup(replace(HOSTED, app_env="local", public_origin=origin, dev_sign_in=True), APIFY)
