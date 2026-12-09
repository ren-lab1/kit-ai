"""Run untrusted document parsing in a separate, time-bounded local process."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import threading
from queue import Queue, Empty


def _guard_parser(pid):
    if os.name != 'nt':
        return None
    from windows_job import ParserJob
    try:
        return ParserJob(pid)
    except OSError as error:
        raise RuntimeError('Не удалось установить ограничение памяти обработчика документа.') from error


def read_isolated(path, cancelled=lambda: False, timeout=20):
    deadline = time.monotonic() + timeout

    def check():
        if cancelled():
            raise RuntimeError('Чтение документа отменено.')
        if time.monotonic() >= deadline:
            raise RuntimeError('Превышено время чтения документа.')

    check()
    executable = Path(sys.executable)
    if executable.name.lower() == 'pythonw.exe' and executable.with_name('python.exe').is_file():
        executable = executable.with_name('python.exe')
    command = [str(executable), str(Path(__file__).resolve()), str(Path(path).resolve())]
    proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    results = Queue()
    job = None

    def read_output():
        # A single reader owns the pipe, including on Windows.
        try:
            results.put(proc.stdout.readline(64))
            results.put(proc.stdout.read(160001))
        except (OSError, ValueError) as error:
            results.put(error)

    reader = threading.Thread(target=read_output, name='kit-document-output', daemon=True)
    reader.start()

    def receive():
        while True:
            check()
            try:
                value = results.get(timeout=min(.05, max(0, deadline-time.monotonic())))
            except Empty:
                continue
            if isinstance(value, Exception):
                raise ValueError('Не удалось прочитать вывод обработчика документа.') from value
            return value

    try:
        hello = receive()
        if not hello.startswith(b'PID ') or not hello.endswith(b'\n') or not hello[4:-1].isdigit():
            raise ValueError('Не удалось запустить обработчик документа.')
        pid = int(hello[4:-1])
        if pid <= 0:
            raise ValueError('Некорректный процесс обработчика документа.')
        # Popen.pid may identify a venv redirector. Guard the real
        # interpreter, which is waiting for permission to parse.
        job = _guard_parser(pid)
        check()
        proc.stdin.write(b'1')
        proc.stdin.close()
        raw = receive()
        if len(raw) > 160000:
            raise ValueError('Обработчик документа вернул слишком большой ответ.')
        while proc.poll() is None:
            check()
            try:
                proc.wait(timeout=min(.05, max(0, deadline-time.monotonic())))
            except subprocess.TimeoutExpired:
                continue
        check()
        if proc.returncode != 0:
            raise ValueError('Не удалось безопасно прочитать документ.')
        result = json.loads(raw)
        if 'error' in result:
            raise ValueError(result['error'])
        return result['text']
    finally:
        # Before the handshake EOF denies permission to parse. After it,
        # closing the Job kills the actual interpreter even via a redirector.
        if not proc.stdin.closed:
            proc.stdin.close()
        if job is not None:
            job.close()
        if proc.poll() is None:
            proc.kill()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        reader.join(timeout=2)
        if not reader.is_alive():
            proc.stdout.close()


def main():
    # Report the actual interpreter PID, not the optional venv redirector.
    sys.stdout.buffer.write(f'PID {os.getpid()}\n'.encode('ascii'))
    sys.stdout.buffer.flush()
    if sys.stdin.buffer.read(1) != b'1':
        return
    # Linux component tests use an address-space ceiling.
    if sys.platform.startswith('linux'):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
    from agent import read_doc
    try:
        result = {'text': read_doc(sys.argv[1])}
    except (ValueError, OSError) as exc:
        result = {'error': str(exc)[:500]}
    except Exception:
        result = {'error': 'Документ повреждён или формат не поддерживается.'}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=True).encode('ascii'))
    sys.stdout.buffer.flush()


if __name__ == '__main__':
    main()
