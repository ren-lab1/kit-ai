"""Explicit full-text viewer for unusually large messages, preserving code export."""
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog,
                               QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout)
from codefiles import blocks


def show(kit, text):
    dialog = QDialog(kit.dialog)
    dialog.setObjectName('codeViewer')
    dialog.setWindowTitle('Полный текст')
    dialog.resize(640, 520)
    layout = QVBoxLayout(dialog)
    editor = QPlainTextEdit(dialog)
    editor.setReadOnly(True)
    editor.setFont(QFont('Segoe UI', 10))
    editor.setPlainText(text)
    layout.addWidget(editor)
    snippets = [(name, code) for _, name, code in blocks(text)]
    choice = QComboBox()
    choice.addItem('Весь ответ', -1)
    for i, (name, _) in enumerate(snippets):
        choice.addItem(name, i)
    layout.addWidget(QLabel('Выбери текст или отдельный блок кода:'))
    layout.addWidget(choice)
    row = QHBoxLayout()
    copy = QPushButton('Копировать')
    save = QPushButton('Сохранить')
    close = QPushButton('Закрыть')
    def selected():
        index = choice.currentData()
        return ('Ответ.txt', text) if index == -1 else snippets[index]
    def export():
        name, value = selected()
        path, _ = QFileDialog.getSaveFileName(dialog, 'Сохранить файл', name)
        if path:
            kit.export_text(path, value)
    copy.clicked.connect(lambda: QApplication.clipboard().setText(selected()[1]))
    save.clicked.connect(export)
    close.clicked.connect(dialog.accept)
    for button in (copy, save, close):
        row.addWidget(button)
    layout.addLayout(row)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
