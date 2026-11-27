from core.agents.price import breakdown, explain


def test_demo_numbers():
    b = breakdown(500)
    assert b["labour"] == 90
    assert b["fair"] == 300
    assert b["minimum"] == 265
    assert b["quote_total"] == 150000
    assert b["uplift"] == 45000


def test_explain_has_reason():
    t = explain(breakdown(500), "cotton kurtas")
    for s in ("₹300", "₹160", "1.5 h × ₹60 = ₹90", "₹15", "₹35", "₹265", "₹1,50,000", "₹45,000"):
        assert s in t


def test_no_loss_line_when_guess_higher():
    assert "lose" not in explain(breakdown(10, guess=400), "bags")
