"""Exchange rates are checked when an estimate is made."""

from datetime import date
from decimal import Decimal

from clearpath import fx
from clearpath.config import get_settings
from clearpath.models import ExchangeRate
from clearpath.sources.esw import ExchangeRate as EswRate


def test_the_days_customs_rate_is_downloaded_once(session_factory):
    calls = []

    def fetch(on):
        calls.append(on)
        return [EswRate("USD", "US Dollar", 170.5, 1), EswRate("JPY", "Yen", 110.0, 100)]

    fx._tried.clear()
    day = date(2031, 5, 6)
    with session_factory() as session:
        fx.refresh_customs_rates(session, fetch, today=day)
        fx.refresh_customs_rates(session, fetch, today=day)  # already stored: no second download
        stored = {r.currency: r for r in session.query(ExchangeRate).filter_by(rate_date=day)}
    assert calls == [day]
    assert stored["USD"].rate_etb == 170.5 and stored["JPY"].per_units == 100


def test_a_failed_download_keeps_the_stored_rates_and_waits(session_factory):
    calls = []

    def fetch(on):
        calls.append(on)
        raise TimeoutError("esw.et is slow")

    fx._tried.clear()
    day = date(2031, 5, 7)
    with session_factory() as session:
        fx.refresh_customs_rates(session, fetch, today=day)
        fx.refresh_customs_rates(session, fetch, today=day)
        assert session.query(ExchangeRate).filter_by(rate_date=day).count() == 0
    assert len(calls) == 1  # not retried on every estimate


def test_estimate_uses_the_newly_downloaded_rate(client, monkeypatch):
    from clearpath import main

    today = fx.ethiopian_today()
    monkeypatch.setenv("LIVE_EXCHANGE_RATES", "true")
    get_settings.cache_clear()
    fx._tried.clear()
    monkeypatch.setattr(main, "live_sources", lambda: fx.RateSources(
        customs=lambda on: [EswRate("USD", "US Dollar", 200.0, 1)], market=None))
    response = client.post("/estimate", json={"currency": "USD", "items": [
        {"description": "Phone", "hs_code": "85171390", "value": "100"}]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert Decimal(body["exchange_rate"]) == 200 and body["rate_date"] == today.isoformat()


def test_market_rate_converts_between_currencies():
    rates = fx.MarketRates("2031-05-06", {"USD": Decimal(1), "EUR": Decimal("0.9"), "KES": Decimal(130)})
    assert rates.rate("EUR", "KES") == Decimal(130) / Decimal("0.9")
    assert rates.rate("USD", "XXX") is None


def test_world_estimate_adds_the_local_currency():
    from clearpath.main import with_local_currency
    from clearpath.world import Country, world_estimate

    kenya = Country("KE", "KEN", "Kenya", "404", currency="KES")
    result = world_estimate(kenya, [("Phone", "851713", Decimal(100))], lambda code: None, "USD", tariff_year=2023)
    market = fx.MarketRates("2031-05-06", {"USD": Decimal(1), "KES": Decimal(130)})
    local = with_local_currency(result, kenya, fx.RateSources(customs=None, market=lambda: market))
    assert local.local_currency == "KES" and local.local_rate == 130
    assert local.local_customs_value == result.customs_value * 130 and local.local_rate_date == "2031-05-06"
    assert with_local_currency(result, kenya, None).local_currency is None
