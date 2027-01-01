from decimal import Decimal

from clearpath.duty import EstimateItem, Rates, estimate


def rates(_code):
    return Rates(duty=Decimal(10), excise=Decimal(0), vat=Decimal(15), surtax=Decimal(10), withholding=Decimal(3))


def test_internal_freight_and_other_costs_go_into_the_customs_value():
    items = [EstimateItem(description="a", hs_code="85258300", value=Decimal(300)),
             EstimateItem(description="b", hs_code="85258300", value=Decimal(100))]
    e = estimate(items, rates, "USD", Decimal(100), freight=Decimal(40), internal_freight=Decimal(20),
                 other_costs=Decimal(4), insurance=Decimal(500))
    assert e.cif_foreign == Decimal(464)
    assert e.cif_etb == Decimal(46900)
    assert e.valuation.internal_freight == Decimal("20.00") and e.valuation.other_costs == Decimal("4.00")
    assert e.valuation.external_freight == Decimal("40.00") and e.valuation.customs_value == Decimal(46900)
    assert [l.internal_freight_share for l in e.lines] == [Decimal("15.00"), Decimal("5.00")]
    assert [l.other_costs_share for l in e.lines] == [Decimal("3.00"), Decimal("1.00")]
    without = estimate(items, rates, "USD", Decimal(100), freight=Decimal(40), insurance=Decimal(500))
    assert e.total_payable > without.total_payable


def test_valuation_note_matches_ecms_total_costs():
    # The eCMS valuation note Daniel sent: rate 163.0772 (shown cut to 163.07); freight 588.20, internal 37.53, other 100.83 USD,
    # insurance 1,175 ETB -> Total Costs 119,660 (95,922 + 6,120 + 1,175 + 16,443, each rounded to the birr).
    items = [EstimateItem(description="goods", hs_code="85258300", value=Decimal("9872.70"))]
    e = estimate(items, rates, "USD", Decimal("163.0772"), freight=Decimal("588.20"), internal_freight=Decimal("37.53"),
                 other_costs=Decimal("100.83"), insurance=Decimal(1175))
    assert abs(e.valuation.total_costs - Decimal(119660)) < 1
    assert e.valuation.customs_value == money_round(Decimal("9872.70") * Decimal("163.0772")) + e.valuation.total_costs


def money_round(x):
    return x.quantize(Decimal("0.01"))


def test_deductions_come_off_the_customs_value():
    items = [EstimateItem(description="a", hs_code="85258300", value=Decimal(1000))]
    e = estimate(items, rates, "USD", Decimal(100), freight=Decimal(100), deductions=Decimal(50))
    assert e.cif_foreign == Decimal(1050) and e.cif_etb == Decimal(105000)
    assert e.valuation.deductions == Decimal("50.00") and e.valuation.total_costs == Decimal("5000.00")
