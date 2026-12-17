"""Imports into countries other than Ethiopia: destination, duty-only estimate from WITS, general checklist."""

from decimal import Decimal

import pytest

from clearpath.main import get_preloader, get_wits_client
from clearpath.world import (
    FOB_VALUATION,
    VatRate,
    WitsError,
    WitsRate,
    get_country,
    parse_wits,
    vat_for,
    world_estimate,
)

GOODS = {
    "currency": "USD",
    "incoterm": "FOB",
    "country_of_origin": "China",
    "freight_cost": 100,
    "line_items": [
        {"description": "Smartphones", "quantity": 10, "unit": "pcs", "total_price": 1000, "hs_code": "8517.13.90"},
        {"description": "Lipstick", "total_price": 200, "hs_code": "33041000"},
    ],
}


def wits_payload(rows: dict[str, tuple]) -> dict:
    """A WITS SDMX answer with (average, min, max, lines, non ad valorem lines) per 6-digit code. The product
    sits at key position 2, as in real answers, although its keyPosition says 3."""
    codes = list(rows)
    attributes = ["NOMENCODE", "EXCLUDEDFROM", "TARIFFTYPE", "SUM_OF_RATES", "MIN_RATE", "MAX_RATE",
                  "TOTALNOOFLINES", "NBR_PREF_LINES", "NBR_MFN_LINES", "NBR_NA_LINES", "OBS_VALUE_MEASURE"]
    values = {name: [] for name in attributes}

    def index(name: str, value) -> int:
        if str(value) not in values[name]:
            values[name].append(str(value))
        return values[name].index(str(value))

    series = {}
    for position, code in enumerate(codes):
        average, low, high, lines, specific = rows[code]
        observation = [average] + [None] * len(attributes)
        for name, value in (("MIN_RATE", low), ("MAX_RATE", high), ("TOTALNOOFLINES", lines),
                            ("NBR_NA_LINES", specific)):
            observation[attributes.index(name) + 1] = index(name, value)
        series[f"0:0:{position}:0:0"] = {"observations": {"0": observation}}
    return {
        "structure": {
            "dimensions": {"series": [
                {"id": "FREQ", "keyPosition": 0, "values": [{"id": "A"}]},
                {"id": "REPORTER", "keyPosition": 1, "values": [{"id": "404"}]},
                {"id": "PARTNER", "keyPosition": 2, "values": [{"id": "000"}]},
                {"id": "PRODUCTCODE", "keyPosition": 3, "values": [{"id": c} for c in codes]},
                {"id": "DATATYPE", "keyPosition": 4, "values": [{"id": "Reported"}]},
            ]},
            "attributes": {"observation": [{"id": n, "values": [{"id": v} for v in values[n]]} for n in attributes]},
        },
        "dataSets": [{"series": series}],
    }


KENYA = {"851713": (25, 25, 25, 1, 0), "330410": (10, 0, 35, 4, 0), "100630": (0, 0, 0, 1, 1)}


class FakeWits:
    def __init__(self, rates=None, error: str | None = None):
        self.rates = parse_wits(wits_payload(rates or KENYA))
        self.error = error
        self.calls = []

    def fetch(self, reporter, years=None):
        self.calls.append(reporter)
        if self.error:
            raise WitsError(self.error)
        return 2023, self.rates


@pytest.fixture
def wits(client):
    fake = FakeWits()
    client.app.dependency_overrides[get_wits_client] = lambda: fake
    client.app.dependency_overrides[get_preloader] = lambda: (lambda _client, _code: None)
    return fake


def shipment_to(client, destination: str, goods=GOODS) -> str:
    shipment = client.post("/shipments", json={"destination": destination}).json()
    document = client.post(f"/shipments/{shipment['id']}/manual-invoice", json=goods).json()["document"]
    return f"/shipments/{shipment['id']}/documents/{document['id']}"


def test_parse_wits_reads_rates_by_product():
    rates = parse_wits(wits_payload(KENYA))
    assert rates["330410"] == WitsRate(10.0, 0.0, 35.0, 4, 0)
    assert rates["100630"].non_ad_valorem == 1


