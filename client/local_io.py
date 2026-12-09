"""Small serialized queue for local I/O, with completion on the Qt GUI thread."""
from collections import deque
from PySide6.QtCore import QObject, QThread, Slot


class _Job(QThread):
    def __init__(self, task, parent):
        super().__init__(parent)
        self.task = task
        self.error = None

    def run(self):
        try:
            self.task()
        except Exception as error:
            self.error = error


class LocalIO(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self.queue = deque()
        self.worker = None

    @property
    def busy(self):
        return self.worker is not None or bool(self.queue)

    def submit(self, kind, task, success=lambda: None, failure=lambda _: None):
        if kind == 'settings':
            self.queue = deque(item for item in self.queue if item[0] != kind)
        self.queue.append((kind, task, success, failure))
        self._start_next()

    def _start_next(self):
        if self.worker is None and self.queue:
            _, task, self.success, self.failure = self.queue.popleft()
            self.worker = _Job(task, self)
            self.worker.finished.connect(self._finished)
            self.worker.start()

    @Slot()
    def _finished(self):
        worker, self.worker = self.worker, None
        worker.deleteLater()
        try:
            if worker.error is None:
                self.success()
            else:
                self.failure(worker.error)
        finally:
            self._start_next()
