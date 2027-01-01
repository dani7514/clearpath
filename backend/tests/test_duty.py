"""Duty calculator tests. Expected amounts are worked out by hand from docs/tax-formula.md."""

from decimal import Decimal as D

import pytest

from clearpath.duty import EstimateError, EstimateItem, Rates, allocate, estimate, line_taxes

LIPSTICK = Rates(duty=35, excise=100, vat=15, surtax=10, withholding=3)
PHONE = Rates(duty=15, excise=0, vat=15, surtax=0, withholding=3)
TARIFF = {"33041000": LIPSTICK, "85171390": PHONE}


def amounts(taxes):
    return {t.code: t.amount for t in taxes}


def test_line_with_excise_and_surtax():
    # Receipt order. CIF 1,000: duty 350; excise (1,350) x 100% = 1,350; surtax (2,700) x 10% = 270;
    # VAT (2,970) x 15% = 445.50; withholding 30; no levy because surtax applies.
    assert amounts(line_taxes(D("1000"), LIPSTICK)) == {
        "duty": D("350.00"), "excise": D("1350.00"), "vat": D("445.50"),
        "surtax": D("270.00"), "withholding": D("30.00"),
    }


def test_line_without_surtax_pays_social_welfare_levy():
    # CIF 1,000: duty 150; excise 0; surtax 0; levy 30; VAT (1,180) x 15% = 177; withholding 30.
    taxes = line_taxes(D("1000"), PHONE)
    assert amounts(taxes) == {
        "duty": D("150.00"), "excise": D("0.00"), "vat": D("177.00"),
        "surtax": D("0.00"), "withholding": D("30.00"), "social_welfare_levy": D("30.00"),
    }
    vat = next(t for t in taxes if t.code == "vat")
    assert vat.base == D("1180.00") and vat.formula == "CIF + duty + excise + social welfare levy"


def test_taxes_round_half_up_to_the_cent():
    # CIF 0.10: duty 0.10 x 15% = 0.015, rounded half up to 0.02
    taxes = amounts(line_taxes(D("0.10"), PHONE))
    assert taxes["duty"] == D("0.02")


def test_allocate_shares_add_up_exactly():
    assert allocate(D("10"), [D("100"), D("200")]) == [D("3.33"), D("6.67")]
    shares = allocate(D("100"), [D("1")] * 3)
    assert shares == [D("33.33"), D("33.33"), D("33.34")] and sum(shares) == D("100")
    assert allocate(D("0"), [D("5")]) == [D("0")]


def test_full_estimate_converts_allocates_and_totals():
    items = [
        EstimateItem(description="Lipstick", hs_code="3304.10.00", value=D("10")),
        EstimateItem(description="Smartphone", hs_code="85171390", value=D("20")),
    ]
    result = estimate(items, TARIFF.get, "usd", D("100"), freight=D("3"), incoterm="CFR")

    # Freight 3 shared 1 : 2; CIF 11 and 22 USD -> 1,100 and 2,200 birr.
    lipstick, phone = result.lines
    assert (lipstick.freight_share, phone.freight_share) == (D("1.00"), D("2.00"))
    assert (lipstick.cif_etb, phone.cif_etb) == (D("1100.00"), D("2200.00"))
    assert lipstick.hs_code == "33041000"

    # Lipstick: 385 + 1,485 + surtax 297 + VAT (3,267) 490.05 = 2,657.05 final; withholding 33.
    assert lipstick.final_taxes == D("2657.05") and lipstick.withholding == D("33.00")
    # Phone: 330 + 0 + levy 66 + VAT (2,596) 389.40 = 785.40 final; withholding 66.
    assert phone.final_taxes == D("785.40") and phone.withholding == D("66.00")

    assert result.cif_foreign == D("33") and result.cif_etb == D("3300.00")
    assert result.final_taxes == D("3442.45")
    assert result.withholding == D("99.00")
    assert result.total_payable == D("3541.45")
    totals = {t.code: t.amount for t in result.totals}
    assert totals["duty"] == D("715.00") and totals["social_welfare_levy"] == D("66.00")
    assert result.currency == "USD"
    assert any("insurance" in w for w in result.warnings)


def test_valuation_note_shows_insurance_in_birr_with_two_decimals():
    items = [EstimateItem(description="Smartphone", hs_code="85171390", value=D("20"))]
    note = estimate(items, TARIFF.get, "usd", D("100"), freight=D("3"), insurance=D("50"), incoterm="FOB").valuation
    assert note.invoice_value == D("20.00") and note.external_freight == D("3.00")
    assert note.insurance == D("50.00")
    assert note.internal_freight == D("0.00") and note.other_costs == D("0.00")
    assert note.customs_value == D("2350.00")
    assert [str(v) for v in (note.external_freight, note.internal_freight, note.insurance, note.other_costs)] == [
        "3.00", "0.00", "50.00", "0.00"]


def test_insurance_is_in_birr_and_added_after_conversion():
    items = [
        EstimateItem(description="Lipstick", hs_code="33041000", value=D("10")),
        EstimateItem(description="Smartphone", hs_code="85171390", value=D("30")),
    ]
    result = estimate(items, TARIFF.get, "USD", D("100"), freight=D("4"), insurance=D("200"), incoterm="FOB")
    lipstick, phone = result.lines
    # 200 birr of insurance shared 1 : 3, added to (value + freight) x 100.
    assert (lipstick.insurance_share, phone.insurance_share) == (D("50.00"), D("150.00"))
    assert (lipstick.cif_foreign, lipstick.cif_etb) == (D("11.00"), D("1150.00"))
    assert (phone.cif_foreign, phone.cif_etb) == (D("33.00"), D("3450.00"))
    assert result.cif_foreign == D("44") and result.cif_etb == D("4600.00") and result.insurance == D("200.00")

    # Insurance printed on the invoice is in its currency: converted, then added the same way.
    printed = estimate(items, TARIFF.get, "USD", D("100"), freight=D("4"), insurance_foreign=D("2"), incoterm="FOB")
    assert printed.insurance == D("200.00") and printed.cif_etb == D("4600.00")


