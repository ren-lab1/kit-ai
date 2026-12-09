"""Independent failure scenarios from RC2 audit; no live credentials or server."""
import contextlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

CLIENT = Path(__file__).resolve().parents[1] / 'client'
sys.path.insert(0, str(CLIENT))
import history_store
import preferences
import ssh_tunnel
from document_worker import read_isolated
from enrollment import enroll, validate_receipt
from kit_activation_client import ActivationError
from kit_device_access import DeviceAccess
from lifecycle import work_pending
from profile_paths import profile_paths


class RC3Regressions(unittest.TestCase):
    def test_n01_rc3_history_never_enters_legacy_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            identity, data = profile_paths(tmp, 'staging')
            data.mkdir(parents=True)
            old = identity / 'kit_memory.db'
            new = data / 'kit_memory.db'
            history_store.save(old, 'legacy', 'old answer', origin='local')
            before = old.read_bytes()
            history_store.save(new, 'picture', 'PRIVATE_RC3', origin='image')
            with contextlib.closing(sqlite3.connect(old)) as db:
                rows = db.execute('SELECT role,content FROM messages ORDER BY id').fetchall()
            self.assertEqual(rows, [('user', 'legacy'), ('assistant', 'old answer')])
            self.assertEqual(old.read_bytes(), before)
            self.assertEqual(history_store.permitted_pairs(history_store.entries(new)), [])
            self.assertNotEqual(data, profile_paths(tmp, 'release')[1])
            self.assertNotEqual(data, profile_paths(tmp, 'demo')[1])

    def receipt(self, terms='v2'):
        return {'account_id': 'synthetic', 'token': 'token', 'terms': terms, 'introduced': True}

    def test_n02_old_receipt_requires_consent_before_network(self):
        store = Mock()
        store.receipt.return_value = self.receipt('v1')
        api = Mock()
        with self.assertRaises(ActivationError) as error:
            enroll(store, api, 'v2')
        self.assertEqual(error.exception.code, 'terms_changed')
        api.status.assert_not_called()
        api.register.assert_not_called()
        store.save_receipt.assert_not_called()

    def test_n02_status_version_is_fail_closed(self):
        store = Mock()
        store.receipt.return_value = self.receipt()
        for status in [{'account_id': 'synthetic'}, {'account_id': 'synthetic', 'terms_version': 'v3'}]:
            api = Mock()
            api.status.return_value = status
            with self.assertRaises(ActivationError) as error:
                enroll(store, api, 'v2')
            self.assertEqual(error.exception.code, 'terms_config_mismatch')
            api.register.assert_not_called()
        store.save_receipt.assert_not_called()

    def test_n02_matching_resume_does_not_register_again(self):
        store, api = Mock(), Mock()
        store.receipt.return_value = self.receipt()
        api.status.return_value = {'account_id': 'synthetic', 'terms_version': 'v2'}
        self.assertEqual(enroll(store, api, 'v2')['terms'], 'v2')
        api.register.assert_not_called()
        store.save_receipt.assert_not_called()

    def test_n02_new_consent_reuses_account_and_key(self):
        store, api = Mock(), Mock()
        store.receipt.return_value = self.receipt('v1')
        api.register.return_value = (200, 'synthetic', 'new-token')
        api.status.return_value = {'account_id': 'synthetic', 'terms_version': 'v2'}
        updated = enroll(store, api, 'v2', ('Test', 'x@example.test'))
        api.register.assert_called_once_with(store.get_key.return_value, 'Test', 'x@example.test', 'v2')
        self.assertTrue(updated['introduced'])
        self.assertEqual(updated['terms'], 'v2')
        store.save_receipt.assert_called_once_with(updated)

    def test_n06_malformed_receipt_does_not_delete_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = DeviceAccess(tmp)
            store.key_path.write_bytes(b'SYNTHETIC KEY')
            store.receipt_path.write_bytes(b'SYNTHETIC RECEIPT')
            for malformed in ([], {'account_id': 'a'}, {**self.receipt(), 'introduced': 'yes'}, {**self.receipt(), 'schema': True}, {**self.receipt(), 'token': 'bad\r\nheader'}):
                with patch('kit_device_access.dpapi', return_value=json.dumps(malformed).encode()):
                    with self.assertRaises(ValueError):
                        store.receipt()
                self.assertEqual(store.key_path.read_bytes(), b'SYNTHETIC KEY')
                self.assertEqual(store.receipt_path.read_bytes(), b'SYNTHETIC RECEIPT')
        self.assertEqual(validate_receipt(self.receipt())['schema'], 1)

    def test_n03_all_background_operations_hold_shutdown(self):
        corrector = SimpleNamespace(capture_busy=False, paste_pending=False, worker_active=False)
        widget = SimpleNamespace(corrector=corrector, local_io=SimpleNamespace(busy=False))
        self.assertFalse(work_pending(widget))
        for field in ('capture_busy', 'paste_pending', 'worker_active'):
            setattr(corrector, field, True)
            self.assertTrue(work_pending(widget), field)
            setattr(corrector, field, False)
        widget.playback_thread = SimpleNamespace(is_alive=lambda: True)
        self.assertTrue(work_pending(widget))
        widget.playback_thread = SimpleNamespace(is_alive=lambda: False)
        for name in ('worker', 'voice_worker', 'history_worker', 'image_worker'):
            setattr(widget, name, SimpleNamespace(isRunning=lambda: True))
            self.assertTrue(work_pending(widget), name)
            setattr(widget, name, None)
        widget.local_io.busy = True
        self.assertTrue(work_pending(widget))
        widget.local_io.busy = False
        self.assertFalse(work_pending(widget))

    def test_n04_tcp_is_not_core_readiness(self):
        with patch.object(ssh_tunnel, '_ready', threading.Event()), patch.object(ssh_tunnel, '_core_ready', threading.Event()), patch.object(ssh_tunnel, '_stop', threading.Event()):
            ssh_tunnel._ready.set()
            self.assertTrue(ssh_tunnel.tunnel_ready())
            self.assertFalse(ssh_tunnel.connection_ready())
            ssh_tunnel._core_ready.set()
            self.assertTrue(ssh_tunnel.connection_ready())
            ssh_tunnel._stop.set()
            self.assertFalse(ssh_tunnel.connection_ready())

    def test_n04_connect_wait_can_cancel(self):
        with patch.object(ssh_tunnel, '_participant', object()), patch.object(ssh_tunnel, 'start'), patch.object(ssh_tunnel, '_ready', threading.Event()), patch.object(ssh_tunnel, '_core_ready', threading.Event()), patch.object(ssh_tunnel, '_stop', threading.Event()):
            began = time.monotonic()
            with self.assertRaisesRegex(RuntimeError, 'отменено'):
                ssh_tunnel.ensure_connected(timeout=5, cancelled=lambda: time.monotonic()-began>0.15)
            self.assertLess(time.monotonic()-began, 0.6)

    def test_n05_corrupt_fields_normalized_and_valid_mic_preserved(self):
        p = preferences.normalize({'voice_threshold_v2': True, 'threshold': None, 'internet': 'false', 'chat_width': 1000000, 'text_weight': [], 'theme': {}, 'mic': 'USB Microphone'})
        self.assertEqual(p['threshold'], -50)
        self.assertEqual(p['chat_width'], 680)
        self.assertEqual(p['text_weight'], 400)
        self.assertEqual(p['mic'], 'USB Microphone')
        self.assertIs(p['internet'], True)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'settings.json'
            target.write_bytes(b'{bad')
            self.assertEqual(preferences.load(target)['theme'], 'dark')
            preferences.save(target, {**p, 'theme': 'light'})
            self.assertEqual(preferences.load(target)['theme'], 'light')
            self.assertEqual(list(target.parent.iterdir()), [target])

    def test_n09_read_does_not_reserve_write_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'history.db'
            history_store.save(path, 'q', 'a', origin='chat')
            with contextlib.closing(sqlite3.connect(path)) as writer:
                writer.execute('BEGIN IMMEDIATE')
                writer.execute("INSERT INTO messages(role,content,origin) VALUES ('user','uncommitted','local')")
                start = time.monotonic()
                self.assertEqual(history_store.history(path), [('user','q'), ('assistant','a')])
                self.assertLess(time.monotonic()-start, 0.5)
                writer.rollback()
            history_store.clear(path)
            self.assertEqual(history_store.entries(path), [])

    def test_document_process_and_cancellation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'input.txt'
            path.write_text('SELECTED DATA', encoding='utf-8')
            self.assertEqual(read_isolated(path), 'SELECTED DATA')
            with self.assertRaisesRegex(RuntimeError, 'отменено'):
                read_isolated(path, lambda: True)
            with self.assertRaisesRegex(RuntimeError, 'время'):
                read_isolated(path, timeout=0)

    def test_document_worker_rejects_broken_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'broken.pdf'
            path.write_bytes(b'not a PDF')
            with self.assertRaises(ValueError):
                read_isolated(path)

    def test_n10_autostart_length(self):
        import windows_startup
        with patch.object(windows_startup.sys,'executable', 'C:/'+'x'*260+'/python.exe'), patch.object(Path,'is_file',return_value=True):
            with self.assertRaisesRegex(RuntimeError, 'слишком длинный'):
                windows_startup.command()


if __name__ == '__main__':
    unittest.main()
