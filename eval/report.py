"""Collect results/*.json into results/eval_<date>.md (the dashboard shows the latest)."""

from __future__ import annotations

from datetime import date

from common import RESULTS, fmt, read_json


def build() -> str:
    parts = [f"# BolOrder evaluation, {date.today().isoformat()}"]

    stt = read_json(RESULTS / "stt_results.json")
    if stt:
        langs = sorted({lang for r in stt.values() for lang in r["wer"]})
        parts += ["## Speech-to-text (word error rate)", "",
                  "| Engine | " + " | ".join(langs) + " | Median s per note |",
                  "|---" * (len(langs) + 2) + "|"]
        for name, r in stt.items():
            cells = " | ".join(fmt(r["wer"].get(lang)) for lang in langs)
            parts.append(f"| {name} | {cells} | {r['median_seconds']:.1f} |")

    match = read_json(RESULTS / "matching_results.json")
    if match:
        parts += ["", "## Product matching", "", "| Method | Top-1 | Top-5 |", "|---|---|---|"]
        for m, r in match.items():
            parts.append(f"| {m} | {fmt(r['top1'])} | {fmt(r['top5'])} |")

    for split in ("dev", "test", "all"):
        e2e = read_json(RESULTS / f"e2e_{split}.json")
        if not e2e:
            continue
        parts += ["", f"## End to end ({split} split, {e2e['text']} text)", "",
                  "| Min match score | Action acc. | Exact order | False-confirm "
                  "| Unnecessary clarification | Median s |", "|---|---|---|---|---|---|"]
        for run in e2e["runs"]:
            m = run["metrics"]
            parts.append(
                f"| {run['match_min_score']} | {fmt(m['action_accuracy'])} "
                f"| {fmt(m['exact_order_match'])} | {fmt(m['false_confirm_rate'])} "
                f"| {fmt(m['unnecessary_clarification_rate'])} "
                f"| {fmt(m['median_seconds'], pct=False)} |")
        usage = e2e.get("llm_usage", {})
        if usage:
            parts.append(f"\nLLM calls {usage.get('calls', 0)} (cached {usage.get('cached', 0)}),"
                         f" tokens in {usage.get('prompt_tokens', 0)}, "
                         f"out {usage.get('completion_tokens', 0)}.")
    return "\n".join(parts) + "\n"


def main() -> None:
    out = RESULTS / f"eval_{date.today().isoformat()}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
