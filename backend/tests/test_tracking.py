import pytest

from clearpath.tracking import TrackingError, container_check_digit, identify


def test_container_check_digit_matches_iso_6346():
    assert container_check_digit("CSQU305438") == 3  # the standard's own example


@pytest.mark.parametrize(
    ("raw", "number", "kind", "carrier"),
    [
        ("071-1234 5675", "071-12345675", "awb", "ethiopian"),
        ("17612345675", "176-12345675", "awb", "emirates"),
        ("999-00000000", "999-00000000", "awb", "air-china"),
        ("csqu 305438-3", "CSQU3054383", "container", None),  # a leasing company's container: no line
        ("PCIU9576208", "PCIU9576208", "container", "pil"),  # PIL, a line common on the Djibouti route
        ("MSCU1234566", "MSCU1234566", "container", "msc"),
        ("MEDUAB123456", "MEDUAB123456", "bill_of_lading", "msc"),
        ("ESL/ADD/2026/0042", "ESLADD20260042", "bill_of_lading", None),
    ],
)
def test_identify(raw, number, kind, carrier):
    found = identify(raw)
    assert (found.number, found.kind, found.carrier and found.carrier.id) == (number, kind, carrier)


def test_identify_takes_the_users_carrier():
    assert identify("ESL/ADD/2026/0042", "eslse").carrier.name.startswith("Ethiopian Shipping")
    with pytest.raises(TrackingError):
        identify("ESLADD20260042", "no-such-line")


@pytest.mark.parametrize("raw", ["071-12345676", "CSQU3054384", "hello", "12-34"])
def test_identify_rejects_typos_and_junk(raw):
    with pytest.raises(TrackingError):
        identify(raw)


def test_tracking_numbers_on_the_process(client):
    from clearpath.main import get_extractor
    from tests.test_extraction import StubExtractor, upload_invoice

    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    shipment_id, document_id = upload_invoice(client)
    base = f"/shipments/{shipment_id}/documents/{document_id}"
    client.post(f"{base}/extract")
    assert client.get(f"{base}/process").json()["tracking"] == []

    process = client.post(f"{base}/process/tracking", json={"number": "071 1234 5675"}).json()
    assert process["tracking"] == [{
        "number": "071-12345675", "kind": "awb", "kind_label": "Air waybill", "carrier_id": "ethiopian",
        "carrier_name": "Ethiopian Airlines Cargo", "carrier_mode": "air",
        "carrier_url": "https://cargo.ethiopianairlines.com/", "live": None,
    }]

    # A bill of lading without a known prefix: no carrier until the user picks one; adding it again sets it.
    process = client.post(f"{base}/process/tracking", json={"number": "ESL-ADD-0042"}).json()
    assert process["tracking"][1]["carrier_id"] is None
    process = client.post(f"{base}/process/tracking", json={"number": "ESLADD0042", "carrier": "eslse"}).json()
    assert [(t["number"], t["carrier_id"]) for t in process["tracking"]] == [
        ("071-12345675", "ethiopian"), ("ESLADD0042", "eslse"),
    ]

    response = client.post(f"{base}/process/tracking", json={"number": "CSQU3054384"})
    assert response.status_code == 422 and "check digit" in response.json()["detail"]

    report = client.post(f"{base}/report")
    assert report.status_code == 200
    from tests.test_review_report import pdf_text
    assert "Air waybill 071-12345675 (Ethiopian Airlines Cargo)" in pdf_text(report.content)

    process = client.delete(f"{base}/process/tracking/071-12345675").json()
    assert [t["number"] for t in process["tracking"]] == ["ESLADD0042"]
    assert {c["id"] for c in client.get("/tracking/carriers").json()} >= {"eslse", "ethiopian", "maersk"}
