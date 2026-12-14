"""End-to-end outcomes: run each labelled note through the real flow up to its first
decision point (read-back, clarification, owner approval or answer) and compare.

    LLM_CACHE_DIR=eval/cache/llm python eval/run_e2e.py --split dev --sweep 0.80,0.85,0.90
    python eval/run_e2e.py --split test --text stt:groq_whisper

--text reference uses your typed transcripts (isolates everything after speech-to-text);
--text stt:<engine> uses cached transcripts from run_stt.py (real conditions).
Writes results/e2e_<split>.json with every note and the metrics per threshold.
"""

from __future__ import annotations

import argparse
import os
import time

from common import CACHE, RESULTS, fmt, fresh_repo, load_labels, read_json, write_json

from bolorder.conversation import Conversation
from bolorder.evaluation import (
    NoteResult,
    check_answer,
    expected_units,
    observed_action,
    observed_lines,
    summarize,
)
from bolorder.llm.client import LLMClient
from bolorder.matching import ProductMatcher
from bolorder.matching.docs import DocumentIndex
from bolorder.messaging import RecordingMessenger
from bolorder.tools import Services


def run_notes(labels, transcripts: dict[str, str], llm, data_root) -> list[NoteResult]:
    repo = fresh_repo(str(data_root))
    svc = Services(repo=repo, matcher=ProductMatcher(repo.products(),
                                                     history=repo.purchased_skus),
                   llm=llm, messenger=RecordingMessenger(),
                   docs=DocumentIndex(data_root / "circulars"), owner_chat_id="OWNER",
                   units_csv=str(data_root / "units.csv"))
    conv = Conversation(svc)
    out = []
    for lab in labels:
        calls_before = getattr(llm, "usage", {}).get("calls", 0)
        t0 = time.perf_counter()
        sent_before = len(svc.messenger.sent)
        state = conv.handle_message(lab.retailer_id, text=transcripts[lab.note_id])
        new = [m for m in svc.messenger.sent[sent_before:] if m.chat_id == lab.retailer_id]
        reply = new[-1].text if new else ""
        exp = lab.expected
        answer_ok = check_answer(reply, exp.answer_must, exp.answer_must_not) \
            if (exp.answer_must or exp.answer_must_not) else None
        out.append(NoteResult(
            note_id=lab.note_id, category=lab.category,
            expected_action=lab.expected.action, observed_action=observed_action(state),
            expected_lines=expected_units(lab, repo), observed_lines=observed_lines(state),
            seconds=time.perf_counter() - t0,
            llm_calls=getattr(llm, "usage", {}).get("calls", 0) - calls_before,
            reply=reply, answer_ok=answer_ok))
        repo.set_thread(lab.retailer_id, "")   # each note starts a fresh conversation
    return out


def main() -> None:
    from common import ROOT

    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default="eval/labels")
    ap.add_argument("--split", default="test")
    ap.add_argument("--text", default="reference", help="reference | stt:<engine>")
    ap.add_argument("--sweep", default="", help="comma-separated MATCH_MIN_SCORE values")
    args = ap.parse_args()

    labels = load_labels(args.labels, args.split)
    if args.text == "reference":
        transcripts = {lab.note_id: lab.reference_transcript for lab in labels}
    else:
        cache = read_json(CACHE / f"stt_{args.text.split(':', 1)[1]}.json")
        transcripts = {k: v["text"] for k, v in cache.items()}
        labels = [lab for lab in labels if lab.note_id in transcripts]

    thresholds = [t for t in args.sweep.split(",") if t] or [os.getenv("MATCH_MIN_SCORE", "")]
    llm = LLMClient()
    report = {"split": args.split, "text": args.text, "runs": []}
    for th in thresholds:
        if th:
            os.environ["MATCH_MIN_SCORE"] = th
        results = run_notes(labels, transcripts, llm, ROOT / "data")
        metrics = summarize(results).as_dict()
        report["runs"].append({"match_min_score": th or "default", "metrics": metrics,
                               "notes": [r.__dict__ for r in results]})
        print(f"threshold {th or 'default'}: action {fmt(metrics['action_accuracy'])}, "
              f"exact {fmt(metrics['exact_order_match'])}, "
              f"false-confirm {fmt(metrics['false_confirm_rate'])}, "
              f"unnecessary clarification {fmt(metrics['unnecessary_clarification_rate'])}")
    report["llm_usage"] = llm.usage
    write_json(RESULTS / f"e2e_{args.split}.json", report)
    print(f"LLM usage: {llm.usage}")


if __name__ == "__main__":
    main()
