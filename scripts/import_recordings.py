"""Turn a folder of recorded voice notes into evaluation labels.

Name each recording after the scripted message it reads: vn_101.ogg, vn_102.m4a, ... (any
format ffmpeg reads: .ogg .opus .m4a .mp3 .wav .aac). For each one this script
  1. converts the audio to eval/audio/<note_id>.ogg (Opus, mono), the format Telegram sends;
  2. copies eval/scripted/<note_id>.json to eval/labels/<note_id>.json with speaker, noise
     and audio filled in (and the transcript replaced if you list what was actually said).

    python scripts/import_recordings.py ~/recordings --speaker S1 --noise shop
    python scripts/import_recordings.py ~/recordings_s2 --speaker S2 --noise quiet \
        --id-offset 100 --said said_s2.csv
          # a second speaker reading the same script: vn_101 is saved as vn_201, and so on;
          # said_s2.csv (optional) lists note_id,what was actually said (script ids: vn_101)

Then: python eval/validate_labels.py eval/labels
Recordings of real people stay private: eval/audio/ is in .gitignore. Ask each speaker first.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bolorder.audio import to_ogg_opus  # noqa: E402

AUDIO_EXT = {".ogg", ".opus", ".oga", ".m4a", ".mp3", ".wav", ".aac", ".mp4", ".webm"}
NOISE = ("quiet", "shop", "street", "tv", "other")


def read_said(path: str | None) -> dict[str, str]:
    if not path:
        return {}
    with open(path, encoding="utf-8") as f:
        return {row[0].strip(): row[1].strip() for row in csv.reader(f) if len(row) >= 2}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", help="folder with vn_101.ogg, vn_102.m4a, ...")
    ap.add_argument("--speaker", required=True, help="anonymous id, e.g. S1 (no real names)")
    ap.add_argument("--noise", required=True, choices=NOISE)
    ap.add_argument("--said", help="CSV of note_id,actual words when they differ from the script")
    ap.add_argument("--scripted", default=str(ROOT / "eval" / "scripted"))
    ap.add_argument("--labels", default=str(ROOT / "eval" / "labels"))
    ap.add_argument("--audio", default=str(ROOT / "eval" / "audio"))
    ap.add_argument("--id-offset", type=int, default=0,
                    help="add this to each note number, for another speaker (vn_101 -> vn_201)")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    said = read_said(args.said)
    labels_dir, audio_dir = Path(args.labels), Path(args.audio)
    labels_dir.mkdir(parents=True, exist_ok=True)
    audio_dir.mkdir(parents=True, exist_ok=True)
    done, skipped = 0, []
    for rec in sorted(Path(args.folder).iterdir()):
        if rec.suffix.lower() not in AUDIO_EXT:
            continue
        note_id = rec.stem
        script = Path(args.scripted) / f"{note_id}.json"
        if not script.exists():
            skipped.append(f"{rec.name}: no {script.name} in {args.scripted}")
            continue
        new_id = f"vn_{int(note_id[3:]) + args.id_offset:03d}" if args.id_offset else note_id
        if len(new_id) != 6:
            skipped.append(f"{rec.name}: {new_id} is not a vn_ plus 3 digits id")
            continue
        out_label = labels_dir / f"{new_id}.json"
        if out_label.exists() and not args.overwrite:
            skipped.append(f"{rec.name}: {out_label} exists (use --overwrite)")
            continue
        out_audio = audio_dir / f"{new_id}.ogg"
        to_ogg_opus(rec, out_audio)
        label = json.loads(script.read_text(encoding="utf-8"))
        label.update(note_id=new_id, speaker=args.speaker, noise=args.noise,
                     audio=f"audio/{new_id}.ogg")
        if note_id in said:
            label["reference_transcript"] = said[note_id]
        out_label.write_text(json.dumps(label, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        done += 1
    print(f"imported {done} recordings into {labels_dir}")
    for s in skipped:
        print(f"skipped {s}")
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
