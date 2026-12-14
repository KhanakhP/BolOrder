"""Real local models: Kokoro TTS -> IndicConformer STT -> matching, and e5 embeddings.

Skipped unless RUN_MODEL_TESTS=1 and the models are downloaded
(python scripts/download_models.py). Slow on CPU: about a minute.
"""

import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    os.getenv("RUN_MODEL_TESTS") != "1" or not (ROOT / "models" / "kokoro-v1.0.onnx").exists(),
    reason="set RUN_MODEL_TESTS=1 after downloading models")


def test_hindi_voice_round_trip(tmp_path, repo, monkeypatch):
    monkeypatch.setenv("KOKORO_MODEL", str(ROOT / "models" / "kokoro-v1.0.onnx"))
    monkeypatch.setenv("KOKORO_VOICES", str(ROOT / "models" / "voices-v1.0.bin"))
    monkeypatch.setenv("INDIC_ASR_MODEL_DIR", str(ROOT / "models" / "indic-conformer"))
    from bolorder.audio import duration_s, to_wav16k
    from bolorder.evaluation import wer
    from bolorder.matching import ProductMatcher
    from bolorder.stt.indicconformer import IndicConformerSTT
    from bolorder.tts.kokoro import KokoroTTS

    sentence = "दो पेटी सूरज प्रीमियम कड़क आधा किलो भेज देना"
    ogg = KokoroTTS().speak(sentence, "hi", str(tmp_path / "note.ogg"))
    wav = to_wav16k(ogg, tmp_path / "note.wav")
    assert duration_s(wav) > 1.0

    t = IndicConformerSTT().transcribe(wav, "hi")
    print(f"\nKokoro -> IndicConformer: {t.text!r} in {t.seconds:.1f}s, "
          f"WER {wer(sentence, t.text):.2f}")
    assert t.text
    assert wer(sentence, t.text) < 0.6

    top = ProductMatcher(repo.products()).search(t.text.replace("दो पेटी", ""), k=3)
    print("matches:", [(c.sku, c.score) for c in top])
    assert top[0].sku.startswith("TEA-")


def test_e5_embeddings_rank_the_right_product(repo):
    from bolorder.matching import ProductMatcher
    from bolorder.matching.embed import load_encoder

    m = ProductMatcher(repo.products(), encoder=load_encoder())
    assert m.search("nimbus marie biscuit sau gram", method="embedding", k=5)[0].sku \
        .startswith("BIS-MAR")
    assert m.search("nimbus marie sau gram")[0].sku == "BIS-MAR-100"
