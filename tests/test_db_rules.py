import pytest

from bolorder.rules.credit import available_credit, exceeds_credit
from bolorder.rules.pricing import quote_line, tier_rate
from bolorder.rules.route import Issue, Route, route
from bolorder.rules.schemes import apply_scheme
from bolorder.rules.units import UnitError, canonical_unit, to_units
from tests.conftest import DATA, TODAY

# ---------------------------------------------------------------- repo


def test_repo_loads_mock_data(repo):
    assert len(repo.products()) == 156
    assert repo.product("TEA-PRM-500").name == "Suraj Chai Premium Dust 500g"
    assert repo.retailer("R-014") is not None
    assert repo.last_order("R-014") is not None
    assert repo.average_order_value("R-014") > 0


def test_order_lifecycle_and_stock_reservation(repo):
    before = repo.stock("TEA-PRM-500").reserved_units
    lines = [{"sku": "TEA-PRM-500", "units": 24, "unit_rate": 120.0, "free_units": 2,
              "line_total": 2880.0}]
    oid = repo.create_order("R-014", lines, status="draft")
    repo.set_order_status(oid, "confirmed")
    repo.reserve_stock(lines)
    order, saved = repo.order(oid)
    assert order.status == "confirmed" and order.total == 2880.0
    assert saved[0].free_units == 2
    assert repo.stock("TEA-PRM-500").reserved_units == before + 26
    assert repo.last_order("R-014")[0].order_id == oid
    with pytest.raises(ValueError):
        repo.set_order_status(oid, "shipped")


def test_telegram_link_moves_between_retailers(repo):
    assert repo.link_telegram("R-001", "555")
    assert repo.link_telegram("R-002", "555")
    assert repo.retailer_by_telegram("555").retailer_id == "R-002"
    assert repo.retailer("R-001").telegram_user_id is None
    assert not repo.link_telegram("R-999", "555")


def test_learned_alias_is_saved_lowercase(repo):
    repo.add_alias("  Mera Wala CHAI ", "TEA-PRM-500", "R-014")
    (alias,) = repo.aliases()
    assert alias.alias_text == "mera wala chai" and alias.retailer_id == "R-014"


# ---------------------------------------------------------------- units

@pytest.mark.parametrize("spoken,expected", [
    ("peti", "case"), ("Darjan", "dozen"), ("ladi", "strip"), ("kilo", "kg"),
    ("packet", "unit"), ("cases", "case"), ("bori", None), (None, None)])
def test_canonical_unit(spoken, expected):
    assert canonical_unit(spoken, str(DATA / "units.csv")) == expected


def test_to_units_conversions():
    assert to_units(2, "case", 24, 500, "g") == 48
    assert to_units(5, "dozen", 48, 100, "g") == 60
    assert to_units(3, "strip", 60, 40, "g", strip_qty=12) == 36
    assert to_units(2, "kg", 24, 500, "g") == 4
    assert to_units(7, "unit", 24, 500, "g") == 7


@pytest.mark.parametrize("args", [
    (1, "strip", 24, 500, "g", None),    # not sold in strips
    (1, "kg", 24, 300, "g", None),        # 1 kg is not a whole number of 300 g packs
    (0, "case", 24, 500, "g", None),      # zero quantity
    (1, "bori", 24, 500, "g", None),      # unknown unit
])
def test_to_units_rejects_impossible(args):
    with pytest.raises(UnitError):
        to_units(*args)


# ---------------------------------------------------------------- schemes and pricing

def test_apply_scheme_types():
    assert apply_scheme(25, "buy_x_get_y", {"buy": 10, "free": 1}) == (2, 0.0)
    assert apply_scheme(25, "pct_off", {"pct": 3}) == (0, 3.0)
    with pytest.raises(ValueError):
        apply_scheme(1, "mystery", {})


def test_quote_applies_tier_and_buy_x_get_y(repo):
    p = repo.product("TEA-PRM-500")
    q = quote_line(p, 24, "A", repo.schemes(), TODAY)
    assert q.unit_rate == tier_rate(p.rate, "A")
    assert (q.free_units, q.scheme_id) == (2, "SCH-01")
    assert q.line_total == round(24 * q.unit_rate, 2)


def test_quote_respects_tier_and_dates(repo):
    tea = repo.product("TEA-PRM-500")
    assert quote_line(tea, 24, "C", repo.schemes(), TODAY).scheme_id is None   # tier C excluded
    oil = repo.product("OIL-GNT-15000")
    assert quote_line(oil, 2, "A", repo.schemes(), TODAY).scheme_id is None    # expired


def test_quote_pct_off_on_category(repo):
    soap = repo.product("SOP-NEM-75")
    q = quote_line(soap, 72, "C", repo.schemes(), TODAY)
    assert (q.scheme_id, q.discount_pct) == ("SCH-02", 3.0)
    assert q.line_total == round(72 * soap.rate * 0.97, 2)


def test_unknown_tier_rejected():
    with pytest.raises(ValueError):
        tier_rate(10, "Z")


# ---------------------------------------------------------------- credit and routing

def test_credit():
    assert available_credit(50000, 41200) == 8800
    assert exceeds_credit(9000, 50000, 41200)
    assert not exceeds_credit(8800, 50000, 41200)
    assert available_credit(10, 20) == 0


@pytest.mark.parametrize("kinds,rounds,question,expected", [
    ([], 0, True, Route.ANSWER_QUESTION),
    (["low_stt_confidence"], 0, False, Route.ASK_REPEAT),
    (["unsure_match"], 0, False, Route.CLARIFY),
    (["missing_qty", "over_credit"], 0, False, Route.CLARIFY),     # fix the order first
    (["short_stock"], 2, False, Route.OWNER_APPROVAL),             # out of clarify rounds
    (["over_credit"], 0, False, Route.OWNER_APPROVAL),
    (["large_order"], 0, False, Route.OWNER_APPROVAL),
    ([], 0, False, Route.READ_BACK),
])
def test_routing_table(kinds, rounds, question, expected):
    assert route([Issue(k) for k in kinds], rounds, question) == expected
