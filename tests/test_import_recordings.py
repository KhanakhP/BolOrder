"""scripts/import_recordings.py turns recordings into valid labels."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from bolorder.labels import validate_dir

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("import_recordings",
                                              ROOT / "scripts" / "import_recordings.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


def tone(path: Path) -> Path:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=1", str(path)], check=True)
    return path


def test_recordings_become_valid_labels(tmp_path):
    rec = tmp_path / "rec"
    rec.mkdir()
    tone(rec / "vn_101.m4a")
    tone(rec / "vn_102.wav")
    tone(rec / "notes_to_self.mp3")  # no scripted message with that name: skipped
    said = tmp_path / "said.csv"
    said.write_text("vn_102,Bhaiya do peti Suraj Chai bhejna\n", encoding="utf-8")
    labels, audio = tmp_path / "labels", tmp_path / "audio"
    code = mod.main([str(rec), "--speaker", "S1", "--noise", "shop", "--said", str(said),
                     "--labels", str(labels), "--audio", str(audio)])
    assert code == 0
    assert sorted(p.name for p in audio.iterdir()) == ["vn_101.ogg", "vn_102.ogg"]
    one = json.loads((labels / "vn_102.json").read_text(encoding="utf-8"))
    assert one["speaker"] == "S1" and one["noise"] == "shop"
    assert one["audio"] == "audio/vn_102.ogg"
    assert one["reference_transcript"] == "Bhaiya do peti Suraj Chai bhejna"
    valid, problems = validate_dir(labels)
    assert len(valid) == 2 and not problems
    # a second run does not overwrite without --overwrite
    assert mod.main([str(rec), "--speaker", "S1", "--noise", "shop",
                     "--labels", str(labels), "--audio", str(audio)]) == 1


def test_second_speaker_gets_new_ids(tmp_path):
    rec = tmp_path / "s2"
    rec.mkdir()
    tone(rec / "vn_101.opus")
    labels, audio = tmp_path / "labels", tmp_path / "audio"
    assert mod.main([str(rec), "--speaker", "S2", "--noise", "tv", "--id-offset", "100",
                     "--labels", str(labels), "--audio", str(audio)]) == 0
    label = json.loads((labels / "vn_201.json").read_text(encoding="utf-8"))
    assert label["note_id"] == "vn_201" and label["audio"] == "audio/vn_201.ogg"
    assert (audio / "vn_201.ogg").exists()
    valid, problems = validate_dir(labels)
    assert len(valid) == 1 and not problems
