"""Plain-text chat composer. Height changes only while the draft is edited."""
from math import ceil
from PySide6.QtCore import QEasingCurve, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QTextCursor, QTextOption
from PySide6.QtWidgets import QSizePolicy, QTextEdit, QVBoxLayout, QWidget


def add_bottom_button(row, button):
    """Use a fixed-size slot so QSS cannot shrink a native button layout item.

    Qt's stylesheet polish can reset a button's minimum height to its CSS
    min-height. Do not let a layout negotiate the button's geometry afterward.
    Only the neutral slot participates in the growing composer row.
    """
    slot = QWidget()
    slot.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect, True)
    slot.setFixedSize(button.size())
    button.setParent(slot)
    button.setGeometry(slot.rect())
    button.show()
    column = QVBoxLayout()
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(0)
    column.addStretch(1)
    column.addWidget(slot)
    row.addLayout(column)


class MessageEntry(QTextEdit):
    """Enter sends; Shift+Enter edits. Keep the controller's draft API stable."""
    returnPressed = Signal()
    MIN_HEIGHT = 42
    MAX_HEIGHT = 156

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('messageEntry')
        self.setAcceptRichText(False)
        self.setTabChangesFocus(True)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.document().setDocumentMargin(2)
        self.setMinimumWidth(60)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(self.MIN_HEIGHT)
        self._composing = False
        self._target = self.MIN_HEIGHT
        self._measure_timer = QTimer(self)
        self._measure_timer.setSingleShot(True)
        self._measure_timer.timeout.connect(self._measure)
        self._motion = QVariantAnimation(self)
        self._motion.setDuration(145)
        self._motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._motion.valueChanged.connect(self._apply_height)
        self.document().documentLayout().documentSizeChanged.connect(self._schedule_measure)
        self.textChanged.connect(self._schedule_measure)
        self._schedule_measure()

    def text(self):
        return self.toPlainText()

    def setText(self, text):
        # Voice previews and restored drafts must never be interpreted as HTML.
        self.setPlainText(text)
        self.moveCursor(QTextCursor.MoveOperation.End)

    def insertFromMimeData(self, source):
        if source.hasText():
            self.insertPlainText(source.text())

    def inputMethodEvent(self, event):
        self._composing = bool(event.preeditString())
        super().inputMethodEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not self._composing:
            modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            if modifiers == Qt.KeyboardModifier.NoModifier:
                event.accept()
                if not event.isAutoRepeat() and not self.isReadOnly() and self.isEnabled():
                    self.returnPressed.emit()
                return
            if modifiers == Qt.KeyboardModifier.ShiftModifier and not self.isReadOnly():
                self.insertPlainText('\n')
                event.accept()
                return
        super().keyPressEvent(event)

    def _schedule_measure(self, *_):
        if not self._measure_timer.isActive():
            self._measure_timer.start(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_measure_timer') and event.size().width() != event.oldSize().width():
            self._schedule_measure()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, '_measure_timer'):
            self._schedule_measure()

    def _measure(self):
        # Qt already laid out the wrapped text, including explicit newlines.
        # Use the actual frame/padding rather than guessing font pixel metrics.
        extra = max(0, self.height() - self.viewport().height())
        target = max(self.MIN_HEIGHT, min(self.MAX_HEIGHT,
                     ceil(self.document().size().height()) + extra))
        if target == self._target:
            return
        self._target = target
        self._motion.stop()
        if not self.isVisible():
            self._apply_height(target)
            return
        self._motion.setStartValue(self.height())
        self._motion.setEndValue(target)
        self._motion.start()

    def _apply_height(self, value):
        height = int(value)
        if height != self.height():
            self.setFixedHeight(height)
            if self.hasFocus():
                self.ensureCursorVisible()
