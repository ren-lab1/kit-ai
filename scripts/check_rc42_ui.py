"""Native Windows regression check using temporary settings and synthetic history.

No enrollment, SSH, Core, Ollama or actual user history. Tray availability is
simulated to exercise all four states; actual tray accessibility is a manual gate.
"""
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'client'))


def main():
    if sys.platform != 'win32':
        raise SystemExit('Native Windows Qt check required.')
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    import kit
    import preferences
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    def until(check, description, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if check():
                return
            QTest.qWait(25)
        raise AssertionError(description)

    def destroy(widget):
        # Do not let test cleanup change persisted visibility or quit the app.
        widget.quit_pending = True
        widget.timer.stop()
        if widget.dialog is not None:
            widget.dialog.hide()
            widget.dialog.deleteLater()
        widget.hide()
        until(lambda: not widget.local_io.busy, 'settings I/O did not drain')
        widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()

    with tempfile.TemporaryDirectory(prefix='kit-rc42-ui-') as tmp:
        kit.DATA_ROOT = Path(tmp)
        settings = kit.DATA_ROOT / 'kit_settings.json'
        rows = [(role, (f'Message {index} {role}. ' * 35), 'chat')
                for index in range(12) for role in ('user', 'assistant')]
        for chat, hidden in ((False, False), (True, False), (True, True), (False, True)):
            preferences.save(settings, {'chat_visible': chat, 'character_hidden': hidden})
            widget = kit.Kit(initial_history=rows, demo=True)
            widget.tray = SimpleNamespace(available=True)
            try:
                widget.restore_windows()
                QTest.qWait(300)
                assert widget.isVisible() == (not hidden), (chat, hidden, 'character')
                assert widget.chat_visible == chat, (chat, hidden, 'chat state')
                assert bool(widget.dialog is not None and widget.dialog.isVisible()) == chat, (chat, hidden, 'chat visibility')
                until(lambda: not widget.local_io.busy, 'settings I/O did not drain')
                restored = preferences.load(settings)
                assert (restored['chat_visible'], restored['character_hidden']) == (chat, hidden)
                if chat and not hidden:
                    until(lambda: not widget._history_rendering and widget.log.verticalScrollBar().maximum() > 0,
                          'history layout did not complete')
                    bar = widget.log.verticalScrollBar()
                    until(lambda: bar.value() >= bar.maximum()-8, 'initial bottom follow')
                    widget.pending_question = 'Synthetic question'
                    widget.complete('Long answer. ' * 500)
                    until(lambda: not widget._history_rendering, 'answer layout')
                    QTest.qWait(150)
                    assert bar.value() >= bar.maximum()-8, ('answer bottom', bar.value(), bar.maximum())
                    widget.log.begin_user_scroll()
                    bar.setValue(min(300, bar.maximum()//3))
                    widget.scroll_changed(bar.value())
                    position = bar.value()
                    widget.pending_question = 'Another question'
                    widget.complete('Another long answer. ' * 200)
                    until(lambda: not widget._history_rendering, 'second answer layout')
                    QTest.qWait(150)
                    assert abs(bar.value()-position) <= 8, ('manual reading', position, bar.value())
                    widget.dialog.close()
                    until(lambda: not widget.local_io.busy, 'close did not persist')
                    assert not preferences.load(settings)['chat_visible']
            finally:
                destroy(widget)
        # Both hidden must not make the application unreachable without tray.
        preferences.save(settings, {'chat_visible': False, 'character_hidden': True})
        widget = kit.Kit(initial_history=[], demo=True)
        try:
            widget.restore_windows()
            assert widget.isVisible() and not widget.character_hidden
        finally:
            destroy(widget)
    print('RC4.2 UI OK: four modes, fallback, bottom follow, manual reading and close persistence')
    return 0


if __name__ == '__main__':
    sys.exit(main())
