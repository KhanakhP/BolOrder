from types import SimpleNamespace

import numpy as np
import pytest

from bolorder.llm.client import LLMClient, LLMError, parse_json, rate_limit_wait
from bolorder.llm.schemas import ChooserResult, UnderstandResult
from bolorder.llm.templates import render
from bolorder.matching import ProductMatcher, normalize
from bolorder.matching.docs import DocumentIndex
from bolorder.matching.fuse import rrf, weighted
from bolorder.matching.normalize import price_point, size_tokens
from tests.conftest import DATA

# ---------------------------------------------------------------- normalize


@pytest.mark.parametrize("raw,expected", [
    ("Suraj Premium Kadak paanch sau gram", "suraj premium kadak 500g"),
    ("premium kadak aadha kilo", "premium kadak 500g"),
    ("pahadi gold leaf paav kilo", "pahadi gold leaf 250g"),
    ("1 Kilo atta", "1kg atta"),
    ("500 ML liquid", "500ml liquid"),
    ("bhai do peti marie bhej dena", "do peti marie"),
    ("कड़क वाली चाय", "kadak vali chai"),
    ("કડક ચા", "kadak chai"),
])
def test_normalize(raw, expected):
    assert normalize(raw) == expected


def test_size_and_price_extraction():
    assert size_tokens("kadak 500g") == {"500g"}
    assert price_point("das rupaye wala bhujia") == 10
    assert price_point("10 wala bhujia") == 10
    assert price_point("kadak chai") is None


# ---------------------------------------------------------------- matcher

@pytest.fixture
def matcher(repo):
    return ProductMatcher(repo.products(), history=repo.purchased_skus)


@pytest.mark.parametrize("mention,sku", [
    ("suraj premium kadak aadha kilo", "TEA-PRM-500"),
    ("nimbus marie sau gram", "BIS-MAR-100"),
    ("chatpata 10 wala bhujia", "NMK-BHJ-40"),
    ("safedi powder ek kilo", "DET-PWD-1000"),
    ("sarson tel paanch litre", "OIL-MST-5000"),
    ("khet atta das kilo", "STP-ATA-10000"),
])
def test_clear_mentions_are_confident(matcher, mention, sku):
    top, second = matcher.search(mention, "R-030", k=2)
    assert top.sku == sku
    assert top.score >= 0.85 and top.score - second.score > 0.06


@pytest.mark.parametrize("mention", ["suraj chai", "10 wala bhujia", "marie", "laal mirch",
                                     "kadak paanch sau gram"])
def test_ambiguous_mentions_have_small_margin(matcher, mention):
    top, second = matcher.search(mention, "R-030", k=2)
    assert top.score - second.score <= 0.06


def test_learned_alias_is_per_retailer(matcher):
    matcher.add_learned("mera wala chai", "TEA-PRM-500", "R-014")
    (hit,) = matcher.search("Mera wala chai", "R-014")
    assert (hit.sku, hit.score, hit.method) == ("TEA-PRM-500", 1.0, "alias")
    assert matcher.search("mera wala chai", "R-001")[0].method == "fused"


def test_single_methods_and_unknown_method(matcher):
    for method in ("bm25", "fuzzy"):
        assert matcher.search("nimbus marie sau gram", method=method)[0].sku == "BIS-MAR-100"
    with pytest.raises(ValueError):
        matcher.search("marie", method="embedding")   # no encoder configured


class HashEncoder:
    """Deterministic stand-in for sentence-transformers: bag of hashed character trigrams."""

    def encode(self, texts):
        out = np.zeros((len(texts), 256), dtype=np.float32)
        for i, t in enumerate(texts):
            t = t.split(": ", 1)[-1]
            for j in range(len(t) - 2):
                out[i, hash(t[j:j + 3]) % 256] += 1
        return out


def test_embedding_retriever_plugs_in(repo):
    m = ProductMatcher(repo.products(), encoder=HashEncoder())
    assert m.search("nimbus marie sau gram", method="embedding")[0].sku.startswith("BIS-MAR")
    assert m.search("nimbus marie sau gram")[0].sku == "BIS-MAR-100"


def test_fusion_helpers():
    assert rrf({"a": ["x", "y"], "b": ["y", "x"]})[0][1] == pytest.approx(1 / 61 + 1 / 62)
    ranked = weighted({"fuzzy": {"x": 1.0, "y": 0.5}, "bm25": {"y": 1.0}})
    assert ranked == [("y", pytest.approx(0.7)), ("x", pytest.approx(0.6))]


# ---------------------------------------------------------------- documents

def test_document_search_finds_the_right_circular():
    index = DocumentIndex(DATA / "circulars")
    hit = index.search("marie scheme kitna free")[0]
    assert hit["file"] == "circular_tea_biscuits.pdf" and "Marie" in hit["text"]
    assert index.search("delivery sunday")[0]["file"] == "circular_detergent_policy.pdf"


# ---------------------------------------------------------------- LLM client

