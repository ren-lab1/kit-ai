"""Connect the approved Kit welcome screen to the private enrollment API."""
import os
from pathlib import Path
import ssl
import sqlite3
import sys
import traceback

from PySide6.QtCore import QLockFile, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

import brain
import core_client
import ssh_tunnel
from activation_config import open_config

ROOT = Path(__file__).resolve().parent
MESSAGES = {
    "beta_full": "Все места в закрытой бете заняты.",
    "access_revoked": "Доступ отозван. Обратись к владельцу Кить.",
    "unauthorized": "Сервер не подтвердил доступ. Обратись к владельцу Кить.",
    "terms_changed": "Условия изменились. Нужно принять актуальные документы.",
    "terms_config_mismatch": "Core не подтвердил версию соглашения. Требуется совместимая версия сервера и клиента. Доступ сохранён, повторная регистрация не нужна.",
    "challenge_expired": "Время запроса истекло. Попробуй ещё раз.",
    "invalid_email": "Проверь адрес почты.",
}


from enrollment import enroll


def check_core(receipt):
    core_client.configure_participant(receipt["token"])
    profile = core_client.session()
    if profile != {"account_id": receipt["account_id"], "role": "participant"}:
        raise RuntimeError("Kit Core не подтвердил аккаунт участника.")


