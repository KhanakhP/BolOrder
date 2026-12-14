"""Matcher-only benchmark: is the right product found, and is the matcher sure only when it
should be? No LLM calls.

Two sets:
- eval/matching_indic.json: Devanagari and Gujarati mentions (English product words spelled
  phonetically), half held out;
- the typed scripted notes, using the product mentions the LLM already extracted (read from
  the LLM cache; notes without a cached reply are skipped). This guards against regressions
  on Latin-script Hinglish.

For each mention, the matcher's decision is one of:
  sure   - goes straight to the product without the LLM (alias, or score >= MATCH_MIN_SCORE
           and a margin above MATCH_MIN_MARGIN)
  choose - strong but close candidates: the LLM chooser picks
  ask    - weak: the bot asks the shop owner
Metrics: sure_correct (good), sure_wrong (dangerous), top1, in_top3 (the chooser or the
question can still find it), and for AMBIG items, how often the matcher is wrongly sure.

    python eval/run_matching_indic.py [--with-embeddings]
"""

from __future__ import annotations

import argparse
import json
import os

from common import ROOT, fresh_repo, load_labels, write_json

from bolorder.matching import ProductMatcher
from bolorder.rules.route import match_thresholds


def decide(cands, min_score: float, min_margin: float) -> str:
    if not cands:
        return "ask"
    top = cands[0]
    margin = top.score - cands[1].score if len(cands) > 1 else 1.0
    if top.method == "alias" or (top.score >= min_score and margin > min_margin):
        return "sure"
    return "choose" if top.score >= min_score else "ask"


def score_items(matcher, items, retailer_id="R-024") -> dict:
    mn, mg = match_thresholds()
    rows = []
    for mention, gold in items:
        cands = matcher.search(mention, retailer_id, k=5)
        d = decide(cands, mn, mg)
        top = cands[0].sku if cands else None
        rows.append({"mention": mention, "gold": gold, "decision": d, "top": top,
                     "score": cands[0].score if cands else 0.0,
                     "in_top3": gold in [c.sku for c in cands[:3]]})
    real = [r for r in rows if r["gold"] != "AMBIG"]
    ambig = [r for r in rows if r["gold"] == "AMBIG"]
    n = len(real) or 1
    return {
        "n": len(real), "n_ambig": len(ambig),
        "top1": sum(r["top"] == r["gold"] for r in real) / n,
        "in_top3": sum(r["in_top3"] for r in real) / n,
        "sure_correct": sum(r["decision"] == "sure" and r["top"] == r["gold"] for r in real) / n,
        "sure_wrong": sum(r["decision"] == "sure" and r["top"] != r["gold"] for r in real) / n,
        "ask": sum(r["decision"] == "ask" for r in real) / n,
        "ambig_wrongly_sure": (sum(r["decision"] == "sure" for r in ambig) / len(ambig))
        if ambig else None,
        "rows": rows,
    }


SIDE_QUESTION_RULE = (
    '\n- If they order and also ask something in the same message, use intent "order" (or\n'
    '  "reorder") and also put the question, in English, in "question". Never drop either part.')


def scripted_items() -> list[tuple[str, str]]:
    """(mention, gold sku) from typed scripted notes, using cached LLM understandings."""
    labels = load_labels(str(ROOT / "eval" / "scripted"))
    return _cached_mentions([(lab, lab.reference_transcript) for lab in labels])


def _cached_mentions(pairs) -> list[tuple[str, str]]:
    os.environ.setdefault("LLM_CACHE_DIR", str(ROOT / "eval" / "cache" / "llm"))
    os.environ.setdefault("GROQ_API_KEY", "cache-only")
    from bolorder.llm.client import LLMClient
    from bolorder.llm.schemas import UnderstandResult
    from bolorder.llm.templates import render

    llm = LLMClient(rate_limit_retries=0)
    items = []
    for lab, text in pairs:
        exp = lab.expected
        if str(getattr(exp.action, "value", exp.action)) != "confirm" or not exp.lines:
            continue
        system, user = render("understand", message=text, context="")
        u = None
        # the cache is keyed by prompt text: also try the wording before the 2026-12-10 rule
        for sys_text in (system, system.replace(SIDE_QUESTION_RULE, "")):
            try:
                u = llm.complete_json(sys_text, user, UnderstandResult)
                break
            except Exception:
                continue
        if u is None or len(u.lines) != len(exp.lines):
            continue      # not cached, or extraction differs and alignment would be a guess
        items += [(ln.mention, e.sku) for ln, e in zip(u.lines, exp.lines, strict=True)]
    return items


def voice_items() -> list[tuple[str, str]]:
    """(mention, gold) from the synthetic voice notes: IndicConformer transcripts, cached
    LLM understandings, gold from the scripted labels."""
    from common import read_json

    stt = read_json(ROOT / "eval" / "cache" / "synth" / "stt_indicconformer.json")
    labels = {lab.note_id: lab for lab in load_labels(str(ROOT / "eval" / "scripted"))}
    texts = {n: v["text"] for n, v in stt.items() if n in labels}
    return _cached_mentions([(labels[n], t) for n, t in texts.items()])


def fmt(m: dict) -> str:
    amb = "" if m["ambig_wrongly_sure"] is None else \
        f" | AMBIG wrongly sure {m['ambig_wrongly_sure']:.0%} of {m['n_ambig']}"
    return (f"n={m['n']}: top1 {m['top1']:.0%}, in top3 {m['in_top3']:.0%}, "
            f"sure+right {m['sure_correct']:.0%}, sure+WRONG {m['sure_wrong']:.0%}, "
            f"ask {m['ask']:.0%}{amb}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-embeddings", action="store_true")
    ap.add_argument("--no-phonetic", action="store_true")
    ap.add_argument("--out", default="results/matching_indic.json")
    args = ap.parse_args()

    repo = fresh_repo()
    encoder = None
    if args.with_embeddings:
        from bolorder.matching.embed import load_encoder
        encoder = load_encoder()
    matcher = ProductMatcher(repo.products(), history=repo.purchased_skus, encoder=encoder,
                             use_phonetic=not args.no_phonetic)

    data = json.loads((ROOT / "eval" / "matching_indic.json").read_text(encoding="utf-8"))
    items = data["items"]
    report = {"indic_dev": score_items(matcher, items[0::2]),
              "indic_test": score_items(matcher, items[1::2]),
              "scripted_latin": score_items(matcher, scripted_items()),
              "voice_hindi": score_items(matcher, voice_items())}
    for name, m in report.items():
        print(f"{name:15s} {fmt(m)}")
    write_json(ROOT / args.out, report)


if __name__ == "__main__":
    main()
