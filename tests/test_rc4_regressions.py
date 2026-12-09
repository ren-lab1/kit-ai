"""RC3 findings: exercise actual backend and isolated controller methods.

Qt modal scheduling and Windows filesystem/shortcut behavior remain native gates.
"""
import ast
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'client'))
sys.path.insert(0, str(ROOT / 'installer'))
from atomic_export import export_text, path_key
from enrollment import enroll
from kit_activation_client import ActivationError
from install_backend import install, manifest_for, uninstall, removal_pending, _removal_paths
from lifecycle import history_can_clear


def kit_method(name, namespace):
    tree = ast.parse((ROOT / 'client' / 'kit.py').read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'Kit')
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)
    code = ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[]))
    exec(compile(code, str(ROOT / 'client' / 'kit.py'), 'exec'), namespace)
    return namespace[name]


def welcome_method(name, namespace):
    tree = ast.parse((ROOT / 'client' / 'kit_participant_first_run.py').read_text(encoding='utf-8'))
    cls = next(node for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and node.name == 'Welcome')
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)
    code = ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[]))
    exec(compile(code, str(ROOT / 'client' / 'kit_participant_first_run.py'), 'exec'), namespace)
    return namespace[name]


class ActivationContract(unittest.TestCase):
    def test_r01_first_enrollment_legacy_status_fails_then_resume_without_register(self):
        store, api = Mock(), Mock()
        store.receipt.return_value = None
        api.register.return_value = (201, 'account-test', 'synthetic-token')
        api.status.return_value = {'account_id': 'account-test'}
        registered = Mock()
        with self.assertRaises(ActivationError) as error:
            enroll(store, api, 'v2', ('Test', 'x@example.test'), on_registered=registered)
        registered.assert_called_once()
        self.assertEqual(error.exception.code, 'terms_config_mismatch')
        receipt = store.save_receipt.call_args.args[0]
        store.receipt.return_value = receipt
        api.reset_mock()
        api.status.return_value = {'account_id': 'account-test', 'terms_version': 'v2'}
        self.assertEqual(enroll(store, api, 'v2'), receipt)
        api.register.assert_not_called()
        store.save_receipt.assert_called_once()

    def test_r01_revoked_or_different_account_is_not_accepted(self):
        store, api = Mock(), Mock()
        store.receipt.return_value = {'account_id':'a', 'token':'test', 'terms':'v2'}
        api.status.side_effect = ActivationError('access_revoked')
        with self.assertRaises(ActivationError) as error:
            enroll(store, api, 'v2')
        self.assertEqual(error.exception.code, 'access_revoked')
        api.status.side_effect = None
        api.status.return_value = {'account_id':'b', 'terms_version':'v2'}
        with self.assertRaisesRegex(RuntimeError, 'другой аккаунт'):
            enroll(store, api, 'v2')
        api.register.assert_not_called()

    def test_r01_first_run_button_retries_existing_access_after_registration(self):
        previous_worker = Mock(error='synthetic connection failure', code=None, resume_available=True)
        widget = SimpleNamespace(worker=previous_worker, retry_resume=False, document_open=False,
                                 welcome_page=Mock(), launch=Mock(), name=Mock(), email=Mock(),
                                 accepted=Mock(), preview_notice=Mock(), checked=Mock())
        welcome_method('checked', {})(widget)
        self.assertTrue(widget.retry_resume)
        widget.launch.setText.assert_called_with('Повторить подключение')
        widget.name.setEnabled.assert_called_with(False)
        factory = Mock()
        form_check = Mock(return_value=False)
        welcome_method('start_jump', {'Worker': factory, 'valid_form': form_check, 'staging': True})(widget)
        factory.assert_called_once_with(widget, None)
        form_check.assert_not_called()
        factory.return_value.start.assert_called_once()


class RemovalRecovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.payload = self.root / 'payload'
        self.payload.mkdir()
        (self.payload / 'KitAIDemo.exe').write_bytes(b'synthetic')
        (self.payload / 'asset.txt').write_bytes(b'asset')
        self.target = self.root / 'programs' / 'Kit AI Demo'
        self.manifest = manifest_for(self.payload)
        install(self.payload, self.target, self.manifest)

    def test_r02_partial_remove_is_resumable_even_without_marker(self):
        journal, trash = _removal_paths(self.target)
        callback = Mock()
        def partial_failure(path):
            (Path(path) / 'kit-demo-install.json').unlink()
            (Path(path) / 'asset.txt').unlink()
            raise PermissionError('synthetic locked file')
        with patch('install_backend.shutil.rmtree', side_effect=partial_failure):
            result = uninstall(self.target, remove_shortcuts=callback)
        self.assertTrue(result.cleanup_pending)
        self.assertFalse(self.target.exists())
        self.assertTrue(journal.exists() and trash.exists())
        callback.assert_called_once()
        with self.assertRaises(ValueError):
            install(self.payload, self.target, self.manifest)
        self.assertEqual(uninstall(self.target, remove_shortcuts=callback).cleanup_pending, False)
        self.assertFalse(removal_pending(self.target))
        self.assertEqual(callback.call_count, 2)
        install(self.payload, self.target, self.manifest)
        self.assertTrue(self.target.exists())

    def test_r02_failed_shortcuts_cleanup_survives_restart(self):
        callback = Mock(side_effect=PermissionError('locked shortcut'))
        result = uninstall(self.target, remove_shortcuts=callback)
        self.assertTrue(result.shortcuts_pending)
        self.assertFalse(self.target.exists())
        self.assertTrue(removal_pending(self.target))
        callback.side_effect = None
        self.assertFalse(uninstall(self.target, remove_shortcuts=callback).shortcuts_pending)
        self.assertFalse(removal_pending(self.target))

    def test_r02_foreign_files_in_quarantine_not_removed(self):
        with patch('install_backend.shutil.rmtree', side_effect=PermissionError('locked')):
            self.assertTrue(uninstall(self.target).cleanup_pending)
        _, trash = _removal_paths(self.target)
        other = trash / 'user-owned.txt'
        other.write_bytes(b'keep')
        with self.assertRaises(ValueError):
            uninstall(self.target)
        self.assertEqual(other.read_bytes(), b'keep')

    def test_r02_failure_before_commit_preserves_installation_and_retry(self):
        with patch('install_backend.Path.rename', side_effect=PermissionError('in use')):
            with self.assertRaises(PermissionError):
                uninstall(self.target)
        self.assertTrue(self.target.exists())
        self.assertTrue(removal_pending(self.target))
        self.assertFalse(uninstall(self.target).cleanup_pending)
        self.assertFalse(removal_pending(self.target))

    def test_r02_unknown_quarantine_is_not_deleted(self):
        _, trash = _removal_paths(self.target)
        trash.mkdir()
        (trash / 'data').write_bytes(b'not ours')
        with self.assertRaises(ValueError):
            uninstall(self.target)
        self.assertEqual((trash / 'data').read_bytes(), b'not ours')
        self.assertTrue(self.target.exists())


