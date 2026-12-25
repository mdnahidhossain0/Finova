"""Local-currency estimates: provider parsing, refresh, country settings, web and API display."""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.accounts.forms import ProfileForm
from apps.fx import services
from apps.fx.legacy import to_usd_minor
from apps.fx.models import ExchangeRate
from apps.wallet.models import WalletAccount
from apps.wallet.services import ensure_wallets

from .test_api import api_for, make_user

pytestmark = pytest.mark.django_db(transaction=True)

PAYLOAD = {
    "result": "success",
    "provider": "https://www.exchangerate-api.com",
    "time_last_update_unix": 1795305600,
    "base_code": "USD",
    "rates": {"USD": 1, "BDT": 122.25, "EUR": 0.92, "JPY": 150.5, "bad": 3, "XXX": -1, "YYY": True},
}


def seed_rates(**rates):
    now = timezone.now()
    for code, value in {"USD": 1, **rates}.items():
        ExchangeRate.objects.update_or_create(
            currency=code, defaults={"per_usd": Decimal(str(value)), "provider_updated_at": now, "fetched_at": now},
        )


# Provider


def test_parse_rates_keeps_only_valid_codes():
    rates, updated = services.parse_rates(PAYLOAD, "rates")
    assert set(rates) == {"USD", "BDT", "EUR", "JPY"}
    assert rates["BDT"] == Decimal("122.2500000000")
    assert updated == datetime.fromtimestamp(1795305600, tz=UTC)


@pytest.mark.parametrize(
    "payload",
    [
        {**PAYLOAD, "result": "error"},
        {**PAYLOAD, "base_code": "EUR"},
        {**PAYLOAD, "rates": "nope"},
        {**PAYLOAD, "rates": {"BDT": 120}},
        {k: v for k, v in PAYLOAD.items() if k != "time_last_update_unix"},
    ],
)
def test_parse_rates_rejects_bad_payloads(payload):
    with pytest.raises(services.FxUnavailable):
        services.parse_rates(payload, "rates")


def test_refresh_uses_open_access_endpoint_and_stores_rates(settings):
    settings.EXCHANGERATE_API_KEY = ""
    with patch("apps.fx.services.request_json_with_status", return_value=(200, PAYLOAD)) as request:
        assert services.refresh_rates() == 4
    method, url = request.call_args.args
    assert (method, url) == ("GET", "https://open.er-api.com/v6/latest/USD")
    assert request.call_args.kwargs["allowed_hosts"] == {"open.er-api.com", "v6.exchangerate-api.com"}
    assert ExchangeRate.objects.get(currency="BDT").per_usd == Decimal("122.25")


def test_refresh_uses_keyed_endpoint_when_configured(settings):
    settings.EXCHANGERATE_API_KEY = "abcdef123456"
    keyed = {k: v for k, v in PAYLOAD.items() if k != "rates"} | {"conversion_rates": PAYLOAD["rates"]}
    with patch("apps.fx.services.request_json_with_status", return_value=(200, keyed)) as request:
        services.refresh_rates()
    assert request.call_args.args[1] == "https://v6.exchangerate-api.com/v6/abcdef123456/latest/USD"


def test_refresh_reports_provider_errors():
    with patch("apps.fx.services.request_json_with_status", return_value=(429, None)):
        with pytest.raises(services.FxUnavailable, match="429"):
            services.refresh_rates()
    with patch("apps.fx.services.request_json_with_status", side_effect=OSError("down")):
        with pytest.raises(services.FxUnavailable):
            services.refresh_rates()
    assert not ExchangeRate.objects.exists()


def test_stale_rates_queue_one_background_refresh(settings):
    settings.FX_AUTO_REFRESH = True
    from django.core.cache import cache

    cache.delete(services.REFRESH_LOCK)
    with patch("apps.fx.tasks.refresh_fx_rates.apply_async") as queue:
        services.ensure_fresh()
        services.ensure_fresh()
    assert queue.call_count == 1
    cache.delete(services.REFRESH_LOCK)
    seed_rates(BDT=120)
    with patch("apps.fx.tasks.refresh_fx_rates.apply_async") as queue:
        services.ensure_fresh()
    queue.assert_not_called()


# Countries and conversion


