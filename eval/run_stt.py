"""WER per language for each STT engine, plus median seconds per note.

    python eval/run_stt.py --engines groq_whisper,sarvam,indicconformer

Audio paths in labels are relative to eval/ (e.g. audio/vn_017.ogg). Transcripts are
cached in eval/cache/stt_<engine>.json, so rerunning only transcribes new notes.
Writes results/stt_results.json.
"""

from __future__ import annotations

import argparse
import statistics
from collections import defaultdict

from common import CACHE, RESULTS, ROOT, fmt, load_labels, read_json, write_json

from bolorder.audio import to_wav16k
from bolorder.evaluation import wer
from bolorder.stt import get_engine


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default="eval/labels")
    ap.add_argument("--engines", default="groq_whisper,sarvam,indicconformer")
    ap.add_argument("--split", default="all")
    args = ap.parse_args()
    labels = [lab for lab in load_labels(args.labels, args.split)
              if (ROOT / "eval" / lab.audio).exists()]
    if not labels:
        raise SystemExit("no labelled notes with audio files found")

    results = {}
    for name in args.engines.split(","):
        engine = get_engine(name)
        cache_path = CACHE / f"stt_{name}.json"
        cache = read_json(cache_path)
        for lab in labels:
            if lab.note_id not in cache:
                wav = to_wav16k(ROOT / "eval" / lab.audio)
                t = engine.transcribe(wav, lab.language)
                cache[lab.note_id] = {"text": t.text, "seconds": t.seconds}
                write_json(cache_path, cache)
        by_lang = defaultdict(list)
        for lab in labels:
            by_lang[lab.language].append(wer(lab.reference_transcript,
                                             cache[lab.note_id]["text"]))
        results[name] = {
            "wer": {lang: statistics.mean(v) for lang, v in by_lang.items()},
            "median_seconds": statistics.median(cache[lab.note_id]["seconds"] for lab in labels),
            "notes": len(labels),
        }

    write_json(RESULTS / "stt_results.json", results)
    langs = sorted({lang for r in results.values() for lang in r["wer"]})
    print("| Engine | " + " | ".join(f"WER {lang}" for lang in langs) + " | Median s |")
    print("|---" * (len(langs) + 2) + "|")
    for name, r in results.items():
        cells = " | ".join(fmt(r["wer"].get(lang)) for lang in langs)
        print(f"| {name} | {cells} | {r['median_seconds']:.1f} |")


if __name__ == "__main__":
    main()
