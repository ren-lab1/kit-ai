"""Independent-audit regressions, with synthetic data and loopback only."""
import concurrent.futures
import contextlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import Mock, patch

CLIENT = Path(__file__).resolve().parents[1] / 'client'
sys.path.insert(0, str(CLIENT))
import history_store
import core_client
import ssh_tunnel


@contextlib.contextmanager
def brain_without_qt():
    """Use actual Brain.run logic with only Qt signals/thread state simulated."""
    class Thread:
        def __init__(self, parent=None):
            pass
        def isInterruptionRequested(self):
            return False
    class Signal:
        def __init__(self, *types):
            self.values = []
        def emit(self, *args):
            self.values.append(args)
    core = types.ModuleType('PySide6.QtCore')
    core.QThread, core.Signal = Thread, Signal
    qt = types.ModuleType('PySide6')
    qt.QtCore = core
    with patch.dict(sys.modules, {'PySide6': qt, 'PySide6.QtCore': core}):
        spec = importlib.util.spec_from_file_location('rc2_test_brain', CLIENT / 'brain.py')
        brain = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(brain)
        yield brain


class HistoryAndPrivacy(unittest.TestCase):
    def test_legacy_rows_are_local(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'history.db'
            with contextlib.closing(sqlite3.connect(path)) as db, db:
                db.execute('CREATE TABLE messages(id INTEGER PRIMARY KEY,role TEXT,content TEXT)')
                db.executemany('INSERT INTO messages(role,content) VALUES (?,?)', [('user','legacy'),('assistant','PRIVATE')])
            history_store.save(path, 'new chat', 'answer', origin='chat')
            rows = history_store.entries(path)
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[1], ('assistant','PRIVATE','local'))
            self.assertEqual(history_store.permitted_pairs(rows), [('user','new chat'),('assistant','answer')])

    def test_actual_brain_chat_payload_excludes_local_data(self):
        with tempfile.TemporaryDirectory() as d, brain_without_qt() as brain:
            brain.DB = Path(d) / 'history.db'
            for origin in ('image','screen','document','search','app','animation','local','demo'):
                brain.save('private request '+origin, 'PRIVATE_'+origin, origin=origin)
            brain.save('hello', 'allowed context', origin='chat')
            with patch.object(core_client, 'chat', return_value='ok') as send:
                brain.Brain('new question', False).run()
            payload = send.call_args.args[0]
            self.assertEqual([x['content'] for x in payload], ['hello','allowed context','new question'])
            self.assertNotIn('PRIVATE', json.dumps(payload))
            self.assertEqual(history_store.entries(brain.DB)[-1], ('assistant','ok','chat'))

    def test_actual_brain_search_payload_has_no_history(self):
        with tempfile.TemporaryDirectory() as d, brain_without_qt() as brain:
            brain.DB = Path(d) / 'history.db'
            brain.save('history', 'PRIVATE', origin='chat')
            with patch.object(core_client, 'chat', return_value='ok') as send:
                brain.Brain('short question', False, mode='search', data='expanded approved query').run()
            payload = send.call_args.args[0]
            self.assertEqual(len(payload), 1)
            self.assertIn('expanded approved query', payload[0]['content'])
            self.assertNotIn('PRIVATE', json.dumps(payload))

    def test_document_explicit_text_but_no_old_context(self):
        with tempfile.TemporaryDirectory() as d, brain_without_qt() as brain:
            brain.DB = Path(d) / 'history.db'
            brain.save('history','PRIVATE', origin='chat')
            doc = Path(d) / 'demo.txt'
            doc.write_text('SELECTED_DOCUMENT', encoding='utf-8')
            with patch.object(core_client, 'chat', return_value='ok') as send:
                brain.Brain('read', False, mode='document', data=doc).run()
            payload = send.call_args.args[0]
            self.assertEqual(len(payload), 1)
            self.assertIn('SELECTED_DOCUMENT', payload[0]['content'])
            self.assertNotIn('PRIVATE', json.dumps(payload))

    def test_answer_visible_even_if_write_fails(self):
        with tempfile.TemporaryDirectory() as d, brain_without_qt() as brain:
            brain.DB = Path(d) / 'history.db'
            with patch.object(core_client, 'chat', return_value='still visible'), patch.object(brain,'save',side_effect=sqlite3.OperationalError('database is locked')):
                worker = brain.Brain('hello', False)
                worker.run()
            self.assertEqual(worker.result.values, [('still visible',)])
            self.assertEqual(len(worker.storage_warning.values), 1)
            self.assertEqual(worker.error.values, [])

    def test_demo_never_contacts_core_or_ollama(self):
        with tempfile.TemporaryDirectory() as d, brain_without_qt() as brain:
            brain.DB = Path(d) / 'demo.db'
            with patch.object(core_client,'chat',side_effect=AssertionError('network')), patch.object(brain,'models',side_effect=AssertionError('network')):
                worker = brain.Brain('demo', False, mode='demo')
                worker.run()
            self.assertIn('Демонстрационный режим', worker.result.values[0][0])
            self.assertEqual(history_store.permitted_pairs(history_store.entries(brain.DB)), [])

    def test_3000_transactions_16_threads(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'load.db'
            start = time.monotonic()
            with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
                list(pool.map(lambda i: history_store.save(path, str(i), 'a'+str(i), origin='chat'), range(3000)))
            rows = history_store.entries(path, 6000)
            self.assertEqual(len(rows), 6000)
            self.assertEqual(len({r[1] for r in rows if r[0]=='user'}),3000)
            for i in range(0,len(rows),2):
                self.assertEqual(rows[i+1],('assistant','a'+rows[i][1],'chat'))
            with contextlib.closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            print(f'RC2 sqlite: 3000/3000 pairs, 16 threads, {time.monotonic()-start:.3f}s')

    def test_external_lock_returns_bounded_failure(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'busy.db'
            history_store.entries(path)
            with contextlib.closing(sqlite3.connect(path)) as blocker:
                blocker.execute('BEGIN EXCLUSIVE')
                began = time.monotonic()
                with self.assertRaises(sqlite3.OperationalError):
                    history_store.entries(path)
                elapsed = time.monotonic()-began
                self.assertLess(elapsed, 2.5)
                blocker.rollback()
            self.assertEqual(history_store.entries(path),[])
            print(f'RC2 sqlite external lock: bounded failure in {elapsed:.3f}s')


class BoundedInputs(unittest.TestCase):
    def test_text_budget_stops_generator(self):
        import agent
        def parts():
            yield 'a' * 10001
            raise AssertionError('Should not read beyond text budget')
        self.assertEqual(len(agent._bounded_text(parts())),10001)

    def test_office_decompression_budget(self):
        import agent
        from zipfile import ZipFile, ZIP_DEFLATED
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'large.docx'
            with ZipFile(path,'w',compression=ZIP_DEFLATED) as z:
                with z.open('word/document.xml','w') as stream:
                    for _ in range(65):
                        stream.write(b'x' * (1024*1024))
            with self.assertRaisesRegex(ValueError,'после распаковки'):
                agent.read_doc(path)

    def test_redacted_ssh_diagnostics(self):
        self.assertEqual(ssh_tunnel._diagnostic(b'user@example.org: Permission denied (publickey)'), 'SSH отклонил доступ.')
        self.assertIsNone(ssh_tunnel._diagnostic(b'/private/key/path'))


class Transport(unittest.TestCase):
    def run_slow_server(self, phase, cancel):
        reached = threading.Event()
        unblock = threading.Event()
        calls = []
        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                calls.append(1)
                if phase=='body':
                    self.send_response(200)
                    self.send_header('Content-Length','100')
                    self.end_headers()
                    self.wfile.write(b'{')
                    self.wfile.flush()
                reached.set()
                unblock.wait(5)
                self.close_connection = True
            def log_message(self,*_):
                pass
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            flag=threading.Event()
            try:
                with patch.object(core_client,'_participant_token','synthetic'),patch.object(ssh_tunnel,'ensure_connected'),patch.object(ssh_tunnel,'LOCAL_PORT',server.server_port),concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    began=time.monotonic()
                    future=pool.submit(core_client.chat,[],cancelled=flag.is_set,deadline_seconds=4 if cancel else 0.6)
                    self.assertTrue(reached.wait(2))
                    if cancel:
                        flag.set()
                    with self.assertRaisesRegex(RuntimeError,'Запрос мог быть обработан'):
                        future.result(timeout=2)
                    self.assertLess(time.monotonic()-began,2)
                    self.assertEqual(calls,[1])
                    print(f'RC2 transport {phase} {"cancel" if cancel else "deadline"}: {time.monotonic()-began:.3f}s, 1 POST')
            finally:
                unblock.set()
                server.shutdown()
                thread.join(2)

    def test_cancel_waiting_for_headers(self):
        self.run_slow_server('headers', True)

    def test_cancel_waiting_for_body(self):
        self.run_slow_server('body', True)

    def test_total_deadline(self):
        self.run_slow_server('body', False)

    def test_cancel_before_send(self):
        with patch.object(core_client,'_participant_token','synthetic'),patch.object(ssh_tunnel,'ensure_connected'),patch.object(core_client.http.client,'HTTPConnection') as conn:
            with self.assertRaisesRegex(RuntimeError,'до отправки'):
                core_client.chat([],cancelled=lambda:True)
            conn.assert_not_called()


if __name__ == '__main__':
    unittest.main()
