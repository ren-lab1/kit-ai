"""Private offline demo installer backend. No network, elevation or owner data.

A hash manifest detects corruption, not authenticity. A signed installer remains
required for distribution. Never run this with an untrusted payload.
"""
import hashlib
import os
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile

MARKER = 'kit-demo-install.json'
APP = 'KitAIDemo.exe'


def _relative(name):
    if not isinstance(name, str) or not name or '\\' in name or ':' in name or '\x00' in name:
        raise ValueError('Недопустимый путь в комплекте.')
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ('', '.', '..') for part in name.split('/')):
        raise ValueError('Недопустимый путь в комплекте.')
    for part in path.parts:
        if part.rstrip(' .') != part or part.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1,10)), *(f'LPT{i}' for i in range(1,10))}:
            raise ValueError('Недопустимое имя файла.')
    if name.casefold() == MARKER.casefold():
        raise ValueError('Недопустимый служебный файл.')
    return path


def _plain_file(root, relative):
    path = root.joinpath(*relative.parts)
    # Reject symlinks / directory junctions; don't follow outside the bundle.
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink() or getattr(current, 'is_junction', lambda: False)():
            raise ValueError('Ссылки в комплекте запрещены.')
    if not path.is_file() or root.resolve() not in path.resolve().parents:
        raise ValueError('Файл комплекта отсутствует.')
    return path


def manifest_for(root):
    root = Path(root)
    records = []
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
            raise ValueError('Ссылки в комплекте запрещены.')
        if not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        _relative(name)
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        records.append({'path': name, 'size': path.stat().st_size, 'sha256': digest})
    if not any(record['path'] == APP for record in records):
        raise ValueError('Нет исполняемого файла демонстрации.')
    return {'schema': 1, 'product': 'Kit AI Demo', 'files': records}


def _records(manifest):
    if not isinstance(manifest, dict) or manifest.get('schema') != 1 or manifest.get('product') != 'Kit AI Demo':
        raise ValueError('Неизвестный формат комплекта.')
    records = manifest.get('files')
    if not isinstance(records, list) or not 1 <= len(records) <= 20000:
        raise ValueError('Некорректный список файлов.')
    names = set()
    for record in records:
        name = record['path']
        _relative(name)
        if name.casefold() in names or type(record['size']) is not int or record['size'] < 0:
            raise ValueError('Некорректный список файлов.')
        digest = record['sha256']
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError('Некорректная контрольная сумма.')
        names.add(name.casefold())
    if APP.casefold() not in names:
        raise ValueError('Нет исполняемого файла демонстрации.')
    return records