def test_world_estimate_adds_freight_and_insurance_and_flags_ranges():
    kenya = get_country("KE")
    rates = parse_wits(wits_payload(KENYA))
    result = world_estimate(
        kenya, [("Phones", "85171390", Decimal(1000)), ("Lipstick", "33041000", Decimal(200)),
                ("Mystery", "99999999", Decimal(10))],
        rates.get, "usd", tariff_year=2023, freight=Decimal(121), insurance=Decimal(0), incoterm="FOB",
    )
    phones, lipstick, mystery = result.lines
    assert phones.customs_value == Decimal("1100.00") and phones.duty == Decimal("275.00")
    assert lipstick.rate == Decimal("10.0") and "0% to 35%" in lipstick.note
    assert mystery.rate is None and mystery.duty == 0
    assert result.duty == phones.duty + lipstick.duty
    assert result.currency == "USD" and result.valuation_basis == "CIF"
    assert any("insurance" in w for w in result.warnings)
    assert any("line 3" in w for w in result.warnings)


def test_fob_countries_leave_freight_out():
    assert "US" in FOB_VALUATION
    result = world_estimate(get_country("US"), [("Phones", "851713", Decimal(1000))],
                            parse_wits(wits_payload(KENYA)).get, "USD", tariff_year=2023, freight=Decimal(500))
    assert result.customs_value == Decimal(1000) and result.valuation_basis == "FOB"


def test_countries_list_marks_ethiopia_as_full(client):
    countries = {c["code"]: c for c in client.get("/countries").json()}
    assert len(countries) > 240
    assert countries["ET"]["full"] and not countries["KE"]["full"]
    assert countries["DE"]["duty_data"] and countries["KE"]["duty_data"]


def test_shipments_default_to_ethiopia_and_can_change_destination(client, wits):
    shipment = client.post("/shipments", json={}).json()
    assert shipment["destination"] == "ET"
    changed = client.put(f"/shipments/{shipment['id']}/destination", json={"country": "ke"})
    assert changed.status_code == 200 and changed.json()["destination"] == "KE"
    assert client.get(f"/shipments/{shipment['id']}").json()["destination"] == "KE"
    back = client.put(f"/shipments/{shipment['id']}/destination", json={"country": "ET"})
    assert back.json()["destination"] == "ET"
    assert client.put(f"/shipments/{shipment['id']}/destination", json={"country": "XX"}).status_code == 422
    assert client.post("/shipments", json={"destination": "QQ"}).status_code == 422


def test_world_estimate_downloads_the_tariff_once(client, wits):
    base = shipment_to(client, "KE")
    response = client.post(f"{base}/world-estimate")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["country_name"] == "Kenya" and body["tariff_year"] == 2023
    # FOB + freight 100, no insurance: smartphones 1000 + 83.33 freight at 25%
    assert Decimal(body["lines"][0]["duty"]) == Decimal("270.83")
    # Kenya's VAT of 16% on customs value + duty
    assert Decimal(body["vat_rate"]) == 16
    assert Decimal(body["lines"][0]["vat"]) == Decimal("216.67")
    assert Decimal(body["total"]) == Decimal(body["duty"]) + Decimal(body["vat"])
    assert client.post(f"{base}/world-estimate", json={"freight": "0"}).status_code == 200
    assert wits.calls == ["404"]  # the second estimate used the stored tariff

    # the Ethiopian estimate does not apply, and the Ethiopian one refuses
    assert client.post(f"{base}/estimate").status_code == 409


def test_world_estimate_for_eu_members_uses_the_eu_tariff(client, wits):
    base = shipment_to(client, "DE")
    assert client.post(f"{base}/world-estimate").status_code == 200
    assert wits.calls == ["918"]


def test_world_estimate_reports_wits_failure(client):
    client.app.dependency_overrides[get_wits_client] = lambda: FakeWits(error="WITS answered 500")
    client.app.dependency_overrides[get_preloader] = lambda: (lambda _client, _code: None)
    base = shipment_to(client, "KE")
    response = client.post(f"{base}/world-estimate")
    assert response.status_code == 503 and "Kenya" in response.json()["detail"]


