"""Write eval/RECORDING_SCRIPT.md: what each speaker says, one row per scripted note.

    python scripts/make_recording_script.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANG = {"hi": "Hindi", "gu": "Gujarati", "en": "English", "hi-en": "Hinglish",
        "gu-en": "Gujarati + English"}


def main() -> None:
    notes = [json.loads(p.read_text(encoding="utf-8"))
             for p in sorted((ROOT / "eval" / "scripted").glob("*.json"))]
    out = ["# Voice-note recording script", "",
           f"{len(notes)} messages. Save each recording with the file name in the first column",
           "(any format: `.ogg`, `.opus`, `.m4a`, `.mp3`, `.wav`). Say it the way a shop owner",
           "would; small changes are fine, but write down what was actually said if a quantity,",
           "product or size changes (`scripts/import_recordings.py --said` records that).", "",
           "| File | Language | Type | Say this |", "|---|---|---|---|"]
    for n in notes:
        text = n["reference_transcript"].replace("|", "/")
        out.append(f"| {n['note_id']} | {LANG.get(n['language'], n['language'])} | "
                   f"{n['category'].replace('_', ' ')} | {text} |")
    path = ROOT / "eval" / "RECORDING_SCRIPT.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"wrote {path} ({len(notes)} messages)")


if __name__ == "__main__":
    main()
