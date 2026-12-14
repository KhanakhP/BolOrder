"""Download local models for the full profile into models/ (about 1 GB in total).

    python scripts/download_models.py            # Kokoro TTS + IndicConformer STT + e5 embeddings
    python scripts/download_models.py --only kokoro
"""

from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path

KOKORO = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
                        "model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
                       "model-files-v1.0/voices-v1.0.bin",
}
INDIC_REPO = "atharva-again/indic-conformer-600m-quantized"
E5 = "intfloat/multilingual-e5-small"


def kokoro(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, url in KOKORO.items():
        dst = out / name
        if dst.exists():
            print(f"have {dst}")
            continue
        print(f"downloading {name} ...")
        urllib.request.urlretrieve(url, dst)


def indic(out: Path) -> None:
    from huggingface_hub import snapshot_download

    path = snapshot_download(INDIC_REPO, local_dir=out / "indic-conformer")
    print(f"IndicConformer in {path}  (set INDIC_ASR_MODEL_DIR={path})")


def e5(_: Path) -> None:
    from sentence_transformers import SentenceTransformer

    SentenceTransformer(E5, device="cpu")
    print(f"{E5} cached by sentence-transformers")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="models")
    ap.add_argument("--only", choices=["kokoro", "indic", "e5"])
    args = ap.parse_args()
    steps = {"kokoro": kokoro, "indic": indic, "e5": e5}
    for name, fn in steps.items():
        if args.only in (None, name):
            fn(Path(args.out))


if __name__ == "__main__":
    main()