def test_ethiopian_shipments_keep_the_full_estimate(client, wits):
    base = shipment_to(client, "ET")
    assert client.post(f"{base}/world-estimate").status_code == 409


def test_checklist_and_process_are_general_for_other_countries(client, wits):
    base = shipment_to(client, "KE")
    checklist = client.post(f"{base}/checklist").json()
    assert checklist["goods"] == []
    ids = [r["id"] for r in checklist["general"]]
    assert ids == ["goods-declaration", "world-permits", "origin-preference"]
    assert "Kenya customs" in checklist["general"][0]["agency"]

    process = client.get(f"{base}/process").json()
    assert process["mode_label"] == "Sea, to the port of entry"
    text = str(process)
    assert "Djibouti" not in text and "Ethiopia" not in text and "birr" not in text.lower()
    ids = [s["id"] for s in process["stages"]]
    assert "dispatch" in ids and "arrival" in ids and "bank-permit" not in ids
    payment = next(s for s in process["stages"] if s["id"] == "payment")
    assert "appears once" in payment["summary"]  # the tariff is not downloaded yet: no waiting on WITS

    client.post(f"{base}/world-estimate")
    payment = next(s for s in client.get(f"{base}/process").json()["stages"] if s["id"] == "payment")
    assert "USD" in payment["summary"]


def test_report_for_another_country(client, wits):
    base = shipment_to(client, "KE")
    response = client.post(f"{base}/report")
    assert response.status_code == 200 and response.content.startswith(b"%PDF")


RATES = parse_wits(wits_payload(KENYA))


def test_vat_rates_file_has_the_standard_rates():
    assert vat_for("KE").rate == 16 and vat_for("DE").rate == 19 and vat_for("TZ").rate == 18
    assert vat_for("US").rate == 0 and vat_for("BR").rate is None


def test_vat_is_charged_on_customs_value_plus_duty():
    result = world_estimate(get_country("KE"), [("Phones", "851713", Decimal(1000))], RATES.get, "USD",
                            tariff_year=2023, incoterm="CIF", vat=VatRate(Decimal(16)))
    line = result.lines[0]
    assert (line.duty, line.vat_base, line.vat) == (Decimal("250.00"), Decimal("1250.00"), Decimal("200.00"))
    assert result.total == Decimal("450.00")


def test_australian_gst_adds_freight_although_duty_does_not():
    result = world_estimate(get_country("AU"), [("Phones", "851713", Decimal(1000))], RATES.get, "USD",
                            tariff_year=2023, freight=Decimal(100), insurance=Decimal(20), incoterm="FOB",
                            vat=VatRate(Decimal(10)))
    line = result.lines[0]
    assert line.customs_value == Decimal(1000) and line.duty == Decimal("250.00")
    assert line.vat_base == Decimal("1370.00") and line.vat == Decimal("137.00")


def test_south_african_vat_uses_the_ten_percent_uplift():
    result = world_estimate(get_country("ZA"), [("Phones", "851713", Decimal(1000))], RATES.get, "USD",
                            tariff_year=2023, vat=VatRate(Decimal(15)))
    assert result.lines[0].vat_base == Decimal("1350.00")  # 1000 + 100 uplift + 250 duty


def test_unknown_or_absent_vat_is_said():
    brazil = world_estimate(get_country("BR"), [("Phones", "851713", Decimal(1000))], RATES.get, "USD",
                            tariff_year=2023, incoterm="CIF", vat=vat_for("BR"))
    assert brazil.vat == 0 and brazil.vat_rate is None
    assert any("Brazil" in w and "not included" in w for w in brazil.warnings)
    us = world_estimate(get_country("US"), [("Phones", "851713", Decimal(1000))], RATES.get, "USD",
                        tariff_year=2023, vat=vat_for("US"))
    assert us.vat == 0 and us.vat_rate == 0 and any("no VAT" in a for a in us.assumptions)
