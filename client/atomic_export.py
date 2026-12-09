"""Atomic UTF-8 export: a failed write cannot truncate the previous file."""
import os
from pathlib import Path
import tempfile


def path_key(path):
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def export_text(path, text):
    target = Path(path)
    if target.is_symlink():
        raise ValueError('Нельзя заменять ссылку при экспорте.')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=target.parent,
                                         prefix='.kit-export-', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(text.encode('utf-8'))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
