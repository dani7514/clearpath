import json

import pytest

from clearpath.checklist import DEFAULT_DATA_DIR, ChecklistBuilder, ChecklistLine
from clearpath.sources.esw import merge_forms_and_attachments, parse_numbered_list


@pytest.fixture(scope="module")
def builder() -> ChecklistBuilder:
    return ChecklistBuilder()  # the real, reviewed rule file


def goods_ids(checklist):
    return {r.id: r.lines for r in checklist.goods}


# --- Single Window parsing ----------------------------------------------------


def test_parse_numbered_list_keeps_commas_inside_names():
    text = "[1] Commercial Invoice,[2] AWB/BL/Truck way bill(Cargo, DHL),[3] Other documents"
    assert parse_numbered_list(text) == {
        "1": "Commercial Invoice", "2": "AWB/BL/Truck way bill(Cargo, DHL)", "3": "Other documents",
    }


def test_merge_forms_and_attachments():
    forms = [
        {"cbraCd": "ECA", "cbraNm": "Ethiopian Communications Authority", "formCd": "ED_REQ_PI",
         "formNm": "Pre-Import Permit", "formTpCd": "REQ", "bizTpCd": "CB", "useYn": "Y"},
        {"cbraCd": "ECA", "formCd": "ED_RES_PI", "formNm": "Response", "formTpCd": "RES"},
    ]
    attachments = [{"cbraCd": "ECA", "formCd": "ED_REQ_PI",
                    "attchDocGroup1": "[1] Pro-forma Invoice,[2] Technical specification",
                    "attchDocGroup2": "[1] Y,[2] N"}]
    [form] = merge_forms_and_attachments(forms, attachments)
    assert form.agency_name == "Ethiopian Communications Authority"
    assert [(d.name, d.required) for d in form.documents] == [("Pro-forma Invoice", True), ("Technical specification", False)]


# --- rule file ------------------------------------------------------------------


def test_every_rule_is_sourced_and_its_forms_exist(builder):
    for rule in builder.rules:
        assert rule.sources, rule.id
        assert rule.hs_prefixes or rule.keywords or rule.patterns, rule.id
        for form_code in rule.esw_forms:
            assert (rule.agency_code, form_code) in builder.forms, (rule.id, form_code)


def test_rule_prefixes_point_at_real_tariff_codes():
    lines = json.loads((DEFAULT_DATA_DIR / "tariff.json").read_text(encoding="utf-8"))["lines"]
    codes = [line["hs_code"] for line in lines]
    for rule in ChecklistBuilder().rules:
        for prefix in rule.hs_prefixes:
            assert any(code.startswith(prefix) for code in codes), (rule.id, prefix)


# --- matching ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "description, hs_code, expected",
    [
        ("Lipstick", "33041000", {"efda-cosmetics"}),
        ("Smartphone", "85171390", {"eca-telecom"}),
        ("Paracetamol 500mg tablets", "30049090", {"efda-medicines"}),
        ("Toyota Corolla, petrol", "87032313", {"ban-fuel-cars", "motl-vehicles-machinery"}),
        ("Electric car", "87038000", {"motl-vehicles-machinery"}),
        ("Quadcopter drone", "88062200", {"insa-security-equipment"}),
        ("Handheld walkie-talkie", "85176200", {"eca-telecom", "insa-security-equipment"}),
        ("Cotton T-shirts", "61091000", set()),
        ("Used industrial sewing machine", "84522900", {"used-goods"}),
        ("Parts of a kind used in sewing machines", "84529000", set()),
        ("Second-hand laptop", "84713090", {"used-goods"}),
    ],
)
def test_rules_match_expected_goods(builder, description, hs_code, expected):
    checklist = builder.build([ChecklistLine(0, description, hs_code)])
    assert set(goods_ids(checklist)) == expected


def test_prohibitions_come_first_and_lines_are_grouped(builder):
    lines = [
        ChecklistLine(0, "Lipstick", "33041000"),
        ChecklistLine(1, "Petrol car", "87032313"),
        ChecklistLine(2, "Perfume", "33030000"),
        ChecklistLine(3, "Unknown", None),
    ]
    checklist = builder.build(lines)
    assert checklist.goods[0].kind == "prohibited"
    assert goods_ids(checklist)["efda-cosmetics"] == [0, 2]
    assert checklist.unclassified_lines == [3]


# --- general documents -----------------------------------------------------------------


def declaration(checklist):
    return next(r for r in checklist.general if r.id == "goods-declaration")


def test_general_documents_depend_on_origin_and_incoterm(builder):
    fob_china = builder.build([], origin="China", incoterm="FOB")
    text = " ".join(declaration(fob_china).requirements)
    assert "Freight invoice" in text and "CIQ" in text

    cif_germany = builder.build([], origin="Germany", incoterm="CIF")
    text = " ".join(declaration(cif_germany).requirements)
    assert "Freight invoice" not in text and "CIQ" not in text
    assert {r.id for r in cif_germany.general} == {"bank-permit", "marine-insurance", "goods-declaration"}

    kenya = builder.build([], origin="Kenya")
    assert "comesa-origin" in {r.id for r in kenya.general}


def test_general_items_carry_official_form_documents(builder):
    bank = next(r for r in builder.build([]).general if r.id == "bank-permit")
    documents = {d.name: d.required for d in bank.forms[0].documents}
    assert documents["Insurance Certificate"] is True
    assert "Other documents" not in documents


# --- API ------------------------------------------------------------------------------------


def test_checklist_endpoint(client):
    response = client.post(
        "/checklist",
        json={"lines": [{"description": "Smartphone", "hs_code": "85171390"}], "origin": "China", "incoterm": "FOB"},
    )
    assert response.status_code == 200
    body = response.json()
    assert [r["id"] for r in body["goods"]] == ["eca-telecom"]
    assert body["disclaimer"]


def test_document_checklist_uses_classifications(client, knowledge_for_api):
    from clearpath.main import get_classifier, get_extractor
    from tests.test_classification import StubClassifier
    from tests.test_extraction import StubExtractor, upload_invoice

    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    client.app.dependency_overrides[get_classifier] = lambda: StubClassifier(knowledge_for_api, fail_on="Phone case")
    shipment_id, document_id = upload_invoice(client)
    base = f"/shipments/{shipment_id}/documents/{document_id}"
    assert client.post(f"{base}/checklist").status_code == 409

    client.post(f"{base}/extract")
    client.post(f"{base}/classify")
    body = client.post(f"{base}/checklist").json()
    assert {r["id"]: r["lines"] for r in body["goods"]} == {"eca-telecom": [0]}
    assert body["unclassified_lines"] == [1]

    body = client.post(f"{base}/checklist", json={"hs_codes": {"1": "33041000"}}).json()
    assert {r["id"]: r["lines"] for r in body["goods"]} == {"eca-telecom": [0], "efda-cosmetics": [1]}