class ControllerAndExport(unittest.TestCase):
    def widget(self):
        return SimpleNamespace(quit_pending=False, history_clearing=False, reply_in_progress=False,
                               worker=None, voice_worker=None, dialog=None, set_status=Mock(),
                               local_io=Mock(), export_paths=set())

    def test_r04_guard_covers_active_and_finished_but_queued_workers(self):
        widget = self.widget()
        self.assertTrue(history_can_clear(widget))
        for name in ('worker', 'voice_worker'):
            setattr(widget, name, SimpleNamespace(isRunning=lambda: False))
            self.assertFalse(history_can_clear(widget), name)
            setattr(widget, name, None)
        widget.reply_in_progress = True
        self.assertFalse(history_can_clear(widget))

    def test_r04_reservation_is_set_before_modal_and_released_on_cancel(self):
        widget = self.widget()
        reply = kit_method('reply', {})
        widget._reply = kit_method('_reply', {}).__get__(widget)
        def inside_modal(*args):
            self.assertTrue(widget.history_clearing)
            self.assertFalse(history_can_clear(widget))
            reply(widget)
            widget.set_status.assert_called_with('Удаляю историю…')
            return 0
        box = SimpleNamespace(question=inside_modal, StandardButton=SimpleNamespace(Yes=1))
        clear = kit_method('clear_history', {'QMessageBox': box})
        clear(widget)
        self.assertFalse(widget.history_clearing)
        self.assertFalse(widget.reply_in_progress)
        widget.local_io.submit.assert_not_called()

    def test_r04_modal_quit_cannot_schedule_clear(self):
        widget = self.widget()
        def during_quit(*args):
            widget.quit_pending = True
            return 1
        box = SimpleNamespace(question=during_quit, StandardButton=SimpleNamespace(Yes=1))
        kit_method('clear_history', {'QMessageBox': box})(widget)
        widget.local_io.submit.assert_not_called()
        self.assertFalse(widget.history_clearing)

    def test_r04_clear_reservation_held_until_io_completion(self):
        widget = self.widget()
        widget.render_history = Mock()
        widget.history_rows = [('user', 'old', 'chat')]
        box = SimpleNamespace(question=lambda *_: 1, StandardButton=SimpleNamespace(Yes=1))
        brain = SimpleNamespace(DB=Path('not-used.db'))
        storage = SimpleNamespace(clear=Mock())
        with patch.dict(sys.modules, {'brain': brain, 'history_store': storage}):
            kit_method('clear_history', {'QMessageBox': box})(widget)
        self.assertTrue(widget.history_clearing)
        _, task, success, failure = widget.local_io.submit.call_args.args
        task()
        storage.clear.assert_called_once_with(brain.DB)
        self.assertTrue(widget.history_clearing)
        success()
        self.assertFalse(widget.history_clearing)
        self.assertEqual(widget.history_rows, [])

    def test_r05_atomic_write_success_and_replace_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'ответ.txt'
            target.write_bytes(b'old')
            with patch('atomic_export.os.replace', side_effect=PermissionError('locked')):
                with self.assertRaises(PermissionError):
                    export_text(target, 'новый ответ')
            self.assertEqual(target.read_bytes(), b'old')
            self.assertEqual(list(Path(tmp).iterdir()), [target])
            with patch('atomic_export.os.fsync', side_effect=OSError('disk error')):
                with self.assertRaises(OSError):
                    export_text(target, 'новый ответ')
            self.assertEqual(target.read_bytes(), b'old')
            self.assertEqual(list(Path(tmp).iterdir()), [target])
            export_text(target, 'новый ответ')
            self.assertEqual(target.read_text(encoding='utf-8'), 'новый ответ')

    def test_r05_duplicate_export_is_not_queued_and_failure_releases_key(self):
        widget = self.widget()
        method = kit_method('export_text', {})
        path = str(Path(tempfile.gettempdir()) / 'synthetic-rc4.txt')
        method(widget, path, 'first')
        method(widget, os.path.join(os.path.dirname(path), '.', os.path.basename(path)), 'second')
        widget.local_io.submit.assert_called_once()
        self.assertIn(path_key(path), widget.export_paths)
        widget.local_io.submit.call_args.args[3](OSError('synthetic'))
        self.assertNotIn(path_key(path), widget.export_paths)
        method(widget, path, 'third')
        self.assertEqual(widget.local_io.submit.call_count, 2)

    def test_r03_viewers_have_finally_cleanup(self):
        # Structural regression check only; actual Qt object count is separate.
        for path, variable in [('full_answer.py', 'dialog'), ('kit.py', 'viewer')]:
            tree = ast.parse((ROOT / 'client' / path).read_text(encoding='utf-8'))
            def calls(nodes, attribute):
                return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                           and isinstance(n.func.value, ast.Name) and n.func.value.id == variable
                           and n.func.attr == attribute for node in nodes for n in ast.walk(node))
            self.assertTrue(any(calls(n.body, 'exec') and calls(n.finalbody, 'deleteLater')
                                for n in ast.walk(tree) if isinstance(n, ast.Try)), path)
