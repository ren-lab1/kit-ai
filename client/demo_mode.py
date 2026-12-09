"""Explicit offline showcase: synthetic replies, separate disposable profile."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QThread, Signal, Qt
from profile_paths import profile_paths
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox


def launch(kit):
    import brain
    import sqlite3

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont('Segoe UI', 10))
    app.setWindowIcon(QIcon(str(Path(__file__).with_name('kit.ico'))))
    identity, data = profile_paths(os.environ['LOCALAPPDATA'], 'demo')
    data.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(identity / 'profile.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None, 'Kit’ AI', 'Демонстрация уже запущена. Проверь системный трей.')
        return 1
    app.aboutToQuit.connect(lock.unlock)
    kit.DATA_ROOT = data
    brain.DB = data / 'demo_history.db'
    widget = kit.Kit(initial_history=[], demo=True)
    class HistoryLoader(QThread):
        loaded = Signal(object)
        def run(self):
            try:
                self.loaded.emit(brain.history_entries(100))
            except (sqlite3.Error, OSError):
                self.loaded.emit([])
    loader = HistoryLoader(widget)
    widget.history_worker = loader
    loader.loaded.connect(widget.demo_history_loaded, Qt.ConnectionType.QueuedConnection)
    loader.start()
    return app.exec()
