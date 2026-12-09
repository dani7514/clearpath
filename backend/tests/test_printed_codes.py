import pytest

from clearpath.extraction import LineItem
from clearpath.main import get_extractor
from clearpath.printed_codes import match_printed_code
from tests.test_extraction import StubExtractor, sample_extraction, upload_invoice

TARIFF = ["33041000", "85171310", "85171390", "85219010", "85219090"]


def lines_under(prefix: str) -> list[str]:
    return [code for code in TARIFF if code.startswith(prefix)]


@pytest.mark.parametrize(
    ("printed", "expected"),
    [
        ("3304100000", "33041000"),  # Chinese 10 digits, the only line under 3304.10
        ("3304.10", "33041000"),  # 6 digits are enough when one line fits
        ("8521909090", "85219090"),  # first 8 digits are an Ethiopian line
        ("8517.13.90", "85171390"),
        ("8517130000", None),  # 8517.13 has two lines: the user picks
        ("8517.13", None),
    ],
)
def test_match_printed_code(printed, expected):
    match = match_printed_code(printed, lines_under)
    assert match is not None and match.hs_code == expected
    assert match.subheading == "".join(ch for ch in printed if ch.isdigit())[:6]


@pytest.mark.parametrize("printed", [None, "", "8517", "n/a"])
def test_match_printed_code_needs_six_digits(printed):
    assert match_printed_code(printed, lines_under) is None


def test_printed_codes_feed_the_estimate_without_the_ai(client):
    """A proforma with China's 10-digit codes: lines whose code fits one tariff line get it; the others wait."""
    extraction = sample_extraction(
        invoice_total=2400.0,
        line_items=[
            LineItem(description="Lipstick", quantity=100, unit="pcs", unit_price=3, total_price=300,
                     hs_code_on_document="3304100000"),
            LineItem(description="Smartphone", quantity=10, unit="pcs", unit_price=150, total_price=1500,
                     hs_code_on_document="8517130000"),
            LineItem(description="Phone", quantity=4, unit="pcs", unit_price=150, total_price=600,
                     hs_code_on_document="8517.13.90"),
        ],
    )
    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor(result=extraction)
    shipment_id, document_id = upload_invoice(client)
    base = f"/shipments/{shipment_id}/documents/{document_id}"

    assert client.post(f"{base}/extract").status_code == 200
    lines = client.get(f"{base}/classifications").json()
    assert [(l["item_index"], l["review"]["hs_code"], l["review"]["note"]) for l in lines] == [
        (0, "33041000", "printed on the invoice"),
        (2, "85171390", "printed on the invoice"),
    ]

    # Saving the printed 10-digit code itself is refused, naming the lines to pick from.
    refused = client.put(f"{base}/lines/1/hs-code", json={"hs_code": "8517130000"})
    assert refused.status_code == 422
    assert "pick one of: 8517.13.10, 8517.13.90" in refused.json()["detail"]

    # The ambiguous line gets the user's pick; reading the invoice again keeps it.
    assert client.put(f"{base}/lines/1/hs-code", json={"hs_code": "85171310"}).status_code == 200
    assert client.post(f"{base}/extract").status_code == 200
    estimate = client.post(f"{base}/estimate").json()
    assert [line["hs_code"] for line in estimate["lines"]] == ["33041000", "85171310", "85171390"]
