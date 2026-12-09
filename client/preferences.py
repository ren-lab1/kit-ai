"""Validate settings independently of Qt; discard malformed individual fields."""
import json
from pathlib import Path


def normalize(raw):
    raw = raw if isinstance(raw, dict) else {}
    result = {'theme': 'dark', 'palette': 'cream', 'mic': None, 'internet': True,
              'threshold': -50, 'voice_threshold_v2': True, 'chat_width': 410,
              'chat_height': 570, 'text_weight': 400, 'text_size': 15,
              'corrector_enabled': True, 'deep_think': False,
              'chat_visible': False, 'character_hidden': False}
    for key in ('internet', 'corrector_enabled', 'deep_think', 'chat_visible', 'character_hidden'):
        if type(raw.get(key)) is bool:
            result[key] = raw[key]
    for key, allowed in [('theme', ('dark', 'light')), ('text_size', (13, 15, 17)),
                         ('text_weight', (300, 400, 600))]:
        if raw.get(key) in allowed and (key == 'theme' or type(raw.get(key)) is int):
            result[key] = raw[key]
    for key, lo, hi in [('chat_width', 340, 680), ('chat_height', 430, 900), ('threshold', -75, -30)]:
        value = raw.get(key)
        if type(value) is int and (key != 'threshold' or raw.get('voice_threshold_v2') is True):
            result[key] = max(lo, min(hi, value))
    mic = raw.get('mic')
    if isinstance(mic, str) and 0 < len(mic) <= 1024 and mic.isprintable():
        result['mic'] = mic
    for key in ('chat_x', 'chat_y', 'character_x', 'character_y'):
        if type(raw.get(key)) is int and abs(raw[key]) <= 100000:
            result[key] = raw[key]
    return result


def load(path):
    try:
        with Path(path).open(encoding='utf-8') as stream:
            raw = json.loads(stream.read(65537))
    except (OSError, ValueError):
        raw = {}
    return normalize(raw)


def save(path, values):
    """Write a complete normalized snapshot atomically in the I/O worker."""
    import os
    import tempfile
    path = Path(path)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(normalize(values), stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
