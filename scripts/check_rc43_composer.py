"""Native Qt composer gate: no Core, real profile, models or clipboard writes."""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'client'))


def main():
    from PySide6.QtCore import QMimeData, QPoint, QSize, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QVBoxLayout, QHBoxLayout, QWidget, QLabel, QPushButton
    from message_entry import MessageEntry, add_bottom_button
    from ui_widgets import SmoothChatScroll
    from types import SimpleNamespace
    app = QApplication(sys.argv)
    host = QWidget()
    host.setObjectName("composerTestHost")
    host.resize(380, 450)
    layout = QVBoxLayout(host)
    owner = SimpleNamespace(follow=True)
    scroll = SmoothChatScroll(owner)
    owner.scroll_changed = lambda value: setattr(owner, 'follow', value >= scroll.verticalScrollBar().maximum()-8)
    label = QLabel('History')
    label.setMinimumHeight(1600)
    scroll.setWidget(label)
    scroll.setWidgetResizable(True)
    layout.addWidget(scroll, 1)
    editor = MessageEntry()
    editor.setStyleSheet('QTextEdit {font-size:14px; border:1px solid gray; padding:7px 10px;}')
    # Exercise the actual production stylesheet and bottom layout, without
    # importing the Windows application or starting its workers.
    import ast
    from PySide6.QtGui import QColor
    source = Path(__file__).resolve().parents[1] / 'client' / 'kit.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    themes = ast.literal_eval(next(n.value for n in tree.body if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == 'CHAT_THEMES' for t in n.targets)))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Kit')
    style_node = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'style')
    ns = {'ROOT': source.parent}
    exec(compile(ast.Module(body=[style_node], type_ignores=[]), str(source), 'exec'), ns)
    style_owner = SimpleNamespace(prefs={'theme': 'dark'})
    style_owner.chat_colors = lambda: themes[style_owner.prefs['theme']]
    row = QHBoxLayout()
    row.setSpacing(6)
    buttons = []
    for name in ('iconButton', 'iconButton', 'sendButton'):
        button = QPushButton()
        button.setObjectName(name)
        button.setFixedSize(42, 42)
        button.setIconSize(QSize(24, 24))
        buttons.append(button)
    add_bottom_button(row, buttons[0])
    row.addWidget(editor, 1)
    for button in buttons[1:]:
        add_bottom_button(row, button)
    layout.addLayout(row)
    editor.setStyleSheet('')
    def apply_style():
        host.setStyleSheet(ns['style'](style_owner) + '\nQWidget#composerTestHost {background:' + style_owner.chat_colors()['window'] + ';}')
    apply_style()

    def check_buttons():
        for button in buttons:
            assert (button.width(), button.height()) == (42, 42), ('button geometry', button.geometry())
            slot = button.parentWidget()
            assert slot.size() == QSize(42, 42) and button.geometry() == slot.rect(), ('button slot', slot.geometry(), button.geometry())
            assert abs(button.mapTo(host, QPoint(0, 41)).y() - editor.mapTo(host, QPoint(0, editor.height()-1)).y()) <= 1, ('button alignment', slot.geometry(), editor.geometry())
            # Render the whole host to test rounded corners against real background.
            image = host.grab().toImage()
            scale = image.devicePixelRatio()
            origin = button.mapTo(host, button.rect().topLeft())
            def pixel(x, y):
                return image.pixelColor(round((origin.x()+x)*scale), round((origin.y()+y)*scale))
            fill = QColor(style_owner.chat_colors()['button' if button is buttons[-1] else 'tile'])
            def near(a,b):
                return max(abs(a.red()-b.red()),abs(a.green()-b.green()),abs(a.blue()-b.blue())) <= 8
            assert near(pixel(5,21), fill), ('button face missing', button.objectName(), pixel(5,21).name(), fill.name())
            assert not near(pixel(0,0), fill), ('square top corner', button.objectName())
            assert not near(pixel(0,41), fill), ('square bottom corner', button.objectName())
    sends = []
    editor.returnPressed.connect(lambda: sends.append(editor.text()))
    host.show()
    editor.setFocus()

    def until(check, description, timeout=4):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if check():
                return
            QTest.qWait(20)
        raise AssertionError(description)

    QTest.qWait(250)
    base = editor.height()
    bottom = editor.geometry().bottom()
    # No hover/focus state during pixel sampling.
    from PySide6.QtGui import QCursor
    QCursor.setPos(host.mapToGlobal(host.rect().topLeft()))
    for theme in ('light', 'dark'):
        style_owner.prefs['theme'] = theme
        apply_style()
        QTest.qWait(250)
        check_buttons()
    assert base == editor.MIN_HEIGHT, ('initial height', base)
    bar = scroll.verticalScrollBar()
    bar.setValue(bar.maximum())
    QTest.keyClicks(editor, 'First line')
    QTest.keyClick(editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    QTest.keyClicks(editor, 'Second line')
    assert editor.text() == 'First line\nSecond line', repr(editor.text())
    assert sends == []
    until(lambda: editor.height() > base, 'multiline growth')
    QTest.qWait(250)
    assert editor.geometry().bottom() == bottom, 'composer did not grow upward'
    check_buttons()
    assert bar.value() >= bar.maximum()-8, 'bottom follow lost on growth'
    QTest.keyClick(editor, Qt.Key.Key_Return)
    assert sends == ['First line\nSecond line'], sends
    editor.clear()
    until(lambda: editor.height() == base, 'clear did not shrink')
    QTest.qWait(200)
    assert bar.value() >= bar.maximum()-8, 'bottom follow lost on shrink'
    check_buttons()
    scroll.begin_user_scroll()
    bar.setValue(250)
    reading = bar.value()
    plain = QMimeData()
    plain.setText('Первая строка\n\n<literal>\n' + 'x'*600)
    plain.setHtml('<b>not the actual text</b>')
    editor.insertFromMimeData(plain)
    assert editor.text() == plain.text(), 'plain multiline paste changed text'
    until(lambda: editor.height() == editor.MAX_HEIGHT, 'long line did not wrap/cap')
    until(lambda: editor.verticalScrollBar().maximum() > 0, 'long draft cannot scroll')
    assert editor.horizontalScrollBar().maximum() == 0, 'horizontal overflow'
    QTest.qWait(250)
    check_buttons()
    for theme in ('light', 'dark'):
        style_owner.prefs['theme'] = theme
        apply_style()
        QTest.qWait(250)
        check_buttons()
    assert not owner.follow and abs(bar.value()-reading) <= 8, 'manual reading moved'
    editor.setText('saved voice\n<literal>')
    assert editor.text() == 'saved voice\n<literal>', 'voice draft changed'
    QTest.keyClick(editor, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)
    assert sends[-1] == editor.text() and len(sends) == 2, 'keypad Enter'
    editor.setReadOnly(True)
    QTest.keyClick(editor, Qt.Key.Key_Return)
    assert len(sends) == 2, 'read-only composer sent'
    editor.setReadOnly(False)
    editor.clear()
    until(lambda: editor.height() == base, 'final shrink')
    check_buttons()
    host.close()
    print('RC4.3.2 COMPOSER OK: full-size rounded buttons in both themes; keys, wrapping, paste, voice draft, height, bottom follow, manual reading')


if __name__ == '__main__':
    main()
