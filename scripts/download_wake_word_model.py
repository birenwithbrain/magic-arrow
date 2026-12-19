from __future__ import annotations

import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_NAME = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
MODEL_DIR = ROOT / "models" / "wake-word" / MODEL_NAME
ARCHIVE_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/"
    f"{MODEL_NAME}.tar.bz2"
)


def main() -> int:
    MODEL_DIR.parent.mkdir(parents=True, exist_ok=True)
    archive = MODEL_DIR.parent / f"{MODEL_NAME}.tar.bz2"

    if not MODEL_DIR.exists():
        print("Downloading the English INT8 wake-word model (~19 MB)...")
        urllib.request.urlretrieve(ARCHIVE_URL, archive)
        print("Extracting model...")
        with tarfile.open(archive, "r:bz2") as bundle:
            bundle.extractall(MODEL_DIR.parent)
        archive.unlink(missing_ok=True)

    raw_keywords = MODEL_DIR / "keywords_raw.txt"
    wake_words = ["ARROW", "ALEXA", "HELLO", "WAKE UP"]
    raw_keywords.write_text("\n".join(wake_words) + "\n", encoding="utf-8")
    output_keywords = MODEL_DIR / "keywords.txt"

    cli = shutil.which("sherpa-onnx-cli")
    if not cli:
        print("Could not find sherpa-onnx-cli. Install requirements.txt first.")
        return 1

    command = [
        cli, "text2token",
        "--tokens", str(MODEL_DIR / "tokens.txt"),
        "--tokens-type", "bpe",
        "--bpe-model", str(MODEL_DIR / "bpe.model"),
        str(raw_keywords),
        str(output_keywords),
    ]
    subprocess.run(command, check=True)
    raw_keywords.unlink(missing_ok=True)
    print(f"Wake-word model ready: {MODEL_DIR}")
    print("Wake words configured: " + ", ".join(wake_words))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
