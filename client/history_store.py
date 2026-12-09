"""Local SQLite history; serialize access and never infer consent for legacy rows."""

import sqlite3
import threading
from contextlib import closing, contextmanager
from pathlib import Path

_LOCK = threading.RLock()
_ORIGINS = frozenset({'chat', 'search', 'document', 'image', 'screen', 'app', 'animation', 'demo', 'local'})


@contextmanager
def _database(path: Path):
    # The GUI never calls this service directly. Serializing this process's
    # transactions prevents its own writers from competing for SQLite locks.
    with _LOCK, closing(sqlite3.connect(path, timeout=1.0)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, role TEXT, content TEXT, origin TEXT NOT NULL DEFAULT \'local\')')
        columns = {row[1] for row in db.execute('PRAGMA table_info(messages)')}
        if 'origin' not in columns:
            db.execute("ALTER TABLE messages ADD COLUMN origin TEXT NOT NULL DEFAULT 'local'")
        yield db


def entries(path: Path, limit: int = 100) -> list[tuple[str, str, str]]:
    """Return recent records with provenance, oldest first."""
    path = Path(path)
    if not path.exists():
        with _database(path):
            pass
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=1.0)) as db:
        columns = {row[1] for row in db.execute('PRAGMA table_info(messages)')}
        if not columns:
            rows = []
        else:
            origin = 'origin' if 'origin' in columns else "'local'"
            rows = db.execute(f'SELECT role,content,{origin} FROM messages ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
    return list(reversed(rows))


def history(path: Path, limit: int = 24) -> list[tuple[str, str]]:
    return [(role, content) for role, content, _ in entries(path, limit)]


def save(path: Path, question: str, answer: str, *, origin: str = 'local') -> None:
    """Commit a pair atomically; unclassified data is local by default."""
    if origin not in _ORIGINS:
        raise ValueError('Unknown history origin')
    with _database(path) as db:
        db.executemany('INSERT INTO messages(role,content,origin) VALUES (?,?,?)',
                       [('user', question, origin), ('assistant', answer, origin)])


def permitted_pairs(rows, origins=frozenset({'chat'})):
    """Only complete, explicitly tagged pairs may participate in remote context."""
    result = []
    i = 0
    while i + 1 < len(rows):
        first, second = rows[i:i+2]
        if first[0] == 'user' and second[0] == 'assistant':
            if first[2] == second[2] and first[2] in origins:
                result.extend([first[:2], second[:2]])
            i += 2
        else:
            i += 1
    return result


def clear(path: Path) -> None:
    """Explicit deletion of local rows, not server deletion or forensic erase."""
    with _database(path) as db:
        db.execute('PRAGMA secure_delete=ON')
        db.execute('DELETE FROM messages')
