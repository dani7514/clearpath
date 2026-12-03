from clearpath.sources.esw import parse_exchange_rate, parse_tariff_row, parse_tree_node


def test_parse_tariff_row():
    row = {
        "cmdtHsCd": "33041000",
        "cmdtHsDesc": "-Lip make-up   preparations",
        "qtyCd": "UNT",
        "dutyTaxRt": 35.0,
        "vatRt": 15.0,
        "etaxRt": 100.0,
        "surTaxRt": 10.0,
        "whtxRt": 3.0,
    }
    line = parse_tariff_row(row)
    assert line.hs_code == "33041000"
    assert line.description == "-Lip make-up preparations"
    assert (line.duty_rate, line.excise_rate, line.vat_rate) == (35.0, 100.0, 15.0)
    assert (line.surtax_rate, line.withholding_rate) == (10.0, 3.0)


def test_parse_tariff_row_handles_missing_rates():
    line = parse_tariff_row({"cmdtHsCd": "10061000", "cmdtHsDesc": "Rice", "vatRt": None})
    assert line.vat_rate == 0.0
    assert line.unit is None


def test_parse_tree_node_strips_code_prefix():
    node = parse_tree_node({"key": "8517", "title": "8517-Telephone sets, including smartphones."})
    assert node.code == "8517"
    assert node.title == "Telephone sets, including smartphones"


def test_parse_exchange_rate():
    rate = parse_exchange_rate(
        {"currCd": "USD", "currNm": "United States Dollar", "fxrt": "163.07", "basisUnitAmt": "1"}
    )
    assert rate.currency == "USD"
    assert rate.rate_etb == 163.07
    assert rate.per_units == 1.0
