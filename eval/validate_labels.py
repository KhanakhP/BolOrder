"""Check voice-note labels and show recording progress. Usage: python eval/validate_labels.py DIR"""

from __future__ import annotations

import sys
from collections import Counter

from bolorder.labels import progress, validate_dir


def main(label_dir: str) -> int:
    labels, problems = validate_dir(label_dir)
    print(f"{len(labels)} valid labels in {label_dir}")
    for cat, (have, want) in progress(labels).items():
        print(f"  {cat:<15} {have:>2}/{want}")
    splits = Counter(label.split for label in labels)
    print(f"  split: dev {splits.get('dev', 0)}, test {splits.get('test', 0)} (target 40/20)")
    for p in problems:
        print(f"PROBLEM {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "eval/labels"))
