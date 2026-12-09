"""Regression tests for the Windows acceptance failures, using real local I/O."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'client'))
import document_worker
import local_transport
import polling_http


class ParserHandshake(unittest.TestCase):
    def test_worker_pid_not_launcher_pid(self):
        real_popen = subprocess.Popen
        launcher_pids, guarded_pids = [], []
        real_guard = document_worker._guard_parser

        def spawn(command, **kwargs):
            # Simulate the Windows venv launcher with inherited standard pipes.
            launcher = [sys.executable, '-c',
                        'import subprocess,sys; sys.exit(subprocess.call(sys.argv[1:]))',
                        *command]
            proc = real_popen(launcher, **kwargs)
            launcher_pids.append(proc.pid)
            return proc

        def guard(pid):
            guarded_pids.append(pid)
            return real_guard(pid)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'Проверка с пробелами.txt'
            path.write_text('SELECTED DATA', encoding='utf-8')
            with patch.object(document_worker.subprocess, 'Popen', side_effect=spawn), \
                    patch.object(document_worker, '_guard_parser', side_effect=guard):
                self.assertEqual(document_worker.read_isolated(path), 'SELECTED DATA')
        self.assertEqual(len(guarded_pids), 1)
        self.assertNotEqual(launcher_pids[0], guarded_pids[0])

    def test_worker_does_not_read_without_permission(self):
        worker = Path(document_worker.__file__).resolve()
        # EOF instead of a grant: only the PID handshake may be written.
        result = subprocess.run([sys.executable, str(worker), 'missing.txt'],
                                input=b'', capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertRegex(result.stdout, rb'^PID [0-9]+\n$')

    def test_guard_failure_is_not_bypassed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'input.txt'
            path.write_text('SELECTED DATA', encoding='utf-8')
            with patch.object(document_worker, '_guard_parser',
                              side_effect=RuntimeError('guard failed')):
                with self.assertRaisesRegex(RuntimeError, 'guard failed'):
                    document_worker.read_isolated(path)


class PollingTransport(unittest.TestCase):
    def test_http10_cancel_without_cross_thread_shutdown(self):
        reached, release, cancelled = [threading.Event() for _ in range(3)]
        errors, calls = [], []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.0'

            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                calls.append(1)
                self.send_response(200)
                self.send_header('Content-Length', '100')
                self.end_headers()
                self.wfile.write(b'{')
                self.wfile.flush()
                reached.set()
                release.wait(5)

            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            with patch.object(local_transport, 'PORT', server.server_port), \
                    patch.object(polling_http._PollingSocket, 'shutdown',
                                 side_effect=AssertionError('cross-thread shutdown not allowed')):
                transport = local_transport.LocalModelTransport(
                    cancelled.is_set, deadline=time.monotonic() + 10)
                request = urllib.request.Request(
                    f'http://127.0.0.1:{server.server_port}/api/chat', data=b'{}')

                def run():
                    try:
                        with transport.open(request) as response:
                            response.read(100)
                    except Exception as error:
                        errors.append(error)

                task = threading.Thread(target=run)
                task.start()
                try:
                    self.assertTrue(reached.wait(2))
                    cancelled.set()
                    task.join(1)
                    self.assertFalse(task.is_alive())
                    self.assertEqual(len(errors), 1)
                    self.assertIsInstance(errors[0], local_transport.ModelCancelled)
                    self.assertEqual(calls, [1])
                finally:
                    release.set()
                    task.join(6)
                    server.shutdown()
                    worker.join(2)


if __name__ == '__main__':
    unittest.main()