def fake_completion(replies):
    calls = []

    def completion(**kwargs):
        calls.append(kwargs)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))],
                               usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5))
    completion.calls = calls
    return completion


def test_parse_json_variants():
    assert parse_json('{"a": 1}') == {"a": 1}
    assert parse_json('```json\n{"a": 2}\n```') == {"a": 2}
    assert parse_json('Sure! {"a": 3} hope that helps') == {"a": 3}


def test_valid_reply_is_parsed_and_counted():
    fake = fake_completion(['{"intent": "question", "question": "Any scheme on Marie?"}'])
    client = LLMClient(models=["m1"], completion=fake)
    result = client.complete_json("sys", "user", UnderstandResult)
    assert result.intent == "question"
    assert client.usage["calls"] == 1 and fake.calls[0]["response_format"]["type"] == "json_object"


def test_invalid_reply_gets_one_repair_round():
    fake = fake_completion(['{"unsure": false}', '{"sku": "BIS-MAR-100", "unsure": false}'])
    result = LLMClient(models=["m1"], completion=fake).complete_json("s", "u", ChooserResult)
    assert result.sku == "BIS-MAR-100"
    assert "invalid" in fake.calls[1]["messages"][-1]["content"]


def test_api_error_falls_back_to_next_model():
    fake = fake_completion([RuntimeError("429 rate limit"), '{"unsure": true, "reason": "size"}'])
    client = LLMClient(models=["groq/a", "gemini/b"], completion=fake)
    assert client.complete_json("s", "u", ChooserResult).unsure
    assert [c["model"] for c in fake.calls] == ["groq/a", "gemini/b"]
    assert client.usage["fallbacks"] == 1


class RateLimitError(Exception):
    status_code = 429


def test_rate_limit_wait_reads_the_hint():
    assert rate_limit_wait(RateLimitError("Please try again in 1.65s.")) == pytest.approx(2.15)
    assert rate_limit_wait(RateLimitError("try again in 7m12s")) == pytest.approx(432.5)
    assert rate_limit_wait(RateLimitError("slow down")) == 5.0
    assert rate_limit_wait(RuntimeError("500 server error")) is None


def test_rate_limit_waits_and_retries_same_model():
    waits = []
    fake = fake_completion([RateLimitError("try again in 0.5s"), '{"unsure": true, "reason": "x"}'])
    client = LLMClient(models=["groq/a", "groq/b"], completion=fake, sleep=waits.append)
    assert client.complete_json("s", "u", ChooserResult).unsure
    assert [c["model"] for c in fake.calls] == ["groq/a", "groq/a"]
    assert waits == [1.0] and client.usage["fallbacks"] == 0


def test_rate_limit_retries_are_bounded_then_fall_back():
    fake = fake_completion([RateLimitError("x")] * 3 + ['{"unsure": true, "reason": "y"}'])
    client = LLMClient(models=["a", "b"], completion=fake, rate_limit_retries=2,
                       sleep=lambda s: None)
    assert client.complete_json("s", "u", ChooserResult).unsure
    assert [c["model"] for c in fake.calls] == ["a", "a", "a", "b"]


def test_daily_limit_falls_back_without_waiting():
    waits = []
    fake = fake_completion([RateLimitError("Limit 200000 ... try again in 7m12s"),
                            '{"unsure": true, "reason": "z"}'])
    client = LLMClient(models=["a", "b"], completion=fake, sleep=waits.append)
    assert client.complete_json("s", "u", ChooserResult).unsure
    assert waits == [] and [c["model"] for c in fake.calls] == ["a", "b"]


def test_all_models_failing_raises():
    fake = fake_completion([RuntimeError("down"), "not json", "still not json"])
    with pytest.raises(LLMError):
        LLMClient(models=["a", "b"], completion=fake).complete_json("s", "u", ChooserResult)


def test_prompt_templates_render():
    system, user = render("understand", message="do peti marie", context="")
    assert '"intent"' in system and user == "Message: do peti marie"
    system, user = render("reply", language_name="Gujarati", purpose="p", facts="f")
    assert "Gujarati" in system and "Purpose: p" in user


@pytest.mark.parametrize("spoken, price", [
    ("Marie ke dus rupaye wale Nimbus", 10), ("bhujia 10 wale", 10), ("pachaas wali", 50),
    ("das vadu", 10), ("bees rupees wala", 20), ("suraj chai", None)])
def test_price_point_inflections(spoken, price):
    assert price_point(normalize(spoken)) == price


def test_price_point_lifts_the_matching_pack(matcher):
    top = matcher.search("Marie ke dus rupaye wale Nimbus", k=3)
    assert top[0].sku == "BIS-MAR-100"


def test_chooser_prompt_shows_other_items():
    system, user = render("chooser", mention="mirch 100 gram", candidates="- A\n- B",
                          others="Masala Mahal haldi 100 gram", history="none")
    assert "Other items in the same message: Masala Mahal haldi 100 gram" in user
    assert "MRP" in system


