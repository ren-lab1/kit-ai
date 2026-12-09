"""Pure controller regressions; real Qt/Windows remains a separate acceptance gate."""
import hashlib
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import sys

from test_rc4_regressions import kit_method, ROOT
import preferences
sys.path.insert(0, str(ROOT / 'scripts'))
import install_whisper


def scroll_method(name):
    import ast
    source = ROOT / 'client' / 'ui_widgets.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'SmoothChatScroll')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)
    namespace = {}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), str(source), 'exec'), namespace)
    return namespace[name]


class WindowState(unittest.TestCase):
    def test_old_and_malformed_settings_default_to_character_only(self):
        for raw in ({}, {'chat_visible': 'true', 'character_hidden': 1}):
            state = preferences.normalize(raw)
            self.assertFalse(state['chat_visible'])
            self.assertFalse(state['character_hidden'])

    def test_all_four_modes_roundtrip_with_geometry_and_existing_preferences(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'settings.json'
            for chat in (True, False):
                for hidden in (True, False):
                    state = dict(chat_visible=chat, character_hidden=hidden, chat_x=120,
                                 character_y=-100, theme='light', mic='USB')
                    preferences.save(path, state)
                    restored = preferences.load(path)
                    for key, value in state.items():
                        self.assertEqual(restored[key], value)

    def test_restore_chat_before_hiding_character(self):
        calls = []
        widget = SimpleNamespace(prefs={'chat_visible': True, 'character_hidden': True},
                                 show_chat=lambda: calls.append('chat'),
                                 set_character_hidden=lambda hidden: calls.append(hidden))
        kit_method('restore_windows', {})(widget)
        self.assertEqual(calls, ['chat', True])

    def test_hidden_character_without_tray_or_chat_falls_back_to_visible(self):
        widget = SimpleNamespace(quit_pending=False, chat_visible=False, tray=None,
                                 prefs={}, timer=Mock(), hide=Mock(), show=Mock(),
                                 resume_animation=Mock(), update=Mock(), persist_window_preferences=Mock())
        kit_method('set_character_hidden', {})(widget, True)
        self.assertFalse(widget.character_hidden)
        self.assertFalse(widget.prefs['character_hidden'])
        widget.show.assert_called_once()
        widget.hide.assert_not_called()
        widget.persist_window_preferences.assert_called_once()

    def test_hidden_character_with_tray_stays_hidden(self):
        widget = SimpleNamespace(quit_pending=False, chat_visible=False, tray=SimpleNamespace(available=True),
                                 prefs={}, timer=Mock(), hide=Mock(), show=Mock(), persist_window_preferences=Mock())
        kit_method('set_character_hidden', {})(widget, True)
        widget.hide.assert_called_once()
        widget.timer.stop.assert_called_once()
        self.assertTrue(widget.prefs['character_hidden'])


class ScrollState(unittest.TestCase):
    def make_scroll(self, following):
        bar = Mock()
        bar.value.return_value = 240
        bar.maximum.return_value = 1000
        scroll = SimpleNamespace(owner=SimpleNamespace(follow=following), track_chat=True,
                                 target=None, history_offset=None, cancel_scroll=Mock(),
                                 verticalScrollBar=lambda: bar)
        return scroll, bar

    def test_follow_stays_live_when_range_grows(self):
        scroll, bar = self.make_scroll(True)
        sync = scroll_method('sync_history_position')
        sync(scroll)
        bar.setValue.assert_called_with(1000)
        bar.maximum.return_value = 3500
        sync(scroll)
        bar.setValue.assert_called_with(3500)

    def test_reading_offset_survives_temporary_range_reset(self):
        scroll, bar = self.make_scroll(False)
        begin = scroll_method('begin_history_update')
        sync = scroll_method('sync_history_position')
        begin(scroll)
        bar.maximum.return_value = 0
        sync(scroll)
        bar.setValue.assert_called_with(0)
        bar.value.return_value = 0
        begin(scroll)
        bar.maximum.return_value = 1500
        sync(scroll)
        bar.setValue.assert_called_with(240)

    def test_user_scroll_cancels_pending_restore(self):
        scroll, bar = self.make_scroll(False)
        scroll.history_offset = 240
        scroll_method('begin_user_scroll')(scroll)
        scroll_method('sync_history_position')(scroll)
        self.assertIsNone(scroll.history_offset)
        bar.setValue.assert_not_called()

    def test_reply_completion_preserves_follow_and_history(self):
        complete = kit_method('complete', {})
        for follow in (False, True):
            widget = SimpleNamespace(pending_question='question', worker=SimpleNamespace(mode='chat'),
                                     history_rows=[], follow=follow, pending_error=None,
                                     render_history=Mock(), storage_warning='', set_status=Mock())
            complete(widget, 'answer')
            self.assertEqual(widget.follow, follow)
            self.assertEqual(widget.history_rows, [('user','question','chat'), ('assistant','answer','chat')])
            widget.render_history.assert_called_once()

    def test_error_completion_preserves_follow(self):
        widget = SimpleNamespace(follow=True, face=Mock(), render_history=Mock(), chat_status=Mock())
        kit_method('failed', {})(widget, 'offline')
        self.assertTrue(widget.follow)
        self.assertEqual(widget.pending_error, 'Ошибка: offline')


class VoiceAndSetup(unittest.TestCase):
    def test_missing_model_never_starts_recording_and_logs_once(self):
        lookup = Mock(side_effect=RuntimeError('missing model'))
        voice = Mock()
        widget = SimpleNamespace(demo=False, quit_pending=False, history_clearing=False,
                                 reply_in_progress=False, worker=None, voice_notice=Mock(),
                                 resume_animation=Mock())
        method = kit_method('voice_input', {'local_model_path': lookup, 'Voice': voice})
        method(widget)
        method(widget)
        self.assertEqual(lookup.call_count, 2)
        self.assertEqual([x.kwargs['log'] for x in widget.voice_notice.call_args_list], [True, False])
        voice.assert_not_called()
        widget.resume_animation.assert_not_called()

    def test_download_atomic_and_existing_model_untouched(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'models' / 'voice_model_small'
            def download(name, stage):
                self.assertFalse(path.exists())
                (stage / name).write_bytes(name.encode())
                (stage / '.cache').mkdir(exist_ok=True)
            sha = hashlib.sha256(b'model.bin').hexdigest()
            install_whisper.install(path, download, expected_sha256=sha)
            self.assertEqual({p.name for p in path.iterdir()}, set(install_whisper.FILES))
            with self.assertRaises(FileExistsError):
                install_whisper.install(path, Mock(), expected_sha256=sha)
            self.assertEqual((path / 'model.bin').read_bytes(), b'model.bin')

    def test_download_failure_or_bad_hash_never_publishes_partial_model(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'models' / 'voice_model_small'
            def fail(name, stage):
                (stage / name).write_bytes(b'x')
                if name == 'model.bin':
                    raise OSError('network error')
            with self.assertRaises(OSError):
                install_whisper.install(path, fail)
            self.assertFalse(path.exists())
            self.assertEqual(list(path.parent.iterdir()), [])
            with self.assertRaises(RuntimeError):
                install_whisper.install(path, lambda name, stage: (stage / name).write_bytes(b'x'))
            self.assertFalse(path.exists())
            self.assertEqual(list(path.parent.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
