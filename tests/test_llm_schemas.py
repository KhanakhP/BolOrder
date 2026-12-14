import pytest
from pydantic import ValidationError

from bolorder.llm.schemas import ChooserResult, RawLine, UnderstandResult


def test_order_needs_lines():
    with pytest.raises(ValidationError):
        UnderstandResult(intent="order")
    ok = UnderstandResult(intent="order", lines=[RawLine(mention="kadak 500", qty=2,
                                                         spoken_unit="peti")])
    assert ok.lines[0].qty == 2


def test_question_needs_text():
    with pytest.raises(ValidationError):
        UnderstandResult(intent="question")


def test_quantity_must_be_positive():
    with pytest.raises(ValidationError):
        RawLine(mention="marie", qty=0)


def test_chooser_rules():
    with pytest.raises(ValidationError):
        ChooserResult(unsure=False)
    with pytest.raises(ValidationError):
        ChooserResult(unsure=True)
    assert ChooserResult(unsure=True, reason="250 g or 500 g").sku is None