def test_country_currency_and_list():
    assert services.country_currency("BD") == "BDT"
    assert services.country_currency("JP") == "JPY"
    assert services.country_currency("") == ""
    codes = {item["code"] for item in services.countries()}
    assert {"BD", "US", "CN", "DE"} <= codes and "EU" not in codes and "ZZ" not in codes


def test_estimates_round_to_currency_digits():
    seed_rates(BDT="122.25", JPY="150.5")
    bdt = ExchangeRate.objects.get(currency="BDT")
    jpy = ExchangeRate.objects.get(currency="JPY")
    assert services.usd_minor_to_local(100_000, bdt) == Decimal("122250.00")
    assert services.usd_minor_to_local(1_999, jpy) == Decimal("3008")
    assert services.local_minor_to_usd_minor(12_225, bdt) == 100
    assert to_usd_minor(850_000, Decimal("122.25")) == 6_953
    assert to_usd_minor(1, Decimal("122.25")) == 1
    assert to_usd_minor(None, Decimal("1")) is None


def test_profile_form_accepts_countries_only():
    user = make_user("fx-form@example.test")
    good = ProfileForm(data={"display_name": "A", "country": "BD", "timezone": "Asia/Dhaka"}, instance=user.profile)
    bad = ProfileForm(data={"display_name": "A", "country": "ZZ", "timezone": "UTC"}, instance=user.profile)
    assert good.is_valid(), good.errors
    assert not bad.is_valid() and "country" in bad.errors
    assert "preferred_currency" not in good.fields


# Web


def test_dashboard_shows_local_estimate_and_attribution(client):
    seed_rates(BDT="122.25")
    user = make_user("fx-web@example.test", balance_minor=10_000)
    user.profile.country = "BD"
    user.profile.save()
    client.force_login(user)
    page = client.get(reverse("dashboard")).content.decode()
    assert "about 12,225.00 BDT" in page
    assert "Rates By Exchange Rate API" in page and "https://www.exchangerate-api.com" in page


def test_dashboard_without_country_shows_no_estimate(client):
    seed_rates(BDT="122.25")
    client.force_login(make_user("fx-none@example.test", balance_minor=10_000))
    page = client.get(reverse("dashboard")).content.decode()
    assert "BDT" not in page and "Rates By Exchange Rate API" not in page


def test_legacy_balance_shows_usd_equivalent(client):
    seed_rates(BDT="122.25")
    user = make_user("fx-legacy@example.test")
    WalletAccount.objects.create(owner=user, currency="BDT", balance_minor=12_225)
    client.force_login(user)
    assert "about 1.00 USD" in client.get(reverse("dashboard")).content.decode()


# API


def test_api_profile_country_and_local_currency():
    seed_rates(BDT="122.25")
    user = make_user("fx-api@example.test")
    api = api_for(user)
    assert api.get("me/").json()["user"]["local_currency"] is None

    updated = api.send("patch", "me/", {"country": "BD"}).json()["user"]
    bad = api.send("patch", "me/", {"country": "ZZ"})

    assert updated["country"] == "BD" and updated["country_name"] == "Bangladesh"
    assert updated["local_currency"]["currency"] == "BDT" and updated["local_currency"]["per_usd"] == "122.25"
    assert updated["local_currency"]["attribution"]["text"] == "Rates By Exchange Rate API"
    assert bad.status_code == 400 and "country" in bad.json()["error"]["fields"]
    assert "preferred_currency" not in updated


def test_api_countries_and_legacy_usd():
    seed_rates(CNY="7.25")
    user = make_user("fx-api-legacy@example.test")
    ensure_wallets(user)
    WalletAccount.objects.create(owner=user, currency="CNY", balance_minor=725)
    api = api_for(user)

    countries = api.get("countries/").json()["results"]
    legacy = api.get("wallet/").json()["legacy_wallets"]

    assert {"code": "BD", "name": "Bangladesh", "currency": "BDT"} in countries
    assert legacy == [{"currency": "CNY", "balance": {"minor": 725, "currency": "CNY", "display": "7.25"}, "usd_equivalent": {"minor": 100, "currency": "USD", "display": "1.00"}}]


def test_us_users_get_no_estimate():
    seed_rates(BDT="122.25")
    user = make_user("fx-us@example.test")
    user.profile.country = "US"
    user.profile.save()
    assert api_for(user).get("me/").json()["user"]["local_currency"] is None
    assert get_user_model().objects.get(pk=user.pk).profile.country_name == "United States"
