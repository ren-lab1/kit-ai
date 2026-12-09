"""System tray controls, separate from the character and chat windows."""
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


class DesktopTray:
    def __init__(self, kit):
        self.kit = kit
        self.available = QSystemTrayIcon.isSystemTrayAvailable()
        self.icon = None
        if not self.available:
            return
        self.icon = QSystemTrayIcon(QIcon(str(Path(__file__).with_name('kit.ico'))), kit)
        self.icon.setToolTip('Kit’ AI' + (' — демо' if kit.demo else ''))
        self.menu = QMenu()
        self.status = self.menu.addAction('Подключение')
        self.status.setEnabled(False)
        self.menu.addSeparator()
        self.chat_action = self.menu.addAction('Открыть чат', self.toggle_chat)
        self.character_action = self.menu.addAction('Скрыть персонажа', kit.toggle_character)
        self.menu.addAction('Настройки', kit.settings)
        self.copy_correction=self.menu.addAction('Скопировать исправление', kit.copy_correction)
        self.copy_correction.setVisible(kit.corrector is not None)
        self.reconnect_action = self.menu.addAction('Переподключиться', self.reconnect)
        self.reconnect_action.setVisible(not kit.demo)
        self.menu.addSeparator()
        self.menu.addAction('Завершить работу', kit.quit_safe)
        self.menu.aboutToShow.connect(self.refresh)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self.activated)
        self.icon.show()

    def refresh(self):
        if self.kit.quit_pending:
            return
        import ssh_tunnel
        self.status.setText('Демонстрация · без сервера' if self.kit.demo else
                            ('Core отвечает' if ssh_tunnel.connection_ready() else ('SSH подключён · проверяю Core' if ssh_tunnel.tunnel_ready() else 'Восстанавливаю связь…')))
        self.reconnect_action.setEnabled(not self.kit.quit_pending and not (self.kit.worker and self.kit.worker.isRunning()))
        corrector=self.kit.corrector
        self.copy_correction.setEnabled(bool(corrector and corrector.manual_result and not corrector.capture_busy and not corrector.paste_pending))
        self.chat_action.setText('Скрыть чат' if self.kit.chat_visible else 'Открыть чат')
        self.character_action.setText('Показать персонажа' if self.kit.character_hidden else 'Скрыть персонажа')
        c = self.kit.chat_colors()
        self.menu.setStyleSheet(f'QMenu {{background:{c["window"]};color:{c["text"]};border:1px solid {c["border"]};border-radius:8px;padding:5px;font: 10pt "Segoe UI";}} QMenu::item {{padding:8px 18px;border-radius:6px;}} QMenu::item:selected {{background:{c["hover"]};}}')

    def reconnect(self):
        if not self.kit.demo and not self.kit.quit_pending and not (self.kit.worker and self.kit.worker.isRunning()):
            import ssh_tunnel
            ssh_tunnel.reconnect()

    def toggle_chat(self):
        if self.kit.quit_pending:
            return
        if self.kit.chat_visible:
            self.kit.hide_chat()
        else:
            self.kit.show_chat()

    def activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_chat()

    def begin_shutdown(self):
        if self.icon is not None:
            self.status.setText('Завершаю фоновые операции…')
            for action in self.menu.actions():
                action.setEnabled(False)
            self.icon.setToolTip('Kit’ AI — завершение работы')

    def report_shutdown_wait(self):
        if self.icon is not None:
            message = 'Ожидаю завершения активных операций. Данные не будут принудительно прерваны.'
            self.status.setText('Ожидаю завершения операций…')
            self.icon.setToolTip('Kit’ AI — ' + message)
            if QSystemTrayIcon.supportsMessages():
                self.icon.showMessage('Kit’ AI', message)

    def close(self):
        if self.icon is not None:
            self.icon.hide()
            self.menu.close()
