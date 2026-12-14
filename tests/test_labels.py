import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from bolorder.labels import TARGET_COUNTS, VoiceNoteLabel, validate_dir

EXAMPLES = Path(__file__).resolve().parents[1] / "eval" / "label_examples"


def example(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def test_spec_examples_are_valid():
    labels, problems = validate_dir(EXAMPLES)
    assert problems == []
    assert {label.expected.action for label in labels} == {"clarify", "confirm"}


def test_plan_totals_sixty_notes():
    assert sum(TARGET_COUNTS.values()) == 60


def test_confirm_without_lines_is_rejected():
    data = example("vn_018.json")
    data["expected"]["lines"] = []
    with pytest.raises(ValidationError):
        VoiceNoteLabel.model_validate(data)


def test_clarify_needs_reason_and_two_candidates():
    data = example("vn_017.json")
    data["expected"]["candidate_skus"] = ["TEA-PRM-250"]
    with pytest.raises(ValidationError):
        VoiceNoteLabel.model_validate(data)
    data["expected"]["clarify_reason"] = None
    with pytest.raises(ValidationError):
        VoiceNoteLabel.model_validate(data)


def test_bad_note_id_is_rejected():
    data = example("vn_017.json")
    data["note_id"] = "note17"
    with pytest.raises(ValidationError):
        VoiceNoteLabel.model_validate(data)


def test_file_name_must_match_note_id(tmp_path):
    (tmp_path / "vn_099.json").write_text(json.dumps(example("vn_017.json")), encoding="utf-8")
    _, problems = validate_dir(tmp_path)
    assert any("does not match" in p for p in problems)
