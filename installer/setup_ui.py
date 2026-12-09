"""Qt installer for a separately built private demo payload (Windows only)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

from PySide6.QtCore import QThread, Signal, Qt, QPropertyAnimation, QEasingCurve, QLockFile
from PySide6.QtGui import QFont, QIcon, QPixmap, QGuiApplication
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QGraphicsOpacityEffect,
                               QLabel, QPushButton, QProgressBar, QVBoxLayout, QHBoxLayout,
                               QStackedWidget, QWidget, QMessageBox)
from install_backend import install, uninstall, removal_pending, APP
from shortcuts import manage

ROOT = Path(__file__).resolve().parent


class InstallJob(QThread):
    progress = Signal(int)
    def __init__(self, target, remove=False, desktop=False, parent=None):
        super().__init__(parent)
        self.target, self.remove = target, remove
        self.desktop = desktop
        self.warning = None
        self.cancel_flag = threading.Event()
        self.error = None
        self.pending_cleanup = False
    def run(self):
        try:
            if self.remove:
                result = uninstall(self.target, remove_shortcuts=lambda:manage(self.target / APP, remove=True))
                self.pending_cleanup = result.cleanup_pending or result.shortcuts_pending
                if self.pending_cleanup:
                    self.warning = 'Демо удалено из рабочего каталога. Осталась очистка файлов или ярлыков. Закрой приложения и повтори очистку.'
                elif result.foreign_shortcuts_preserved:
                    self.warning = 'Чужие одноимённые ярлыки оставлены без изменений.'
                return
            else:
                manifest = json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8'))
                install(ROOT / 'payload', self.target, manifest,
                        progress=lambda n, total: self.progress.emit(min(99,int(100*n/max(1,total)))),
                        cancelled=self.cancel_flag.is_set)
            try:
                if manage(self.target / APP, desktop=self.desktop):
                    self.warning = 'Чужие одноимённые ярлыки оставлены без изменений. Демо можно запустить из установщика.'
            except (OSError, subprocess.SubprocessError):
                self.warning = "Операция выполнена, но не все ярлыки обновлены."
        except Exception as error:
            self.error = str(error)


class Setup(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Kit’ AI — установка демо')
        self.setMinimumSize(470, 380)
        self.resize(540, 430)
        self.setWindowIcon(QIcon(str(ROOT / 'kit.ico')))
        self.target = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'Kit AI Demo'
        self.job = None
        self.remove = self.target.exists() or removal_pending(self.target)
        self.dark = QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        top = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(str(ROOT / 'kit.ico')).scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        top.addWidget(logo)
        brand = QLabel('Kit’ AI')
        brand.setObjectName('brand')
        top.addWidget(brand,1)
        theme = QPushButton('Светлая / тёмная')
        theme.clicked.connect(self.toggle_theme)
        top.addWidget(theme)
        layout.addLayout(top)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages,1)
        welcome = QWidget()
        box = QVBoxLayout(welcome)
        title = QLabel('Добро пожаловать' if not self.remove else 'Управление установкой')
        title.setObjectName('heading')
        box.addWidget(title)
        desc = QLabel('Автономная демонстрация Kit’ AI. Без Core, учётных данных и моделей.' if not self.remove else 'Можно удалить установленное демо. История и настройки сохраняются отдельно.')
        desc.setWordWrap(True)
        box.addWidget(desc)
        path = QLabel(str(self.target))
        path.setWordWrap(True)
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        path.setObjectName('path')
        box.addWidget(path)
        self.desktop=QCheckBox('Создать ярлык на рабочем столе')
        self.desktop.setChecked(True)
        self.desktop.setVisible(not self.remove)
        box.addWidget(self.desktop)
        box.addStretch()
        self.pages.addWidget(welcome)
        progress_page = QWidget()
        box = QVBoxLayout(progress_page)
        self.status = QLabel('Проверяю и копирую файлы…')
        self.status.setObjectName('heading')
        box.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0,100)
        box.addWidget(self.progress)
        self.detail = QLabel('Установка не требует доступа к интернету.')
        self.detail.setWordWrap(True)
        box.addWidget(self.detail)
        box.addStretch()
        self.pages.addWidget(progress_page)
        row = QHBoxLayout()
        self.cancel = QPushButton('Закрыть')
        self.cancel.clicked.connect(self.cancel_or_close)
        row.addWidget(self.cancel)
        self.primary = QPushButton('Удалить демо' if self.remove else 'Установить демо')
        self.primary.setObjectName('primary')
        self.primary.clicked.connect(self.start)
        row.addWidget(self.primary,1)
        layout.addLayout(row)
        self.apply_theme()
    def toggle_theme(self):
        self.dark = not self.dark
        self.apply_theme()
    def apply_theme(self):
        bg, panel, text, line, hover = ('#1B1C1E','#292A2C','#FAF9F6','#535457','#414245') if self.dark else ('#FAF9F6','#EEECE8','#232426','#A9A8A4','#D8D6D2')
        self.setStyleSheet(f'''QDialog {{background:{bg};}} QWidget {{color:{text};font-family:"Segoe UI";font-size:14px;}}
        QLabel#brand {{font-size:22px;font-weight:600;}} QLabel#heading {{font-size:24px;font-weight:600;}}
        QLabel#path {{background:{panel};border:1px solid {line};border-radius:12px;padding:12px;}}
        QPushButton {{background:{panel};border:1px solid {line};border-radius:12px;padding:11px;}}
        QPushButton:hover {{background:{hover};}} QPushButton:focus {{border:2px solid {text};}}
        QPushButton#primary {{background:{text};color:{bg};font-weight:600;}}
        QPushButton:disabled {{color:{line};background:{panel};}}
        QProgressBar {{border:1px solid {line};border-radius:7px;background:{panel};min-height:18px;text-align:center;}}
        QProgressBar::chunk {{background:{line};border-radius:6px;}}''')
    def page(self, index):
        self.pages.setCurrentIndex(index)
        if hasattr(self, 'fade'):
            self.fade.stop()
            self.fade.deleteLater()
        effect = QGraphicsOpacityEffect(self.pages)
        self.pages.setGraphicsEffect(effect)
        self.fade = QPropertyAnimation(effect,b'opacity',self)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.setDuration(220)
        self.fade.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.fade.start()
    def start(self):
        if self.job is not None:
            return
        self.page(1)
        self.primary.setEnabled(False)
        self.cancel.setText('Отменить' if not self.remove else 'Закрыть')
        self.cancel.setEnabled(not self.remove)
        if self.remove:
            self.status.setText('Удаляю демонстрацию…')
            self.progress.setRange(0,0)
        self.job = InstallJob(self.target,self.remove,self.desktop.isChecked(),self)
        self.job.progress.connect(self.progress.setValue)
        self.job.finished.connect(self.finished)
        self.job.start()
    def finished(self):
        job,self.job=self.job,None
        self.progress.setRange(0,100)
        self.cancel.setEnabled(True)
        self.cancel.setText('Закрыть')
        if job.error:
            self.status.setText('Операция не завершена')
            self.detail.setText(job.error)
            if self.remove:
                self.primary.setEnabled(True)
                self.primary.setText('Повторить удаление')
        else:
            self.progress.setValue(0 if job.pending_cleanup else 100)
            self.status.setText('Требуется очистка' if job.pending_cleanup else ('Демо удалено' if self.remove else 'Готово к знакомству'))
            self.detail.setText(('История пользователя сохранена.' if self.remove else 'Kit’ AI установлен в отдельный пользовательский каталог.') + ('\n'+job.warning if job.warning else ''))
            if self.remove and job.pending_cleanup:
                self.primary.setEnabled(True)
                self.primary.setText('Повторить очистку')
            elif not self.remove:
                self.primary.setEnabled(True)
                self.primary.setText('Запустить Kit’ AI')
                self.primary.clicked.disconnect(self.start)
                self.primary.clicked.connect(self.launch)
        job.deleteLater()
    def launch(self):
        try:
            subprocess.Popen([str(self.target / APP)],cwd=str(self.target))
        except OSError:
            self.detail.setText('Не удалось запустить демонстрацию.')
            return
        self.accept()
    def cancel_or_close(self):
        if self.job is not None:
            if not self.remove:
                self.job.cancel_flag.set()
                self.cancel.setEnabled(False)
                self.detail.setText('Отменяю установку…')
        else:
            self.reject()
    def closeEvent(self,event):
        if self.job is not None:
            self.cancel_or_close()
            event.ignore()
        else:
            super().closeEvent(event)
    def reject(self):
        if self.job is not None:
            self.cancel_or_close()
        else:
            super().reject()


if __name__ == '__main__':
    if sys.platform != 'win32':
        raise SystemExit('Windows only')
    app = QApplication(sys.argv)
    app.setFont(QFont('Segoe UI',10))
    lock = QLockFile(str(Path(os.environ['LOCALAPPDATA']) / 'Kit AI Demo Setup.lock'))
    if not lock.tryLock(0):
        QMessageBox.information(None, 'Kit’ AI', 'Установщик уже открыт.')
        sys.exit(1)
    try:
        result = Setup().exec()
    finally:
        lock.unlock()
    sys.exit(result)
