"""Optional Windows demo-only Qt lifecycle check, not a compositor FPS benchmark."""
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'client'))


def main():
    if sys.platform != 'win32':
        raise SystemExit('Windows GUI check required')
    from PySide6.QtCore import QCoreApplication, QEvent, QPropertyAnimation, QTimer
    from PySide6.QtWidgets import QApplication, QDialog
    from PySide6.QtTest import QTest
    import kit
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix='kit-ui-check-') as tmp:
        kit.DATA_ROOT = Path(tmp)
        widget = kit.Kit(initial_history=[], demo=True)
        widget.show()
        widget.show_chat()
        QTest.qWait(250)
        start = time.monotonic()
        for _ in range(100):
            widget.hide_chat()
            widget.show_chat()
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QTest.qWait(250)
        fades = [x for x in widget.findChildren(QPropertyAnimation)
                 if x.propertyName() == b'windowOpacity']
        assert len(fades) <= 1, f'Unexpected live fade objects: {len(fades)}'
        assert widget.dialog.isVisible() and widget.chat_visible
        from full_answer import show
        from PySide6.QtCore import QUrl
        initial_dialogs = len(widget.dialog.findChildren(QDialog))
        widget.code_items['/rc4-test'] = ('Test.txt', 'x' * 20000)
        for _ in range(50):
            QTimer.singleShot(0, lambda: app.activeModalWidget().accept())
            show(widget, 'Синтетический ответ ' * 2000)
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            QTimer.singleShot(0, lambda: app.activeModalWidget().accept())
            widget.open_link(QUrl('kit-open:/rc4-test'))
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert len(widget.dialog.findChildren(QDialog)) == initial_dialogs, 'Viewer lifetime regression'
        print('VIEWER LIFECYCLE OK: 50 full-answer and 50 code viewers')
        widget.hide_chat()
        QTest.qWait(250)
        assert not widget.dialog.isVisible() and not widget.chat_visible
        print(f'UI LIFECYCLE OK: 100 cycles, {len(fades)} fade object(s), {time.monotonic()-start:.3f}s')
        widget.dialog.hide()
        widget.timer.stop()
        widget.hide()
    return 0


if __name__ == '__main__':
    sys.exit(main())
