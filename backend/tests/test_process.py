from datetime import date
from decimal import Decimal

from clearpath.checklist import ChecklistBuilder, ChecklistLine, DEFAULT_DATA_DIR
from clearpath.process import build_process


def checklist(*lines, origin="China", incoterm="FOB"):
    builder = ChecklistBuilder(DEFAULT_DATA_DIR)
    return builder.build([ChecklistLine(i, d, c) for i, (d, c) in enumerate(lines)], origin=origin, incoterm=incoterm)


def ids(process):
    return [stage.id for stage in process.stages]


def test_sea_process_on_fob_has_every_stage_in_order():
    process = build_process("sea", incoterm="FOB", checklist=checklist(("Smartphone", "85171300")),
                            total_to_pay=Decimal("442135.79"))
    assert ids(process) == ["deal", "permits", "insurance", "bank-permit", "freight", "dispatch", "declaration",
                            "arrival", "inspection", "payment", "release"]
    stages = {stage.id: stage for stage in process.stages}
    assert stages["freight"].who == "You, or your freight forwarder"
    assert "Freight invoice" in stages["freight"].documents
    assert "Telecom" in " ".join(stages["permits"].actions)
    assert "442,135.79 ETB" in stages["payment"].summary
    assert "CIQ inspection certificate (goods of Chinese origin)" in stages["dispatch"].documents
    assert any("Bill of lading" in d for d in stages["dispatch"].documents)
    assert "Djibouti" in stages["arrival"].title
    assert any("demurrage" in a for a in stages["release"].actions)
    assert (process.current, process.done, process.total) == ("deal", 0, 11)
    # phases come in one block each, in order
    phases = [stage.phase for stage in process.stages]
    assert sorted(set(phases), key=phases.index) == ["Before shipping", "In transit", "Clearance", "Delivery"]
    assert phases == sorted(phases, key=["Before shipping", "In transit", "Clearance", "Delivery"].index)


def test_air_and_cif_change_the_stages():
    process = build_process("air", incoterm="CIF", checklist=checklist(("Cotton T-shirts", "61091000")),
                            total_to_pay=None)
    stages = {stage.id: stage for stage in process.stages}
    assert "permits" not in stages  # no permit needed for T-shirts
    assert stages["freight"].who == "The supplier"
    assert stages["arrival"].title == "Arrival at Bole cargo terminal"
    assert any("Air waybill" in d for d in stages["dispatch"].documents)
    assert not any("demurrage" in a for a in stages["release"].actions)
    assert "appears once every line has an HS code" in stages["payment"].summary


def test_progress_marks_done_and_current_and_prohibited_goods_block():
    used_car = checklist(("Used Toyota Corolla petrol car", "87032300"))
    process = build_process("road", incoterm=None, checklist=used_car, total_to_pay=None,
                            progress={"deal": (date(2026, 12, 1), "signed"), "insurance": (None, None)})
    assert process.blockers
    assert process.stages[0].warning and "cannot be imported" in process.stages[0].warning
    assert [s.status for s in process.stages[:4]] == ["done", "current", "done", "todo"]
    assert process.stages[0].note == "signed"
    assert process.done == 2


# --- API ------------------------------------------------------------------------


def test_process_api_mode_and_progress(client, knowledge_for_api):
    from clearpath.main import get_extractor
    from tests.test_extraction import StubExtractor, upload_invoice

    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    shipment_id, document_id = upload_invoice(client)
    base = f"/shipments/{shipment_id}/documents/{document_id}"
    client.post(f"{base}/extract")

    process = client.get(f"{base}/process").json()
    assert process["mode"] == "sea" and process["current"] == "deal"

    process = client.put(f"{base}/process", json={"mode": "air"}).json()
    assert process["mode"] == "air"
    assert client.get(f"{base}/process").json()["mode"] == "air"

    response = client.put(f"{base}/process/stages/deal", json={"done_on": "2026-12-01", "note": "PO signed"})
    assert response.status_code == 200
    deal = response.json()["stages"][0]
    assert (deal["status"], deal["done_on"], deal["note"]) == ("done", "2026-12-01", "PO signed")
    assert response.json()["current"] == "insurance"

    today = client.put(f"{base}/process/stages/insurance").json()["stages"][1]
    assert today["done_on"] is not None

    assert client.put(f"{base}/process/stages/nope").status_code == 404
    process = client.delete(f"{base}/process/stages/deal").json()
    assert process["current"] == "deal" and process["done"] == 1
    assert client.put(f"{base}/process", json={"mode": "boat"}).status_code == 422


def test_process_uses_the_costs_typed_by_the_user(client, knowledge_for_api):
    from clearpath.main import get_classifier, get_extractor
    from tests.test_classification import StubClassifier
    from tests.test_extraction import StubExtractor, upload_invoice

    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    client.app.dependency_overrides[get_classifier] = lambda: StubClassifier(knowledge_for_api)
    shipment_id, document_id = upload_invoice(client)
    base = f"/shipments/{shipment_id}/documents/{document_id}"
    client.post(f"{base}/extract")
    client.post(f"{base}/classify")

    expected = client.post(f"{base}/estimate", json={"freight": "100", "incoterm": "CIF"}).json()["total_payable"]
    process = client.get(f"{base}/process", params={"freight": "100", "incoterm": "CIF"}).json()
    payment = next(s for s in process["stages"] if s["id"] == "payment")
    assert f"{float(expected):,.2f} ETB" in payment["summary"]
    freight = next(s for s in process["stages"] if s["id"] == "freight")
    assert freight["who"] == "The supplier"


def test_process_starts_on_the_mode_the_invoice_shows(client, knowledge_for_api):
    from clearpath.main import get_extractor
    from tests.test_extraction import StubExtractor, sample_extraction, upload_invoice

    extraction = sample_extraction().model_copy(update={"transport_mode": "air"})
    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor(result=extraction)
    shipment_id, document_id = upload_invoice(client)
    base = f"/shipments/{shipment_id}/documents/{document_id}"
    client.post(f"{base}/extract")

    assert client.get(f"{base}/process").json()["mode"] == "air"
    # The user's choice wins over the invoice.
    assert client.put(f"{base}/process", json={"mode": "sea"}).json()["mode"] == "sea"
