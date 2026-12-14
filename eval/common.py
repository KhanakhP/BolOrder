"""Shared helpers for the evaluation scripts."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bolorder.labels import VoiceNoteLabel, validate_dir  # noqa: E402

RESULTS = ROOT / "results"
CACHE = ROOT / "eval" / "cache"


def load_labels(label_dir: str, split: str = "all") -> list[VoiceNoteLabel]:
    labels, problems = validate_dir(label_dir)
    if problems:
        raise SystemExit("fix label problems first:\n" + "\n".join(problems))
    return [lab for lab in labels if split == "all" or lab.split == split]


def fresh_repo(data_dir: str = str(ROOT / "data")):
    """A throwaway database loaded from the CSVs, so evaluation never touches real orders."""
    from bolorder.db import Repo

    path = Path(tempfile.mkdtemp()) / "eval.db"
    repo = Repo(f"sqlite:///{path}")
    repo.load_csv_dir(data_dir)
    return repo


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def fmt(x, pct: bool = True) -> str:
    if x is None:
        return "-"
    return f"{100 * x:.1f}%" if pct else f"{x:.2f}"