@pytest.mark.parametrize("text, expected", [
    ("ચમક લિક્વિડ ૫૦૦ એમએલ", "chamak likvid 500ml"),           # Gujarati digits kept
    ("સૂરજ મસાલા ચા અડધો કિલો", "suraj masala chai 500g"),      # Gujarati "half"
    ("स्वर्ण पंद्रह लीटर", "svarn 15l")])
def test_indic_digits_and_number_words(text, expected):
    assert normalize(text) == expected


@pytest.mark.parametrize("word, unit", [("પેટી", "case"), ("पेटी", "case"), ("ડઝન", "dozen"),
                                        ("दर्जन", "dozen"), ("લડી", "strip"), ("नग", "unit"),
                                        ("पेटें", "case"), ("pati", "case")])
def test_units_in_indic_script(word, unit):
    from bolorder.rules.units import canonical_unit

    assert canonical_unit(word, str(DATA / "units.csv")) == unit


def test_question_search_uses_the_original_words_too():
    from bolorder import tools
    from bolorder.tools import Services

    svc = Services(repo=None, matcher=None, llm=None, messenger=None,
                   docs=DocumentIndex(DATA / "circulars"))
    english_only = tools.search_documents(svc, "Is there any offer on Haldi soap?", 3)
    assert not any("3% discount" in h["text"] and "sabun" in h["text"] for h in english_only)
    both = tools.search_documents_multi(
        svc, ["Haldi sabun par koi offer chhe?", "Is there any offer on Haldi soap?"], 3)
    assert "Saare sabun" in both[0]["text"]


def test_offers_for_uses_the_scheme_table_and_the_shop_tier(repo):
    from bolorder import tools
    from bolorder.tools import Services
    from tests.fakes import TODAY

    svc = Services(repo=repo, matcher=ProductMatcher(repo.products()), llm=None,
                   messenger=None, today=lambda: TODAY)
    soap = tools.offers_for(svc, "Haldi sabun par koi offer chhe?", "R-007")      # tier B
    assert any("Kesar Glow Haldi" in f and "3% off (SCH-02" in f for f in soap)
    tea_c = tools.offers_for(svc, "Suraj premium kadak aadha kilo pe scheme?", "R-024")  # C
    assert "tier C" in tea_c[0]
    assert any("Premium Dust 500g" in f and "no active scheme" in f for f in tea_c)
    tea_a = tools.offers_for(svc, "Suraj premium kadak aadha kilo pe scheme?", "R-001")  # A
    assert any("Premium Dust 500g" in f and "buy 10 get 1 free" in f for f in tea_a)


@pytest.mark.parametrize("text, expected", [
    ("एक लीटर", "1l"),                       # short words lose the inherent "a" too
    ("पांच किलो", "5kg"),                    # anusvara before a consonant is "n"
    ("सिंगतेल", "singatel"),
    ("तिलक सनफ्लावर ऑयल", "tilak sanaphlavar oyal")])   # candra o (ऑ) is a vowel
def test_devanagari_transliteration_fixes(text, expected):
    assert normalize(text) == expected


@pytest.mark.parametrize("a, b", [
    ("nimbas glukoz", "nimbus glucoz"), ("sanaphlavar oyal", "sunflower oil"),
    ("krispo chokalet", "crispo chocolate"), ("kichan king", "kitchen king"),
    ("likvid", "liquid"), ("phresh suji", "fresh sooji")])
def test_phonetic_key_merges_spellings(a, b):
    from bolorder.matching.normalize import phonetic

    assert phonetic(a) == phonetic(b)


def test_phonetic_key_keeps_sizes_exact():
    from bolorder.matching.normalize import phonetic

    assert phonetic("crispo jeera 400g") == "krsp jr 400g"


@pytest.mark.parametrize("mention, sku", [
    ("तिलक सनफ्लावर ऑयल पाँच लीटर", "OIL-SUN-5000"),
    ("क्रिस्पो जीरा बिस्किट 400 ग्राम", "BIS-JRA-400"),
    ("चमक लिक्विड एक लीटर", "DET-CLQ-1000")])
def test_devanagari_mentions_find_the_product(matcher, mention, sku):
    assert matcher.search(mention, k=3)[0].sku == sku


def test_sound_alike_path_can_be_switched_off(repo):
    plain = ProductMatcher(repo.products(), use_phonetic=False)
    top = plain.search("तिलक सनफ्लावर ऑयल पाँच लीटर", k=1)[0]
    assert top.sku != "OIL-SUN-5000" or top.score < 0.85   # weak or wrong without it


def test_ties_are_broken_by_sku_not_hash_order():
    from bolorder.matching.fuse import weighted

    ranked = weighted({"fuzzy": {"B": 0.5, "A": 0.5}, "bm25": {"A": 0.5, "B": 0.5}})
    assert [s for s, _ in ranked] == ["A", "B"]
