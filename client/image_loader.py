"""Decode and scale local attachments without blocking the GUI thread."""
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QImageReader


class ImageLoader(QThread):
    loaded = Signal(object)
    failed = Signal(str)

    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.source = source

    def run(self):
        try:
            if self.isInterruptionRequested():
                return
            if isinstance(self.source, str):
                reader = QImageReader(self.source)
                reader.setAutoTransform(True)
                size = reader.size()
                if not size.isValid() or size.width() * size.height() > 40_000_000:
                    raise ValueError('Изображение слишком большое или не читается.')
                if max(size.width(), size.height()) > 2560:
                    reader.setScaledSize(size.scaled(2560, 2560, Qt.AspectRatioMode.KeepAspectRatio))
                image = reader.read()
            else:
                image = self.source
            if image.isNull():
                raise ValueError('Не удалось открыть фото.')
            if max(image.width(), image.height()) > 2560:
                image = image.scaled(2560, 2560, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
            if not self.isInterruptionRequested():
                self.loaded.emit(image)
        except (ValueError, RuntimeError) as error:
            self.failed.emit(str(error))
