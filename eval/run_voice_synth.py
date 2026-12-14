"""Synthetic voice test: Hindi order messages spoken by Kokoro TTS, transcribed by each STT
engine, then run through the full flow. Checks the whole voice path end to end.

This is NOT a substitute for the 60 real voice notes: a TTS voice is clean, steady and has
no shop noise, so speech-to-text scores here are optimistic. Kokoro has no Gujarati voice.

    python eval/run_voice_synth.py --engines indicconformer,groq_whisper

Texts: eval/voice_synth_texts.json (note_id -> Devanagari text); expected outcomes come from
the matching label in eval/scripted/. Audio and transcripts are cached in eval/cache/synth/.
Writes results/voice_synth.json.
"""

from __future__ import annotations

import argparse
import json
import statistics

from common import CACHE, RESULTS, ROOT, fmt, load_labels, read_json, write_json
from run_e2e import run_notes

from bolorder.audio import duration_s, to_wav16k
from bolorder.evaluation import summarize, wer
from bolorder.llm.client import LLMClient
from bolorder.stt import get_engine

SYNTH = CACHE / "synth"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines", default="indicconformer,groq_whisper")
    ap.add_argument("--labels", default="eval/scripted")
    ap.add_argument("--texts", default="eval/voice_synth_texts.json")
    args = ap.parse_args()

    texts = json.loads((ROOT / args.texts).read_text(encoding="utf-8"))
    labels = [lab.model_copy(update={"reference_transcript": texts[lab.note_id]})
              for lab in load_labels(args.labels) if lab.note_id in texts]

    from bolorder.tts.kokoro import KokoroTTS

    tts = KokoroTTS()
    wavs = {}
    for lab in labels:
        ogg = SYNTH / "audio" / f"{lab.note_id}.ogg"
        if not ogg.exists():
            ogg.parent.mkdir(parents=True, exist_ok=True)
            tts.speak(lab.reference_transcript, "hi", str(ogg))
        wavs[lab.note_id] = to_wav16k(str(ogg))
    print(f"{len(labels)} notes, {sum(duration_s(w) for w in wavs.values()):.0f} s of audio")

    llm = LLMClient()
    report = {"notes": len(labels), "engines": {}}
    for name in args.engines.split(","):
        engine = get_engine(name)
        cache_path = SYNTH / f"stt_{name}.json"
        cache = read_json(cache_path)
        for lab in labels:
            if lab.note_id not in cache:
                t = engine.transcribe(wavs[lab.note_id], "hi")
                cache[lab.note_id] = {"text": t.text, "seconds": t.seconds}
                write_json(cache_path, cache)
        transcripts = {lab.note_id: cache[lab.note_id]["text"] for lab in labels}
        wers = {lab.note_id: wer(lab.reference_transcript, transcripts[lab.note_id])
                for lab in labels}
        results = run_notes(labels, transcripts, llm, ROOT / "data")
        m = summarize(results).as_dict()
        report["engines"][name] = {
            "mean_wer": statistics.mean(wers.values()),
            "median_stt_seconds": statistics.median(cache[n]["seconds"] for n in transcripts),
            "metrics": m,
            "notes": [{**r.__dict__, "transcript": transcripts[r.note_id],
                       "wer": wers[r.note_id]} for r in results],
        }
        print(f"{name}: WER {fmt(report['engines'][name]['mean_wer'])}, "
              f"action {fmt(m['action_accuracy'])}, exact {fmt(m['exact_order_match'])}, "
              f"false-confirm {fmt(m['false_confirm_rate'])}")
    report["llm_usage"] = llm.usage
    write_json(RESULTS / "voice_synth.json", report)


if __name__ == "__main__":
    main()
