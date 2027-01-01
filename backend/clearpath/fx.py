"""Exchange rates, checked when an estimate is made.

* Ethiopia: the customs rate the Ethiopian Single Window publishes (the one customs uses). Every estimate
  checks it again, at most every RECHECK_SECONDS, so a rate changed during the day is picked up; when the
  site cannot be reached, the latest stored rate is used and the estimate says so.
* Other countries: the day's market rate from ExchangeRate-API's open feed (no key, updated daily), to show
  the duty and VAT in the local currency. Customs offices use their own official rate, so this is a guide.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from clearpath.models import ExchangeRate
from clearpath.sources.esw import EswClient
from clearpath.sources.esw import ExchangeRate as EswRate

log = logging.getLogger(__name__)

EAT = ZoneInfo("Africa/Addis_Ababa")
MARKET_URL = "https://open.er-api.com/v6/latest/USD"
MARKET_SOURCE = "ExchangeRate-API (exchangerate-api.com), market rate"
RETRY_AFTER_SECONDS = 120  # a failed download is not retried for every estimate
RECHECK_SECONDS = 600  # a good download is trusted for this long, then checked again
MARKET_MAX_AGE_SECONDS = 3 * 3600


def ethiopian_today() -> date:
    return datetime.now(EAT).date()


@dataclass
class MarketRates:
    day: str  # date of the rates, YYYY-MM-DD
    per_usd: dict[str, Decimal]

    def rate(self, source: str, target: str) -> Decimal | None:
        """Units of `target` for one unit of `source`."""
        a, b = self.per_usd.get(source.upper()), self.per_usd.get(target.upper())
        if not a or not b:
            return None
        return b / a


@dataclass
class RateSources:
    customs: Callable[[date], list[EswRate]] | None  # None: use stored rates only
    market: Callable[[], MarketRates | None] | None


_tried: dict[date, float] = {}  # day -> when the last download was tried
_checked: dict[date, float] = {}  # day -> when the last download succeeded


def refresh_customs_rates(session: Session, fetch: Callable[[date], list[EswRate]] | None,
                          today: date | None = None) -> None:
    """Download the current Ethiopian customs rates and store them for the day, replacing an earlier copy.
    Skipped when they were downloaded less than RECHECK_SECONDS ago, or a failed try was very recent."""
    today = today or ethiopian_today()
    if fetch is None:
        return
    checked = _checked.get(today)
    if checked is not None and time.monotonic() - checked < RECHECK_SECONDS:
        return
    last = _tried.get(today)
    if last is not None and time.monotonic() - last < RETRY_AFTER_SECONDS:
        return
    _tried[today] = time.monotonic()
    try:
        rows = fetch(today)
    except Exception as error:  # the Single Window is often slow; the stored rates still work
        log.warning("Could not download the customs exchange rates for %s: %s", today, error)
        return
    seen = set()
    for row in rows:
        if row.currency in seen or row.rate_etb <= 0:
            continue
        seen.add(row.currency)
        session.merge(ExchangeRate(rate_date=today, currency=row.currency, name=row.name,
                                   rate_etb=row.rate_etb, per_units=row.per_units or 1))
    session.commit()
    if seen:
        _checked[today] = time.monotonic()


def rate_is_current(rate_date: date, today: date | None = None) -> bool:
    """The rate was downloaded from the Single Window today, within the last hour."""
    today = today or ethiopian_today()
    checked = _checked.get(today)
    return rate_date == today and checked is not None and time.monotonic() - checked < 3600


def esw_fetch(on: date) -> list[EswRate]:
    return EswClient(delay_seconds=0, timeout=15).fetch_exchange_rates(on)


_market: tuple[float, MarketRates] | None = None


def market_rates(fetch: Callable[[], dict] | None = None) -> MarketRates | None:
    """Today's market rates, kept for a few hours; the last good copy when the feed fails."""
    global _market
    if _market and time.monotonic() - _market[0] < MARKET_MAX_AGE_SECONDS:
        return _market[1]
    try:
        data = fetch() if fetch else httpx.get(MARKET_URL, timeout=15).raise_for_status().json()
        if data.get("result") != "success":
            raise ValueError(data.get("error-type", "no rates"))
        day = datetime.fromtimestamp(int(data["time_last_update_unix"]), EAT).date().isoformat()
        rates = MarketRates(day, {code: Decimal(str(value)) for code, value in data["rates"].items() if value})
    except Exception as error:
        log.warning("Could not download the market exchange rates: %s", error)
        return _market[1] if _market else None
    _market = (time.monotonic(), rates)
    return rates


def live_sources() -> RateSources:
    return RateSources(customs=esw_fetch, market=market_rates)
