from datetime import date

from core.money import fmt_inr, short_date, spoken_day


def test_fmt_inr():
    assert fmt_inr(150000) == "₹1,50,000"
    assert fmt_inr(3600) == "₹3,600"
    assert fmt_inr(45000) == "₹45,000"
    assert fmt_inr(300) == "₹300"
    assert fmt_inr(0) == "₹0"
    assert fmt_inr(12345678) == "₹1,23,45,678"
    assert fmt_inr(-4500) == "-₹4,500"


def test_dates():
    assert spoken_day(date(2026, 12, 15)) == "the 15th"
    assert spoken_day(date(2026, 12, 1)) == "the 1st"
    assert spoken_day(date(2026, 12, 12)) == "the 12th"
    assert spoken_day(date(2026, 12, 23)) == "the 23rd"
    assert short_date(date(2026, 12, 15)) == "15 Dec"
