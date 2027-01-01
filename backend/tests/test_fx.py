"""Exchange rates are checked when an estimate is made."""

from datetime import date
from decimal import Decimal

from clearpath import fx
from clearpath.config import get_settings
from clearpath.models import ExchangeRate
from clearpath.sources.esw import ExchangeRate as EswRate


def test_the_customs_rate_is_not_downloaded_twice_in_a_row(session_factory):
    calls = []

    def fetch(on):
        calls.append(on)
        return [EswRate("USD", "US Dollar", 170.5, 1), EswRate("JPY", "Yen", 110.0, 100)]

    fx._tried.clear()
    fx._checked.clear()
    day = date(2031, 5, 6)
    with session_factory() as session:
        fx.refresh_customs_rates(session, fetch, today=day)
        fx.refresh_customs_rates(session, fetch, today=day)  # checked a moment ago: no second download
        stored = {r.currency: r for r in session.query(ExchangeRate).filter_by(rate_date=day)}
    assert calls == [day]
    assert stored["USD"].rate_etb == 170.5 and stored["JPY"].per_units == 100


def test_a_failed_download_keeps_the_stored_rates_and_waits(session_factory):
    calls = []

    def fetch(on):
        calls.append(on)
        raise TimeoutError("esw.et is slow")

    fx._tried.clear()
    fx._checked.clear()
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
    fx._checked.clear()
    monkeypatch.setattr(main, "live_sources", lambda: fx.RateSources(
        customs=lambda on: [EswRate("USD", "US Dollar", 200.0, 1)], market=None))
    response = client.post("/estimate", json={"currency": "USD", "items": [
        {"description": "Phone", "hs_code": "85171390", "value": "100"}]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert Decimal(body["exchange_rate"]) == 200 and body["rate_date"] == today.isoformat()
    assert not any("could not be reached" in w for w in body["warnings"])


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


def test_a_rate_changed_during_the_day_is_picked_up(session_factory, monkeypatch):
    rates = iter([170.5, 171.25])
    clock = [1000.0]
    monkeypatch.setattr(fx.time, "monotonic", lambda: clock[0])
    fx._tried.clear()
    fx._checked.clear()
    day = date(2031, 5, 8)
    with session_factory() as session:
        fx.refresh_customs_rates(session, lambda on: [EswRate("USD", "US Dollar", next(rates), 1)], today=day)
        clock[0] += fx.RECHECK_SECONDS + 1
        fx.refresh_customs_rates(session, lambda on: [EswRate("USD", "US Dollar", next(rates), 1)], today=day)
        usd = session.query(ExchangeRate).filter_by(rate_date=day, currency="USD").one()
        assert usd.rate_etb == 171.25
        assert fx.rate_is_current(day, today=day)


def test_estimate_warns_when_the_single_window_is_down(client, monkeypatch):
    from clearpath import main

    monkeypatch.setenv("LIVE_EXCHANGE_RATES", "true")
    get_settings.cache_clear()
    fx._tried.clear()
    fx._checked.clear()

    def down(on):
        raise TimeoutError("esw.et is slow")

    monkeypatch.setattr(main, "live_sources", lambda: fx.RateSources(customs=down, market=None))
    response = client.post("/estimate", json={"currency": "USD", "items": [
        {"description": "Phone", "hs_code": "85171390", "value": "100"}]})
    assert response.status_code == 200, response.text
    assert "could not be reached" in response.json()["warnings"][0]
