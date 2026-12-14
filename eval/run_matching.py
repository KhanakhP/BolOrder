"""Top-1 / top-5 product matching per retrieval method, using the `mention` you wrote for
each expected line in the labels (lines without a mention are skipped).

    python eval/run_matching.py [--embeddings]

Writes results/matching_results.json.
"""

from __future__ import annotations

import argparse

from common import RESULTS, fresh_repo, load_labels, write_json

from bolorder.evaluation import topk_hits
from bolorder.matching import ProductMatcher


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default="eval/labels")
    ap.add_argument("--split", default="all")
    ap.add_argument("--embeddings", action="store_true", help="load multilingual-e5-small")
    args = ap.parse_args()

    repo = fresh_repo()
    encoder = None
    if args.embeddings:
        from bolorder.matching.embed import load_encoder

        encoder = load_encoder()
    matcher = ProductMatcher(repo.products(), encoder=encoder, history=repo.purchased_skus)

    pairs = [(lab.retailer_id, ln.mention, ln.sku)
             for lab in load_labels(args.labels, args.split)
             for ln in lab.expected.lines if ln.mention]
    if not pairs:
        raise SystemExit("no expected lines with a 'mention' field in the labels")

    methods = ["bm25", "fuzzy"] + (["embedding"] if encoder is not None else []) + ["fused"]
    results = {}
    for method in methods:
        top1 = top5 = 0
        for rid, mention, gold in pairs:
            ranked = [c.sku for c in matcher.search(mention, rid, k=5, method=method,
                                                    use_learned=False)]
            top1 += topk_hits(ranked, gold, 1)
            top5 += topk_hits(ranked, gold, 5)
        results[method] = {"top1": top1 / len(pairs), "top5": top5 / len(pairs),
                           "mentions": len(pairs)}

    write_json(RESULTS / "matching_results.json", results)
    print("| Method | Top-1 | Top-5 |\n|---|---|---|")
    for m, r in results.items():
        print(f"| {m} | {100 * r['top1']:.1f}% | {100 * r['top5']:.1f}% |")


if __name__ == "__main__":
    main()
