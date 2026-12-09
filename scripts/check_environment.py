"""Check real Windows runtime imports, resources and dictionaries before first launch."""

import argparse
import importlib
import json
from pathlib import Path
import shutil
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "client"
sys.path.insert(0, str(CLIENT))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", action="store_true", help="Also check local Ollama and Whisper assets")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Native runtime check requires Windows.")
    for name in ("PySide6.QtMultimedia", "numpy", "av", "faster_whisper", "certifi",
                 "cryptography", "pymorphy3", "spellchecker", "pypdf", "docx", "openpyxl",
                 "kit", "kit_participant_first_run",
                 "kit_corrector", "kit_first_run_preview", "kit_ocr"):
        importlib.import_module(name)
    from PySide6.QtGui import QImage
    images = [CLIENT / "kit.png", *sorted((CLIENT / "frames").glob("*.png"))]
    if len(images) != 144 or any(QImage(str(path)).isNull() for path in images):
        raise RuntimeError("Animation resources are incomplete or damaged.")
    from corrector_engine import get_lexicon
    lex = get_lexicon()
    if not lex.known("привет") or not lex.known("документ"):
        raise RuntimeError("Russian dictionary could not be loaded.")
    if not shutil.which("ssh.exe"):
        raise RuntimeError("Windows OpenSSH Client is required.")
    if args.models:
        from voice import local_model_path
        local_model_path()
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open("http://127.0.0.1:11434/api/tags", timeout=5) as response:
            models = json.load(response).get("models", [])
        names = {m.get("name") for m in models if not m.get("remote_host") and not m.get("remote_model")}
        missing = {"qwen3:8b", "qwen2.5vl:3b"} - names
        if missing:
            raise RuntimeError("Missing local Ollama models: " + ", ".join(sorted(missing)))
        print("LOCAL MODEL FILES OK (inference not tested)")
    print("WINDOWS ENVIRONMENT OK")


if __name__ == "__main__":
    main()
