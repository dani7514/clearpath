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
