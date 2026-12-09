"""Manage Kit's restricted SSH tunnel without a console window."""
import atexit
import os
import shutil
import socket
import http.client
import time
import subprocess
import threading
import logging

log = logging.getLogger(__name__)

LOCAL_PORT = None
_lock = threading.Lock()
_ready = threading.Event()
_core_ready = threading.Event()
_shutdown_thread = None
_shutdown_lock = threading.Lock()
_stop = threading.Event()
_thread = None
_process = None
_error = ''
_participant = None


# Windows closes all processes in this job when the last job handle closes.
_job = None


def _attach_job(proc):
    global _job
    if os.name != 'nt':
        return
    import ctypes as c
    from ctypes import wintypes as w
    k = c.WinDLL('kernel32', use_last_error=True)
    class Basic(c.Structure):
        _fields_ = [('PerProcessUserTimeLimit', c.c_int64), ('PerJobUserTimeLimit', c.c_int64),
                    ('LimitFlags', w.DWORD), ('MinimumWorkingSetSize', c.c_size_t),
                    ('MaximumWorkingSetSize', c.c_size_t), ('ActiveProcessLimit', w.DWORD),
                    ('Affinity', c.c_size_t), ('PriorityClass', w.DWORD), ('SchedulingClass', w.DWORD)]
    class IO(c.Structure):
        _fields_ = [(name, c.c_uint64) for name in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
    class Extended(c.Structure):
        _fields_ = [('BasicLimitInformation', Basic), ('IoInfo', IO),
                    ('ProcessMemoryLimit', c.c_size_t), ('JobMemoryLimit', c.c_size_t),
                    ('PeakProcessMemoryUsed', c.c_size_t), ('PeakJobMemoryUsed', c.c_size_t)]
    k.CreateJobObjectW.argtypes = [c.c_void_p, w.LPCWSTR]
    k.CreateJobObjectW.restype = w.HANDLE
    k.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
    k.SetInformationJobObject.restype = w.BOOL
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k.AssignProcessToJobObject.restype = w.BOOL
    k.CloseHandle.argtypes = [w.HANDLE]
    k.CloseHandle.restype = w.BOOL
    if _job is None:
        handle = k.CreateJobObjectW(None, None)
        if not handle:
            raise c.WinError(c.get_last_error())
        info = Extended()
        info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(handle, 9, c.byref(info), c.sizeof(info)):
            err = c.get_last_error()
            k.CloseHandle(handle)
            raise c.WinError(err)
        _job = handle
    if not k.AssignProcessToJobObject(_job, w.HANDLE(int(proc._handle))):
        raise c.WinError(c.get_last_error())


def _reachable():
    try:
        with socket.create_connection(('127.0.0.1', LOCAL_PORT), timeout=0.5):
            return True
    except OSError:
        return False


def _server_ready(timeout=2):
    conn = http.client.HTTPConnection('127.0.0.1', LOCAL_PORT, timeout=timeout)
    try:
        conn.request('GET', '/')
        response = conn.getresponse()
        return response.status == 501
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def configure_participant(key, known_hosts, *, endpoint, ssh_port, alias, destination_port, local_port):
    global _participant, LOCAL_PORT
    with _lock:
        if _thread is not None:
            raise RuntimeError("Нельзя менять профиль после запуска SSH.")
        LOCAL_PORT = local_port
        _participant = (key, known_hosts, endpoint, ssh_port, alias, destination_port)


def _diagnostic(line):
    """Classify SSH output without logging account, host, or key-path text."""
    line = line.lower()
    for marker, message in ((b'host key verification failed', 'Не подтверждён ключ сервера.'),
                            (b'remote host identification has changed', 'Изменился ключ сервера.'),
                            (b'permission denied', 'SSH отклонил доступ.'),
                            (b'connection timed out', 'Истекло время подключения.'),
                            (b'connection refused', 'Сервер отклонил соединение.'),
                            (b'address already in use', 'Локальный порт занят.')):
        if marker in line:
            return message
    return None


def _read_diagnostics(proc, result):
    with proc.stderr as stream:
        for line in iter(stream.readline, b''):
            message = _diagnostic(line)
            if message:
                result[:] = [message]
                log.warning('SSH: %s', message)


def tunnel_ready():
    return _ready.is_set() and not _stop.is_set()


def connection_ready():
    return tunnel_ready() and _core_ready.is_set()


def reconnect():
    """Request reconnect without blocking the GUI or submitting a Core request."""
    if _participant is None or _stop.is_set():
        return
    with _lock:
        _ready.clear()
        _core_ready.clear()
        proc = _process
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
    start()


def _run():
    global _process, _error
    if _participant is None:
        _error = 'Сначала настрой подключение участника.'
        return
    key, known_hosts, endpoint, ssh_port, alias, destination_port = _participant
    options = ['-F', 'NUL', '-o', f'UserKnownHostsFile="{known_hosts}"',
               '-o', 'GlobalKnownHostsFile=NUL', '-o', f'HostKeyAlias={alias}']
    ssh = shutil.which('ssh.exe' if os.name == 'nt' else 'ssh')
    if not ssh or not key.is_file():
        _error = 'Не найден OpenSSH или ключ устройства участника.'
        return
    while not _stop.is_set():
        _ready.clear()
        _core_ready.clear()
        if _reachable():
            _error = f'Локальный порт {LOCAL_PORT} занят. Закрой другую копию Кить.'
            if _stop.wait(5):
                break
            continue
        try:
            args = [ssh, *options, '-p', str(ssh_port), '-i', str(key), '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                    '-o', 'StrictHostKeyChecking=yes', '-o', 'ExitOnForwardFailure=yes',
                    '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=15',
                    '-o', 'ServerAliveCountMax=2', '-N', '-L',
                    f'127.0.0.1:{LOCAL_PORT}:127.0.0.1:{destination_port}', f'kit-tunnel@{endpoint}']
            with _lock:
                if _stop.is_set():
                    break
                _process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                            stderr=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                proc = _process
                try:
                    _attach_job(proc)
                except OSError:
                    proc.kill()
                    proc.wait()
                    raise
            diagnostics = []
            reader = threading.Thread(target=_read_diagnostics, args=(proc, diagnostics),
                                      name='kit-ssh-diagnostics', daemon=True)
            reader.start()
            while not _stop.is_set() and proc.poll() is None:
                if _reachable() and proc.poll() is None:
                    _ready.set()
                    if _server_ready(timeout=1) and proc.poll() is None:
                        _error = ''
                        _core_ready.set()
                    else:
                        _core_ready.clear()
                else:
                    _ready.clear()
                    _core_ready.clear()
                _stop.wait(5)
            _ready.clear()
            _core_ready.clear()
            if not _stop.is_set():
                reader.join(timeout=0.25)
                _error = diagnostics[-1] if diagnostics else 'SSH-соединение прервано. Повторяю подключение.'
        except OSError:
            _error = 'Не удалось запустить SSH.'
        if _stop.wait(3):
            break


def start():
    global _thread
    with _lock:
        if _participant is None:
            raise RuntimeError("Сначала настрой подключение участника.")
        if _stop.is_set():
            return
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_run, daemon=True, name='kit-ssh')
            _thread.start()


