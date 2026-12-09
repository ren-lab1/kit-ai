import ast
import unittest
from test_rc4_regressions import ROOT, kit_method
from codefiles import render
from types import SimpleNamespace
from unittest.mock import Mock


class ComposerContract(unittest.TestCase):
    def test_controller_preserves_voice_draft_api(self):
        entry = Mock()
        worker = SimpleNamespace(cancelled=False)
        widget = SimpleNamespace(voice_worker=worker, entry=entry)
        text = 'first\n\nsecond <literal>'
        kit_method('voice_preview', {})(widget, text)
        entry.setText.assert_called_once_with(text)

    def test_safe_renderer_preserves_multiline_message(self):
        result = render('first\nsecond\n\n<literal>', lambda *_: '0', '#fff', '#111')
        self.assertIn('first<br>second', result)
        self.assertIn('&lt;literal&gt;', result)
        self.assertEqual(result.count('<p '), 2)

    def test_composer_integrates_without_replacing_send_handler(self):
        tree = ast.parse((ROOT / 'client' / 'kit.py').read_text(encoding='utf-8'))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'chat')
        source = ast.unparse(method)
        self.assertIn('self.entry = MessageEntry()', source)
        self.assertIn('self.entry.returnPressed.connect(self.reply)', source)
        self.assertIn('self.entry.installEventFilter(self)', source)
        self.assertIn('self.entry.setPlaceholderText(', source)

    def test_composer_buttons_use_full_widget_rectangle(self):
        tree = ast.parse((ROOT / 'client' / 'kit.py').read_text(encoding='utf-8'))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'chat')
        source = ast.unparse(method)
        for name in ('attach', 'mic', 'send'):
            self.assertIn(f'add_bottom_button(bottom, self.{name})', source)
            self.assertNotIn(f'bottom.addWidget(self.{name},', source)
        entry = ast.parse((ROOT / 'client' / 'message_entry.py').read_text(encoding='utf-8'))
        helper = next(n for n in entry.body if isinstance(n, ast.FunctionDef) and n.name == 'add_bottom_button')
        source = ast.unparse(helper)
        self.assertIn('WA_LayoutUsesWidgetRect', source)
        self.assertIn('column.addStretch(1)', source)
        self.assertIn('slot.setFixedSize(button.size())', source)
        self.assertIn('button.setParent(slot)', source)
        self.assertIn('button.setGeometry(slot.rect())', source)
        self.assertIn('column.addWidget(slot)', source)
        self.assertNotIn('column.addWidget(button)', source)
