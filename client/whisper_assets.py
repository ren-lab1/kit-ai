"""Lightweight local Whisper file checks; no Qt, model loading or network."""
import os
from pathlib import Path


REQUIRED = ("model.bin", "config.json", "tokenizer.json")
VOCABULARIES = ("vocabulary.txt", "vocabulary.json")


class WhisperModelIncomplete(RuntimeError):
    """An existing directory or explicit model path is not a complete snapshot."""


def nonempty_file(path):
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def missing_files(directory):
    missing = [name for name in REQUIRED if not nonempty_file(directory / name)]
    if not any(nonempty_file(directory / name) for name in VOCABULARIES):
        missing.append("vocabulary.txt / vocabulary.json")
    return missing


def find_local_model(root):
    """Keep the old search order and explicit override; never load owner paths implicitly."""
    configured = os.environ.get("KIT_WHISPER_MODEL_DIR")
    if configured:
        candidate = Path(configured).expanduser()
        missing = missing_files(candidate)
        if not missing:
            return candidate
        raise WhisperModelIncomplete(
            "KIT_WHISPER_MODEL_DIR: неполный комплект Whisper: " + ", ".join(missing)
        )
    incomplete = []
    for directory in (root / "models", root):
        for name in ("voice_model_small", "voice_model"):
            candidate = directory / name
            if not candidate.exists() and not candidate.is_symlink():
                continue
            missing = missing_files(candidate)
            if not missing:
                return candidate
            incomplete.append(str(candidate.relative_to(root)) + ": " + ", ".join(missing))
    if incomplete:
        raise WhisperModelIncomplete(
            "Неполный комплект Whisper (файлы отсутствуют или пусты): " + "; ".join(incomplete)
        )
    raise RuntimeError(
        "Локальная модель Whisper не найдена. Установи её в client/models/voice_model_small."
    )