def ensure_connected(timeout=45, cancelled=None):
    if _participant is None:
        raise RuntimeError("Сначала настрой подключение участника.")
    start()
    deadline = time.monotonic() + timeout
    while not _stop.is_set():
        if cancelled and cancelled():
            raise RuntimeError("Подключение отменено.")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        # Health probes run in the supervisor, never in the request or GUI thread.
        if not _core_ready.wait(min(remaining, 0.1)):
            continue
        with _lock:
            proc = _process
        if connection_ready() and proc is not None and proc.poll() is None:
            if cancelled and cancelled():
                raise RuntimeError('Подключение отменено.')
            return
        _stop.wait(min(remaining, 0.1))
    raise RuntimeError('Kit Core: сервер не ответил через SSH. ' + (_error or 'Проверь подключение.'))


def _cleanup():
    with _lock:
        proc = _process
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                log.warning('SSH process did not exit after kill')
        except OSError:
            log.warning('SSH process cleanup failed')
    thread = _thread
    if thread is not None and thread is not threading.current_thread():
        thread.join(timeout=3)


def request_stop():
    global _shutdown_thread
    _stop.set()
    _ready.clear()
    _core_ready.clear()
    with _shutdown_lock:
        if _shutdown_thread is None:
            _shutdown_thread = threading.Thread(target=_cleanup, name='kit-ssh-stop', daemon=True)
            _shutdown_thread.start()


def shutdown_complete():
    return (_shutdown_thread is None or not _shutdown_thread.is_alive()) and (_thread is None or not _thread.is_alive())


def stop():
    # atexit must not create new threads (Python 3.12+).
    _stop.set()
    _ready.clear()
    _core_ready.clear()
    if _shutdown_thread is None:
        _cleanup()
    else:
        _shutdown_thread.join(timeout=8)


atexit.register(stop)