@pytest.mark.parametrize(
    "incoterm, freight, insurance, expected",
    [
        ("CIF", 0, 0, []),
        ("FOB", 0, 0, ["freight", "insurance"]),
        ("FOB", 5, 1, []),
        ("CFR", 5, 0, ["insurance"]),
        ("EXW", 5, 1, ["port of export"]),
        ("DDP", 0, 0, ["inside Ethiopia"]),
        (None, 0, 0, ["No Incoterm"]),
    ],
)
def test_incoterm_warnings(incoterm, freight, insurance, expected):
    items = [EstimateItem(description="Phone", hs_code="85171390", value=D("100"))]
    result = estimate(items, TARIFF.get, "USD", D("1"), freight=D(freight), insurance=D(insurance), incoterm=incoterm)
    assert len(result.warnings) == len(expected)
    for warning, word in zip(result.warnings, expected):
        assert word in warning


def test_unknown_code_is_rejected():
    items = [EstimateItem(description="Thing", hs_code="99999999", value=D("1"))]
    with pytest.raises(EstimateError, match="line 1: 99999999"):
        estimate(items, TARIFF.get, "USD", D("1"))


def test_no_items_or_bad_rate_rejected():
    with pytest.raises(EstimateError):
        estimate([], TARIFF.get, "USD", D("1"))
    items = [EstimateItem(description="Phone", hs_code="85171390", value=D("1"))]
    with pytest.raises(EstimateError):
        estimate(items, TARIFF.get, "USD", D("0"))


# --- API --------------------------------------------------------------------
# Fixture exchange rate: 1 USD = 163.07 birr.


def test_estimate_endpoint(client):
    response = client.post(
        "/estimate",
        json={"currency": "USD", "incoterm": "CIF", "items": [{"description": "Phone", "hs_code": "85171390", "value": "100"}]},
    )
    assert response.status_code == 200
    body = response.json()
    # CIF 16,307: duty 2,446.05; levy 489.21; VAT (19,242.26) x 15% = 2,886.34 (2,886.339 rounded); WHT 489.21
    assert D(body["cif_etb"]) == D("16307.00")
    assert D(body["final_taxes"]) == D("2446.05") + D("2886.34") + D("489.21")
    assert D(body["withholding"]) == D("489.21")
    assert body["rate_date"] == "2026-12-03"


def test_estimate_endpoint_errors(client):
    item = {"description": "Phone", "hs_code": "85171390", "value": "1"}
    assert client.post("/estimate", json={"currency": "XYZ", "items": [item]}).status_code == 422
    bad = {**item, "hs_code": "12345678"}
    response = client.post("/estimate", json={"currency": "USD", "items": [bad]})
    assert response.status_code == 422 and "12345678" in response.json()["detail"]


def test_estimate_in_birr_needs_no_exchange_rate(client):
    response = client.post(
        "/estimate", json={"currency": "ETB", "items": [{"description": "Phone", "hs_code": "85171390", "value": "1000"}]}
    )
    assert D(response.json()["final_taxes"]) == D("150") + D("177") + D("30")


def test_estimate_document_uses_classifications_and_overrides(client, knowledge_for_api):
    from clearpath.main import get_classifier, get_extractor
    from tests.test_classification import StubClassifier
    from tests.test_extraction import StubExtractor, upload_invoice

    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    client.app.dependency_overrides[get_classifier] = lambda: StubClassifier(knowledge_for_api, fail_on="Phone case")
    shipment_id, document_id = upload_invoice(client)
    base = f"/shipments/{shipment_id}/documents/{document_id}"
    client.post(f"{base}/extract")
    client.post(f"{base}/classify")

    # Line 2 (phone case) failed to classify: the estimate says what is missing.
    missing = client.post(f"{base}/estimate")
    assert missing.status_code == 422 and "line 2 (HS code)" in missing.json()["detail"]

    # The user supplies the missing code (lipstick rates, just for the test) and freight.
    response = client.post(f"{base}/estimate", json={"hs_codes": {"1": "33041000"}, "freight": "21"})
    assert response.status_code == 200
    body = response.json()
    assert [line["hs_code"] for line in body["lines"]] == ["85171390", "33041000"]
    # Values 1,500 and 600 USD; freight 21 shared 15 : 6.
    assert [D(line["freight_share"]) for line in body["lines"]] == [D("15.00"), D("6.00")]
    assert D(body["cif_foreign"]) == D("2121")


def test_order_matches_the_customs_receipt():
    """A real eCMS receipt: VAT / 15% = CIF + duty + excise + surtax + social welfare levy."""
    codes = [t.code for t in line_taxes(D("1000"), PHONE)]
    assert codes == ["duty", "excise", "surtax", "social_welfare_levy", "vat", "withholding"]
    duty, cif_total, surtax, levy, vat = D("837739.65"), D("4636475"), D("96031.20"), D("117753.99"), D("853199.95")
    assert abs((cif_total + duty + surtax + levy) * D("0.15") - vat) < D("0.10")