def install(bundle, target, manifest, *, progress=lambda *_: None, cancelled=lambda: False):
    bundle, target = Path(bundle), Path(target)
    records = _records(manifest)
    if removal_pending(target):
        raise ValueError('Сначала заверши предыдущее удаление.')
    if target.exists() or target.is_symlink():
        raise FileExistsError('Этот каталог уже существует. Обновление пока не поддерживается.')
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.parent.is_symlink() or getattr(target.parent, 'is_junction', lambda: False)():
        raise ValueError('Каталог установки не должен быть ссылкой.')
    total = sum(r['size'] for r in records)
    if total > shutil.disk_usage(target.parent).free:
        raise OSError('Недостаточно места для установки.')
    temp = Path(tempfile.mkdtemp(prefix='.kit-demo-', dir=target.parent))
    done = 0
    try:
        for record in records:
            relative = _relative(record['path'])
            source = _plain_file(bundle, relative)
            destination = temp.joinpath(*relative.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            copied = 0
            with source.open('rb') as incoming, destination.open('xb') as outgoing:
                while True:
                    if cancelled():
                        raise InterruptedError('Установка отменена.')
                    block = incoming.read(1024 * 1024)
                    if not block:
                        break
                    copied += len(block)
                    if copied > record['size']:
                        raise ValueError('Размер файла не совпадает с комплектом.')
                    digest.update(block)
                    outgoing.write(block)
                    done += len(block)
                    progress(done, total)
            if copied != record['size'] or digest.hexdigest() != record['sha256']:
                raise ValueError('Контрольная сумма файла не совпадает.')
        if cancelled():
            raise InterruptedError('Установка отменена.')
        (temp / MARKER).write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
        if target.exists() or target.is_symlink():
            raise FileExistsError('Каталог установки уже существует.')
        temp.rename(target)
        progress(total, total)
    finally:
        if temp.exists():
            shutil.rmtree(temp)


def _removal_paths(target):
    target = Path(target)
    return (target.with_name('.' + target.name + '.removal.json'),
            target.with_name('.' + target.name + '.removing'))


def _exists(path):
    return path.exists() or path.is_symlink()


def _linked(path):
    # Python 3.12 provides is_junction on Windows.
    return path.is_symlink() or getattr(path, 'is_junction', lambda: False)()


def removal_pending(target):
    return any(_exists(path) for path in _removal_paths(target))


def _check_tree(root, manifest, *, partial=False):
    if _linked(root) or not root.is_dir():
        raise ValueError('Некорректный каталог удаления.')
    records = {record['path']: record for record in _records(manifest)}
    expected_dirs = {str(parent) for name in records for parent in PurePosixPath(name).parents if str(parent) != '.'}
    actual = set()
    for path in root.rglob('*'):
        name = path.relative_to(root).as_posix()
        if _linked(path):
            raise ValueError('В каталоге появилась ссылка. Удаление отменено.')
        if path.is_dir():
            if name not in expected_dirs:
                raise ValueError('Обнаружен посторонний каталог.')
            continue
        if not path.is_file() or name not in records.keys() | {MARKER}:
            raise ValueError('Обнаружены посторонние файлы. Удаление отменено.')
        actual.add(name)
        if name == MARKER:
            if json.loads(path.read_text(encoding='utf-8')) != manifest:
                raise ValueError('Изменён маркер установки.')
        else:
            record = records[name]
            checked = _plain_file(root, _relative(name))
            with checked.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if digest != record['sha256'] or checked.stat().st_size != record['size']:
                raise ValueError('Обнаружен изменённый файл. Удаление отменено.')
    if not partial and actual != records.keys() | {MARKER}:
        raise ValueError('Комплект установки неполный.')


@dataclass(frozen=True)
class RemovalResult:
    cleanup_pending: bool = False
    shortcuts_pending: bool = False
    foreign_shortcuts_preserved: bool = False


def uninstall(target, *, remove_shortcuts=lambda: None):
    """Commit by same-volume rename; retry only the journaled, verified tree.

    Never scan/delete arbitrary old .kit-demo-remove-* folders. The journal
    survives partial cleanup and failures removing shortcuts. It is not a
    security boundary against a hostile process running as this same user.
    """
    target = Path(target)
    journal, trash = _removal_paths(target)
    if _linked(target.parent) or any(_linked(p) for p in (target, journal, trash)):
        raise ValueError('Ссылки при удалении запрещены.')
    if _exists(journal):
        state = json.loads(journal.read_text(encoding='utf-8'))
        if state.get('schema') != 1 or state.get('target') != target.name:
            raise ValueError('Некорректный журнал удаления.')
        manifest = state['manifest']
        _records(manifest)
    else:
        if _exists(trash):
            raise ValueError('Найден каталог без журнала. Автоматическое удаление запрещено.')
        marker = target / MARKER
        if _linked(marker) or not marker.is_file():
            raise ValueError('Не найден подтверждённый каталог демонстрации.')
        manifest = json.loads(marker.read_text(encoding='utf-8'))
        _check_tree(target, manifest)
        # Publish a complete journal atomically, without overwriting another
        # operation's journal. NTFS supports same-directory hard links.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=target.parent,
                                             prefix='.kit-removal-journal-', delete=False) as stream:
                temporary = Path(stream.name)
                json.dump({'schema': 1, 'target': target.name, 'manifest': manifest}, stream, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temporary, journal)
        except FileExistsError:
            raise ValueError('Уже выполняется другая операция удаления.') from None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    if _exists(target):
        if _exists(trash):
            raise ValueError('Два каталога установки. Очистка остановлена.')
        _check_tree(target, manifest)
        target.rename(trash)  # commit: no changes to the user data profile
    cleanup_pending = shortcuts_pending = foreign_shortcuts_preserved = False
    if _exists(trash):
        # A previous rmtree may have removed some files or even the marker.
        # The independent journal provides the expected manifest on retry.
        _check_tree(trash, manifest, partial=True)
        try:
            shutil.rmtree(trash)
        except OSError:
            cleanup_pending = True
    try:
        # The callback reports an intentional foreign-link skip with True.
        # Only actual failures should hold the removal journal.
        foreign_shortcuts_preserved = remove_shortcuts() is True
    except (OSError, RuntimeError, subprocess.SubprocessError):
        shortcuts_pending = True
    if not cleanup_pending and not shortcuts_pending:
        journal.unlink(missing_ok=True)
    return RemovalResult(cleanup_pending, shortcuts_pending, foreign_shortcuts_preserved)