def start_participant(app, kit):
    from kit_activation_client import ActivationClient, ActivationError
    from kit_device_access import DeviceAccess
    from kit_first_run_preview import FirstRunPreview, valid_form

    config, docs = open_config(ROOT / "kit_activation_config.json")
    staging = config["mode"] == "staging"
    direct_test = staging and os.environ.get("KIT_DIRECT_TEST") == "1"
    from profile_paths import profile_paths
    identity, data = profile_paths(os.environ["LOCALAPPDATA"], config["mode"])
    store = DeviceAccess(identity)
    lock = QLockFile(str(identity / "profile.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise RuntimeError("Этот профиль Кить уже открыт.")
    app.aboutToQuit.connect(lock.unlock)
    data.mkdir(parents=True, exist_ok=True)
    if direct_test:
        class RehearsalActivationClient(ActivationClient):
            def request(self, path, payload, expected, *, token=None):
                return super().request("/rehearsal" + path, payload, expected, token=token)
        api = RehearsalActivationClient(config["host"])
    else:
        api = ActivationClient(config["host"], tunnel_port=config["https_tunnel_port"] if staging else None)
    if store.receipt() is not None and not store.key_path.exists():
        raise RuntimeError("Ключ устройства потерян. Обратись к владельцу.")
    known_hosts = data / "known_hosts"
    known_hosts.write_text("kit-core " + config["ssh_host_public_key"] + "\n", encoding="ascii")
    ssh_tunnel.configure_participant(
        store.key_path, known_hosts, endpoint="127.0.0.1" if staging and not direct_test else api.host,
        ssh_port=2238 if direct_test else config["ssh_port"], alias="kit-core", destination_port=config["core_port"],
        local_port=config["local_port"],
    )
    kit.DATA_ROOT = data
    brain.DB = data / "kit_memory.db"

    class Worker(QThread):
        feedback = Signal(str)

        def __init__(self, parent, form):
            super().__init__(parent)
            self.form = form
            self.receipt = None
            self.resume_available = form is None
            self.error = None
            self.code = None
            self.phase = "Проверяю доступ…"
            self.history_rows = []

        def report(self, message):
            self.phase = message
            self.feedback.emit(message)
            if staging:
                print("[Kit] " + message, flush=True)

        def mark_registered(self):
            self.resume_available = True

        def run(self):
            try:
                receipt = enroll(store, api, config["terms_version"], self.form, self.report,
                                 on_registered=self.mark_registered)
                self.report("Открываю SSH и проверяю аккаунт в Core…")
                check_core(receipt)
                self.receipt = receipt
                try:
                    self.history_rows = brain.history_entries(100)
                except (OSError, sqlite3.Error):
                    self.history_rows = None
                self.report("Доступ подтверждён.")
            except ActivationError as error:
                self.code = error.code
                self.error = MESSAGES.get(error.code, "Активация пока недоступна. Попробуй ещё раз.")
            except ssl.SSLCertVerificationError:
                self.error = "HTTPS-сертификат не прошёл проверку."
            except Exception as error:
                self.error = f"Шаг «{self.phase.rstrip('…')}» не прошёл. Попробуй ещё раз."
                if staging:
                    print(f"[Kit] Причина: {type(error).__name__}", flush=True)
            finally:
                if staging and self.error:
                    print("[Kit] " + self.error, flush=True)
                self.form = None

    class InteractiveKit(kit.Kit):
        def __init__(self, history_rows=None):
            super().__init__(enable_corrector=True, initial_history=history_rows, release_mode=not staging)
            self.enable_tray()
            # Both first-run handoff and resume begin on the approved sitting frame.
            self.face.pose = 13
            self.face.set("sit")
            self.face.index = "13"

        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton:
                self.face.wake()
                if staging:
                    print("[Kit] Виджет получил клик.", flush=True)
            super().mousePressEvent(event)

        def chat(self):
            try:
                # Also wake when the chat is opened from the context menu.
                self.face.wake()
                super().chat()
            except Exception as error:
                if not staging:
                    raise
                frame = traceback.extract_tb(error.__traceback__)[-1]
                print(f"[Kit] Ошибка открытия чата: {type(error).__name__} "
                      f"({Path(frame.filename).name}:{frame.lineno}).", flush=True)
                if self.dialog is not None:
                    self.dialog.close()
                    self.dialog.deleteLater()
                    self.dialog = None
                QMessageBox.warning(self, "Кить", "Не удалось открыть тестовый чат. Подробность в CMD.")

    class AnimatedKit(kit.Kit):
        def __init__(self, source):
            super().__init__()
            self.timer.stop()
            self.idle = self.timer
            self.landed = False
            self.face.frames.update({name: frame for name, frame in source.face.frames.items()
                                     if name.startswith("jump")})
            self.frame("jump1")

        def frame(self, name):
            self.face.index = name
            self.update()

        def mousePressEvent(self, event):
            if self.landed:
                super().mousePressEvent(event)
            else:
                event.accept()

        def contextMenuEvent(self, event):
            if self.landed:
                super().contextMenuEvent(event)
            else:
                event.accept()

    class Welcome(FirstRunPreview):
        def __init__(self):
            self.worker = None
            self.retry_resume = False
            self.receipt = None
            super().__init__(docs)
            source = self.sprite
            self.sprite = AnimatedKit(source)
            self.sprite.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.still.sprite = self.sprite
            source.deleteLater()
            notice_layout = self.preview_notice.parentWidget().layout()
            notice_layout.removeWidget(self.preview_notice)
            welcome_layout = self.welcome_page.layout()
            welcome_layout.insertWidget(welcome_layout.indexOf(self.launch), self.preview_notice)
            self.preview_notice.setWordWrap(True)
            self.preview_notice.setText(
                "Тестовый профиль. Используй вымышленные имя и почту." if staging
                else "Имя и почта будут переданы при активации."
            )

        def start_jump(self):
            if self.worker is None and not self.document_open and (self.retry_resume or valid_form(
                self.name.text(), self.email.text(), self.accepted.isChecked()
            )):
                if not self.retry_resume and staging and not self.email.text().strip().lower().endswith("@example.test"):
                    self.preview_notice.setText("Для теста укажи адрес на example.test.")
                    return
                self.welcome_page.setEnabled(False)
                self.launch.setText("Проверяю доступ…")
                self.preview_notice.setText("Проверяю доступ к Кить…")
                form = None if self.retry_resume else (self.name.text(), self.email.text())
                self.worker = Worker(self, form)
                self.worker.feedback.connect(self.preview_notice.setText)
                self.worker.finished.connect(self.checked)
                self.worker.start()

        def checked(self):
            worker, self.worker = self.worker, None
            worker.deleteLater()
            self.welcome_page.setEnabled(True)
            self.launch.setText("Давай дружить!")
            if worker.error:
                self.retry_resume = self.retry_resume or worker.resume_available
                if self.retry_resume:
                    # A receipt has already been saved. Retry status/Core only;
                    # no second registration POST or re-entry of personal data.
                    self.name.setEnabled(False)
                    self.email.setEnabled(False)
                    self.accepted.setEnabled(False)
                    self.launch.setText("Повторить подключение")
                self.preview_notice.setText(worker.error)
                self.launch.setEnabled(worker.code not in {"access_revoked", "unauthorized"})
                return
            self.receipt = worker.receipt
            self.history_rows = worker.history_rows
            self.play_approved_jump()

        def finish_jump(self):
            super().finish_jump()
            animated = self.sprite
            interactive = InteractiveKit(getattr(self, "history_rows", None))
            interactive.move(animated.pos())
            self.sprite = interactive
            self.still.sprite = interactive
            animated.timer.stop()
            animated.hide()
            animated.deleteLater()
            self.hide()
            interactive.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            interactive.setWindowFlag(Qt.WindowType.WindowTransparentForInput, False)
            interactive.show()
            interactive.raise_()
            interactive.activateWindow()
            if staging:
                print("[Kit] Обычный виджет Кить запущен после посадки.", flush=True)
            try:
                store.save_receipt({**self.receipt, "introduced": True})
            except OSError:
                QMessageBox.warning(self.sprite, "Кить", "Не удалось сохранить отметку первого запуска.")

        def reject(self):
            if self.worker is None:
                if self.document_open:
                    super().reject()
                else:
                    self.exit_preview()

        def exit_preview(self):
            if self.worker is None:
                super().exit_preview()
                app.quit()

        def closeEvent(self, event):
            if self.worker is not None:
                event.ignore()
            else:
                super().closeEvent(event)

    class Resume(QMessageBox):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Кить")
            self.setText("Проверяю доступ к Кить…")
            self.setStandardButtons(QMessageBox.StandardButton.NoButton)
            self.worker = None
            self.next_window = None
            self.done_check = False
            self.buttonClicked.connect(self.handle_button)

        def start_check(self):
            self.done_check = False
            self.hide()
            self.setText("Проверяю доступ к Кить…")
            self.setStandardButtons(QMessageBox.StandardButton.NoButton)
            self.worker = Worker(self, None)
            self.worker.feedback.connect(self.setText)
            self.worker.finished.connect(self.checked)
            self.worker.start()

        def handle_button(self, button):
            if self.standardButton(button) == QMessageBox.StandardButton.Retry:
                QTimer.singleShot(0, self.start_check)

        def done(self, result):
            button = self.clickedButton()
            retry = button is not None and self.standardButton(button) == QMessageBox.StandardButton.Retry
            if self.done_check and (self.next_window is not None or not retry):
                super().done(result)
                if self.next_window is None:
                    app.quit()

        def checked(self):
            self.done_check = True
            worker, self.worker = self.worker, None
            worker.deleteLater()
            if worker.error:
                if worker.code == "terms_changed":
                    self.next_window = Welcome()
                    super().done(0)
                    self.hide()
                    QTimer.singleShot(0, self.next_window.show)
                    return
                self.setText("Не удалось подтвердить доступ. Проверь интернет и повтори подключение." if not worker.code and not staging else worker.error)
                buttons = QMessageBox.StandardButton.Close
                if worker.code not in {"access_revoked", "unauthorized"}:
                    buttons |= QMessageBox.StandardButton.Retry
                self.setStandardButtons(buttons)
                self.show()
                return
            receipt = worker.receipt
            replay = staging and "--replay-intro" in sys.argv
            if receipt.get("introduced") and not replay:
                self.next_window = InteractiveKit(worker.history_rows)
            else:
                self.next_window = Welcome()
                self.next_window.receipt = receipt
                self.next_window.history_rows = worker.history_rows
            # QMessageBox without buttons may refuse close/reject on Windows.
            # Finish the modal dialog explicitly before showing the next window.
            super().done(0)
            self.hide()
            QTimer.singleShot(0, self.show_next_window)

        def show_next_window(self):
            if isinstance(self.next_window, Welcome):
                self.next_window.show()
                QTimer.singleShot(0, self.next_window.play_approved_jump)
            else:
                self.next_window.restore_windows()
                if self.next_window.isVisible() and not self.next_window.chat_visible:
                    self.next_window.raise_()
                    self.next_window.activateWindow()
            if staging:
                print(f"[Kit] Диалог проверки закрыт: {not self.isVisible()}; "
                      f"модальное окно: {type(app.activeModalWidget()).__name__}", flush=True)

        def reject(self):
            if self.done_check:
                super().reject()

        def closeEvent(self, event):
            if self.done_check:
                super().closeEvent(event)
            else:
                event.ignore()

    previous = store.receipt()
    reauthorize = "--reauthorize-test" in sys.argv
    if reauthorize and (not staging or "--participant-test" not in sys.argv or previous is None):
        raise RuntimeError("Повторная тестовая активация доступна только для существующего тестового профиля.")
    # Keep the existing device key and receipt. enroll() checks the returned account ID.
    window = Welcome() if reauthorize or previous is None else Resume()
    if isinstance(window, Resume):
        window.start_check()
    else:
        window.show()
    # Keep both the Qt window and the cross-process profile lock alive.
    return window, lock


def launch(kit):
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10, QFont.Weight.Medium))
    app.setWindowIcon(QIcon(str(ROOT / "kit.ico")))
    app.setQuitOnLastWindowClosed(False)
    app.aboutToQuit.connect(ssh_tunnel.request_stop)
    try:
        window = start_participant(app, kit)
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        QMessageBox.warning(None, "Кить", str(error))
        return 1
    return app.exec()
