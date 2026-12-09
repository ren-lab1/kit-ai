from pathlib import Path
import sys, os, subprocess, ctypes, winreg, json
from PySide6.QtCore import QUrl, Qt, QPoint, QSize, QTimer, QPropertyAnimation, QEasingCurve, QVariantAnimation, QRectF, QRect, QPointF
from PySide6.QtGui import QDesktopServices, QPixmap, QPainter, QAction, QTextCursor, QPainterPath, QRegion, QColor, QTextCharFormat, QIcon, QFont, QFontDatabase, QImageReader, QImage, QPen, QCursor
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, QTextEdit, QTextBrowser, QCheckBox, QHBoxLayout, QMessageBox, QFileDialog, QComboBox, QStackedWidget, QFrame, QScrollArea, QSizePolicy, QSlider, QProgressBar, QAbstractButton, QButtonGroup, QGraphicsOpacityEffect
from brain import Brain, clean_emoji
from history_store import permitted_pairs
from desktop_tray import DesktopTray
from local_io import LocalIO
from commands import command
from animation import Face
from agent import HELP, route, launch, sensitive_search
from voice import Voice, devices, local_model_path
from themes import PALETTES, LIGHT_PALETTES
import ssh_tunnel
from message_entry import MessageEntry, add_bottom_button
from ui_widgets import (
    RoundIconButton, PillSwitch, VoiceWave, ChoiceBox, IntentSlider,
    GlassDialog, SmoothChatScroll, DragTitle,
)

ROOT = Path(__file__).resolve().parent
DATA_ROOT = ROOT

# Palette copied verbatim from the approved onboarding screen.
CHAT_THEMES = {'dark': {'window': '#1b1c1e',
          'panel': '#252628',
          'row': '#292a2c',
          'tile': '#353639',
          'text': '#f5f4f2',
          'secondary': '#c0bfbe',
          'border': '#535457',
          'hover': '#414245',
          'focus': '#afafb1',
          'button': '#eeedeb',
          'buttonText': '#1b1c1e',
          'disabled': '#424346',
          'disabledText': '#d0cfcd'},
 'light': {'window': '#faf9f6',
           'panel': '#eeece8',
           'row': '#f0efec',
           'tile': '#e2e0db',
           'text': '#232426',
           'secondary': '#545556',
           'border': '#a9a8a4',
           'hover': '#d8d6d2',
           'focus': '#626368',
           'button': '#232426',
           'buttonText': '#faf9f6',
           'disabled': '#e7e5e0',
           'disabledText': '#525356'}}

class Kit(QWidget):
    def __init__(self, *, enable_corrector=False, initial_history=None, demo=False, release_mode=False):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle('Kit AI')
        self.sprite = QPixmap(str(ROOT / 'kit.png'))
        if self.sprite.isNull():
            raise RuntimeError('kit.png not found')
        self.setFixedSize(220,212)
        self.press = None
        self.dragged = False
        self.phase = False
        self.face = Face(self.sprite)
        self.dialog = None
        self.demo = demo
        self.release_mode = release_mode
        self.tray = None
        self.chat_visible = False
        self.history_rows = list(initial_history or [])
        self.history_unavailable = initial_history is None and not demo
        self.storage_warning = ""
        self.quit_pending = False
        self.local_io=LocalIO(self)
        self.history_clearing=False
        self.reply_in_progress=False
        self.export_paths=set()
        from preferences import load
        self.prefs=load(DATA_ROOT/'kit_settings.json')
        self.voice_state=''
        self.character_hidden=False
        self.chat_positioned=False
        self.theme_overlay=None
        self.theme_animation=None
        if self.prefs["theme"] not in ("light","dark"):
            self.prefs["theme"]="dark"
        self.worker = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.breathe)
        self.timer.start(85)
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.right()-self.width()-24, area.bottom()-self.height()-8)
        saved=self.saved_position('character',self.size())
        if saved is not None:
            self.move(saved)
        self.corrector=None
        if os.name == 'nt' and enable_corrector:
            try:
                from kit_corrector import Corrector
                self.corrector=Corrector(self)
                self.corrector.enable(bool(self.prefs.get('corrector_enabled',True)))
            except Exception as e:
                print('[Kit] Автокорректор недоступен: '+type(e).__name__,flush=True)
    def demo_history_loaded(self,rows):
        if not self.quit_pending:
            self.history_rows=list(rows)
            self.enable_tray()
            self.restore_windows()

    def enable_tray(self):
        self.tray = DesktopTray(self)

    def restore_windows(self):
        """Called only after the real/demo handoff; never during onboarding."""
        show_chat = self.prefs['chat_visible']
        hide_character = self.prefs['character_hidden']
        # Open the chat first so a chat-only profile is reachable without a tray.
        if not hide_character:
            self.set_character_hidden(False)
        if show_chat:
            self.show_chat()
        if hide_character:
            self.set_character_hidden(True)

    def show_chat(self):
        if self.quit_pending:
            return
        if self.dialog is None:
            self.chat()
        elif not self.chat_visible:
            self.toggle_chat(True)
        else:
            self.dialog.raise_()
            self.dialog.activateWindow()

    def hide_chat(self):
        if not self.quit_pending and self.dialog is not None and self.chat_visible:
            self.toggle_chat(False)

    def breathe(self):
        previous = self.face.index
        self.face.tick()
        f = self.face
        deep = (f.state == 'sleep' and not f.working and not f.queue
                and f.pose == f.target
                and ((f.back_sleep and f.roll >= 15)
                     or (not f.back_sleep and f.sleep_step >= 15)))
        interval = 1500 if deep else 85
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        if f.index != previous:
            self.update()

    def resume_animation(self, wake=False):
        # Do not stop or change the approved animation sequences.
        if wake and not self.face.working and self.face.state == 'sleep':
            self.face.wake()
        if self.timer.isActive() and self.timer.interval() != 85:
            self.timer.setInterval(85)
    def paintEvent(self,event):
        p=QPainter(self)
        self.face.draw(p,self.width(),self.height())
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.resume_animation(wake=True)
            self.press=event.globalPosition().toPoint()
            self.origin=self.pos()
            self.dragged=False
    def mouseMoveEvent(self,event):
        if self.press is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta=event.globalPosition().toPoint()-self.press
            if delta.manhattanLength()>5:
                self.dragged=True
            if self.dragged:
                self.move(self.origin+delta)
                # Character and chat move independently.
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.press is not None:
            self.press=None
            if not self.dragged:
                self.chat()
            else:
                self.remember_character_position()
    def copy_correction(self):
        if self.corrector is not None:
            self.corrector.copy_last_result()

    def contextMenuEvent(self,event):
        if self.quit_pending:
            return
        menu=QMenu(self)
        menu.addAction('Скрыть чат' if self.chat_visible else 'Открыть чат', self.hide_chat if self.chat_visible else self.show_chat)
        menu.addAction('Настройки',self.settings)
        if self.corrector is not None and self.corrector.manual_result:
            menu.addAction('Скопировать исправление',self.copy_correction)
        for label,w in [('Маленький',140),('Средний',220),('Большой',320)]:
            menu.addAction(label,lambda w=w:self.resize_kit(w))
        preview=menu.addMenu('Проверить мимику')
        for label,state in [('Радость','happy'),('Грусть','sad'),('Удивление','surprised'),('Размышление','thinking'),('Сон','sleep'),('На спину','back'),('Лечь','lie'),('Сесть','sit'),('Потянуться','stretch'),('Зевнуть','yawn')]:
            preview.addAction(label,lambda state=state:self.preview_face(state))
        menu.addAction('Выход',self.quit_safe)
        menu.exec(event.globalPos())
    def preview_face(self,state):
        if self.worker and self.worker.isRunning():
            return
        self.resume_animation()
        self.face.set(state, 5 if state not in ('sleep','lie','back') else 0)
    def resize_kit(self,w):
        bottom=self.y()+self.height()
        self.setFixedSize(w,round(w*104/108))
        self.move(self.x(),bottom-self.height())
    def quit_safe(self):
        if self.quit_pending:
            return
        # Snapshot geometry before shutdown blocks settings submissions. This also
        # covers a native drag whose debounce timer has not fired yet.
        self.prefs.update(character_x=self.x(),character_y=self.y(),
                          chat_visible=self.chat_visible,character_hidden=self.character_hidden)
        if self.dialog is not None and self.chat_positioned:
            self.remember_chat_size()
        else:
            self.persist_window_preferences()
        self.quit_pending = True
        import time
        self.quit_started = time.monotonic()
        self.quit_wait_reported = False
        if self.dialog is not None:
            self.dialog.setEnabled(False)
        if self.tray is not None:
            self.tray.begin_shutdown()
        if self.worker and self.worker.isRunning():
            self.worker.requestInterruption()
        voice = getattr(self, 'voice_worker', None)
        if voice and voice.isRunning():
            voice.cancel()
        if self.corrector is not None:
            self.corrector.enable(False)
        self.image_queue=[]
        image_worker=getattr(self,'image_worker',None)
        if image_worker is not None:
            image_worker.requestInterruption()
        import ssh_tunnel
        ssh_tunnel.request_stop()
        self._finish_quit()

    def _finish_quit(self):
        if not self.quit_pending:
            return
        from lifecycle import work_pending
        import ssh_tunnel
        if work_pending(self) or not ssh_tunnel.shutdown_complete():
            import time
            if not self.quit_wait_reported and time.monotonic()-self.quit_started >= 5:
                self.quit_wait_reported=True
                if self.tray is not None:
                    self.tray.report_shutdown_wait()
                if self.dialog is not None and hasattr(self,'chat_status'):
                    self.set_status('Завершаю активные операции. Не выключай компьютер.')
            QTimer.singleShot(100, self._finish_quit)
            return
        if self.tray is not None:
            self.tray.close()
        QApplication.instance().quit()
    def saved_position(self,prefix,size):
        x,y=self.prefs.get(prefix+'_x'),self.prefs.get(prefix+'_y')
        if type(x) is not int or type(y) is not int:
            return None
        point=QPoint(x,y)
        screen=QApplication.screenAt(point+QPoint(size.width()//2,size.height()//2))
        if screen is None:
            return None
        a=screen.availableGeometry()
        return QPoint(max(a.left(),min(x,a.right()-size.width()+1)),max(a.top(),min(y,a.bottom()-size.height()+1)))
    def remember_character_position(self):
        self.prefs.update(character_x=self.x(),character_y=self.y())
        self.persist_window_preferences()
    def set_character_hidden(self,hidden):
        if self.quit_pending:
            return
        self.character_hidden=bool(hidden)
        if self.character_hidden and not self.chat_visible and not (self.tray and self.tray.available):
            self.character_hidden = False
        if self.character_hidden:
            self.timer.stop()
            self.hide()
        else:
            self.show()
            self.resume_animation(wake=True)
            self.timer.start(85)
            self.update()
        if hasattr(self,'character_button'):
            tip='Показать Кить' if self.character_hidden else 'Скрыть Кить (оставить чат)'
            self.character_button.setToolTip(tip)
            self.character_button.setAccessibleName(tip)
            self.update_icons()
        self.prefs['character_hidden']=self.character_hidden
        self.persist_window_preferences()
    def toggle_character(self):
        self.set_character_hidden(not self.character_hidden)
    def chat_limits(self):
        d=self.dialog
        area=self.screen().availableGeometry()
        maxw=max(1,min(680,area.width()-20))
        maxh=max(1,min(900,area.height()-20))
        d.setMinimumSize(min(340,maxw),min(430,maxh))
        d.setMaximumSize(maxw,maxh)
        d.resize(max(d.minimumWidth(),min(self.prefs['chat_width'],maxw)),max(d.minimumHeight(),min(self.prefs['chat_height'],maxh)))
    def remember_chat_size(self):
        self.prefs.update(chat_width=self.dialog.width(),chat_height=self.dialog.height(),chat_x=self.dialog.x(),chat_y=self.dialog.y())
        self.persist_window_preferences()
    def persist_window_preferences(self):
        if self.quit_pending:
            return
        from preferences import save
        path=DATA_ROOT/'kit_settings.json'
        snapshot=dict(self.prefs)
        def failed(_):
            if self.dialog is not None and hasattr(self,'chat_status'):
                self.set_status('Не удалось сохранить настройки.')
        self.local_io.submit('settings', lambda:save(path,snapshot), failure=failed)

    def clear_history(self):
        from lifecycle import history_can_clear
        if not history_can_clear(self):
            if not self.quit_pending:
                self.set_status('Заверши текущий запрос или запись перед очисткой истории.')
            return
        # Reserve before the modal dialog enters its nested event loop.
        self.history_clearing=True
        try:
            accepted = QMessageBox.question(self.dialog,'История','Удалить локальную историю этого профиля? Данные Core и прежних версий не удаляются.') == QMessageBox.StandardButton.Yes
        except BaseException:
            self.history_clearing=False
            raise
        if not accepted or self.quit_pending:
            self.history_clearing=False
            return
        import brain
        import history_store
        def cleared():
            self.history_clearing=False
            self.history_rows=[]
            self.pending_question=None
            self.pending_error=None
            self.pending_status=''
            self.render_history()
            self.set_status('Локальная история удалена.')
        def failed(_):
            self.history_clearing=False
            self.set_status('Не удалось удалить локальную историю.')
        try:
            self.local_io.submit('history',lambda:history_store.clear(brain.DB),cleared,failed)
        except BaseException:
            self.history_clearing=False
            raise

    def export_text(self,path,text):
        from atomic_export import export_text, path_key
        if self.quit_pending:
            return
        key=path_key(path)
        if key in self.export_paths:
            self.set_status('Этот файл уже сохраняется. Подожди завершения.')
            return
        self.export_paths.add(key)
        def finished(message):
            self.export_paths.discard(key)
            self.set_status(message)
        try:
            self.local_io.submit('export',lambda:export_text(path,text),
                                 lambda:finished('Файл сохранён'),
                                 lambda _:finished('Не удалось сохранить файл.'))
        except BaseException:
            self.export_paths.discard(key)
            raise

    def place_chat(self):
        d=self.dialog
        area=self.screen().availableGeometry()
        if d._resize_drag is not None or d._move_drag is not None:
            return
        # Apply the initial placement once. A user's chosen position is never tied to the cat.
        if self.chat_positioned:
            saved=self.saved_position('chat',d.size())
            if not any(s.availableGeometry().intersects(d.geometry()) for s in QApplication.screens()):
                d.move(saved if saved is not None else area.topLeft())
            return
        saved=self.saved_position('chat',d.size())
        if saved is not None:
            d.move(saved)
            self.chat_positioned=True
            return
        x=self.x()-d.width()-12
        if x<area.left():
            x=self.x()+self.width()+12
        if x+d.width()>area.right():
            x=self.x()
        y=self.y()+self.height()-d.height()
        pos=QPoint(max(area.left(),min(x,area.right()-d.width()+1)),max(area.top(),min(y,area.bottom()-d.height()+1)))
        if d.pos()!=pos:
            d.move(pos)
        self.chat_positioned=True
    def fit_chat(self):
        if not self.dialog:
            return
        if getattr(self,'follow',False) and self.dialog._resize_drag is None:
            self.scroll_bottom()
    def schedule_fit(self):
        if not self.fit_timer.isActive():
            self.fit_timer.start(120)
    def chrome(self):
        if self.demo or self.quit_pending:
            return
        paths=[]
        for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive,r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe') as key:
                    paths.append(winreg.QueryValue(key,None))
            except OSError:
                pass
        for var in ('LOCALAPPDATA','PROGRAMFILES','PROGRAMFILES(X86)'):
            if os.environ.get(var):
                paths.append(str(Path(os.environ[var])/'Google/Chrome/Application/chrome.exe'))
        for path in paths:
            if Path(path).is_file():
                try:
                    subprocess.Popen([path,'https://chatgpt.com/'])
                    return
                except OSError:
                    pass
        self.set_status('Google Chrome не найден')
    def capture_backdrop(self):
        # Capture only while the dialog is hidden. Keep the blurred image in RAM.
        d=self.dialog; screen=self.screen(); origin=screen.geometry().topLeft()
        pos=d.pos()-origin
        pix=screen.grabWindow(0,pos.x(),pos.y(),d.width(),d.height())
        if not pix.isNull():
            small=pix.scaled(max(1,d.width()//12),max(1,d.height()//12),Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
            d.backdrop=small.scaled(d.size(),Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
        else:
            d.backdrop=None
        d.update()
    def blur(self):
        # Windows acrylic; unsupported builds retain the translucent tint.
        try:
            class Accent(ctypes.Structure):
                _fields_=[('state',ctypes.c_int),('flags',ctypes.c_int),('color',ctypes.c_uint),('animation',ctypes.c_int)]
            class Data(ctypes.Structure):
                _fields_=[('attribute',ctypes.c_int),('data',ctypes.c_void_p),('size',ctypes.c_size_t)]
            accent=Accent(4,0,0x99171717,0)
            data=Data(19,ctypes.addressof(accent),ctypes.sizeof(accent))
            fn=ctypes.windll.user32.SetWindowCompositionAttribute
            fn.argtypes=[ctypes.c_void_p,ctypes.POINTER(Data)]
            fn.restype=ctypes.c_int
            return bool(fn(int(self.dialog.winId()),ctypes.byref(data)))
        except Exception:
            return False
    def toggle_chat(self,show):
        d=self.dialog
        if hasattr(self,'fade'):
            self.fade.stop()
            self.fade.deleteLater()
        self.chat_visible = bool(show)
        if show:
            self.resume_animation(wake=True)
            self.place_chat()
            self.fit_chat()
            if not d.isVisible():
                d.setWindowOpacity(0)
            d.show()
            d.raise_()
            self.entry.setFocus()
        self.fade=QPropertyAnimation(d,b'windowOpacity',self)
        self.fade.setDuration(180)
        self.fade.setStartValue(d.windowOpacity())
        self.fade.setEndValue(1.0 if show else 0)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        if not show:
            if self.character_hidden and not (self.tray and self.tray.available):
                self.set_character_hidden(False)
            self.clear_theme_fade()
            if getattr(self,'voice_worker',None) and self.voice_worker.isRunning():
                self.voice_worker.cancel()
            self.fade.finished.connect(d.hide)
        self.fade.start()
        self.prefs['chat_visible']=self.chat_visible
        self.persist_window_preferences()
    def chat(self):
        if self.quit_pending:
            return
        self.resume_animation(wake=True)
        if self.dialog:
            self.toggle_chat(not self.chat_visible)
            return
        d=GlassDialog(self,Qt.WindowType.Tool|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.FramelessWindowHint)
        self.dialog=d
        d.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        d.setWindowTitle('Kit AI')
        self.chat_limits()
        d.setFont(QFont('Segoe UI'))
        d.setStyleSheet(self.style())
        outer=QVBoxLayout(d)
        outer.setContentsMargins(10,10,10,10)
        glass=QWidget()
        glass.setObjectName('glass')
        outer.addWidget(glass)
        layout=QVBoxLayout(glass)
        layout.setContentsMargins(6,4,6,6)
        layout.setSpacing(10)
        top=QHBoxLayout()
        top.setSpacing(6)
        title=DragTitle(d)
        if self.demo:
            title.setText("Kit’ AI · Демо")
        title.setObjectName('chatTitle')
        title.setToolTip('Перетащи заголовок, чтобы переместить чат')
        top.addWidget(title,1)
        top.addWidget(self.icon_button('help','Команды',self.toggle_help))
        top.addWidget(self.icon_button('settings','Настройки',self.settings))
        self.character_button=self.icon_button('character','Показать Кить' if self.character_hidden else 'Скрыть Кить (оставить чат)',self.toggle_character)
        top.addWidget(self.character_button)
        top.addWidget(self.icon_button('close','Скрыть чат',self.hide_chat))
        layout.addLayout(top)
        self.chat_status=QLabel('')
        self.chat_status.setObjectName('chatStatus')
        self.chat_status.setWordWrap(True)
        self.chat_status.hide()
        layout.addWidget(self.chat_status)
        self.status_timer=QTimer(self)
        self.status_timer.setSingleShot(True)
        self.status_timer.timeout.connect(self.chat_status.hide)
        self.pages=QStackedWidget()
        layout.addWidget(self.pages,1)
        self.chat_page=QWidget()
        self.pages.addWidget(self.chat_page)
        layout=QVBoxLayout(self.chat_page)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(8)
        self.help_panel=QTextBrowser()
        self.help_panel.setPlainText(HELP)
        self.help_panel.setMaximumHeight(0)
        layout.addWidget(self.help_panel)
        self.log=SmoothChatScroll(self)
        self.log.setObjectName("messages")
        self.log.setWidgetResizable(True)
        self.log.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.log.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(self.log,1)
        self.follow=True
        self.pending_question=None
        self.pending_error=None
        self.pending_status=""
        self.render_history()
        self.log.verticalScrollBar().sliderMoved.connect(self.scroll_changed)
        self.log.viewport().installEventFilter(self)
        self.log.installEventFilter(self)


        self.scroll_bottom()
        self.fit_timer=QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.timeout.connect(self.fit_chat)
        self.attachments=[]
        self.attachment_bar=QWidget()
        self.attachment_layout=QHBoxLayout(self.attachment_bar)
        self.attachment_layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.attachment_bar)
        self.attachment_bar.hide()
        self.voice_bar=QWidget()
        self.voice_bar.setObjectName('voiceBar')
        vr=QHBoxLayout(self.voice_bar)
        vr.setContentsMargins(8,3,8,3)
        vr.setSpacing(8)
        self.voice_caption=QLabel('')
        self.voice_caption.setObjectName('voiceCaption')
        self.voice_caption.setWordWrap(True)
        vr.addWidget(self.voice_caption)
        self.voice_wave=VoiceWave(self)
        vr.addWidget(self.voice_wave,1)
        cancel=RoundIconButton(self,'voiceCancel')
        cancel.setText('')
        cancel.setFixedSize(32,32)
        cancel.setIconSize(QSize(18,18))
        cancel.setToolTip('Отменить запись')
        cancel.setAccessibleName('Отменить запись')
        cancel.clicked.connect(self.cancel_voice)
        self.icons.append((cancel,'close'))
        vr.addWidget(cancel)
        layout.addWidget(self.voice_bar)
        self.voice_bar.hide()
        bottom=QHBoxLayout()
        bottom.setSpacing(6)
        self.attach=self.icon_button('plus','Прикрепить фото',self.pick_images)
        add_bottom_button(bottom,self.attach)
        self.entry=MessageEntry()
        self.entry.setPlaceholderText('Напиши Кить…')
        self.entry.setAccessibleName('Сообщение')
        bottom.addWidget(self.entry,1)
        self.mic=self.icon_button("mic","Микрофон",self.voice_input)
        add_bottom_button(bottom,self.mic)
        self.send=self.icon_button('send','Отправить',self.reply)
        self.entry.returnPressed.connect(self.reply)
        self.entry.installEventFilter(self)
        self.chat_page.setAcceptDrops(True)
        self.chat_page.installEventFilter(self)
        add_bottom_button(bottom,self.send)
        layout.addLayout(bottom)
        self.build_settings()
        if self.demo:
            self.attach.setEnabled(False)
            self.mic.setEnabled(False)
            self.entry.setPlaceholderText("Демо: ответы без сервера")
        self.apply_theme()
        if self.history_unavailable:
            self.set_status("История временно недоступна.")
        d.layout_grips()
        self.toggle_chat(True)
    def pick_images(self):
        if self.demo or self.quit_pending:
            return
        paths,_=QFileDialog.getOpenFileNames(self.dialog,'Прикрепить фото','','Изображения (*.png *.jpg *.jpeg *.webp *.bmp)')
        for path in paths:
            self.add_image(path)
    def add_image(self,source):
        if self.demo or self.quit_pending or (self.worker and self.worker.isRunning()):
            return
        queue=getattr(self,'image_queue',[])
        self.image_queue=queue
        if len(self.attachments)+len(queue)+int(getattr(self,'image_worker',None) is not None)>=4:
            self.set_status('До четырёх фото за сообщение.')
            return
        queue.append(source)
        self.start_image_load()

    def start_image_load(self):
        if self.quit_pending or getattr(self,'image_worker',None) is not None or not self.image_queue:
            return
        from image_loader import ImageLoader
        self.set_status('Подготавливаю фото…')
        worker=ImageLoader(self.image_queue.pop(0),self)
        self.image_worker=worker
        worker.loaded.connect(self.image_loaded)
        worker.failed.connect(self.set_status)
        worker.finished.connect(self.image_load_finished)
        worker.start()

    def image_loaded(self,image):
        if not self.quit_pending:
            self.attachments.append(image)
            self.refresh_attachments()
            self.set_status('')

    def image_load_finished(self):
        self.image_worker.deleteLater()
        self.image_worker=None
        self.start_image_load()

    def refresh_attachments(self):
        while self.attachment_layout.count():
            item=self.attachment_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for i,image in enumerate(self.attachments):
            tile=QWidget()
            row=QVBoxLayout(tile)
            row.setContentsMargins(0,0,0,0)
            row.setSpacing(0)
            label=QLabel()
            label.setPixmap(QPixmap.fromImage(image.scaled(60,50,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)))
            row.addWidget(label)
            remove=QPushButton('×')
            remove.setToolTip('Удалить фото')
            remove.clicked.connect(lambda checked=False,index=i:self.remove_image(index))
            row.addWidget(remove)
            self.attachment_layout.addWidget(tile)
        self.attachment_layout.addStretch()
        self.attachment_bar.setVisible(bool(self.attachments))
        self.schedule_fit()
    def remove_image(self,index):
        if index<len(self.attachments):
            self.attachments.pop(index)
            self.refresh_attachments()
    def set_status(self,text):
        self.chat_status.setText(text)
        self.status_timer.stop()
        if getattr(self,'pending_question',None) is not None and not self.pending_error:
            self.chat_status.hide()
            if self.pending_status != text:
                self.pending_status=text
                label = getattr(self, 'pending_status_label', None)
                if label is not None and text:
                    import html
                    label.setText(html.escape(text))
                    self.schedule_fit()
                elif not getattr(self,'_history_rendering',False):
                    self.render_history()
        else:
            self.chat_status.setVisible(bool(text))
            if text:
                self.status_timer.start(3500)
    def open_link(self,url):
        if self.quit_pending:
            return
        if self.demo and url.scheme() in ('http','https'):
            self.set_status('Внешние ссылки отключены в автономном демо.')
            return
        if url.scheme() in ('http','https'):
            QDesktopServices.openUrl(url)
        elif url.scheme()=='kit-full-answer':
            text=self.answer_items.get(url.path())
            if text is not None:
                from full_answer import show
                show(self,text)
        elif url.scheme()=='kit-copy-answer':
            answer=self.answer_items.get(url.path())
            if answer is not None:
                QApplication.clipboard().setText(answer)
                self.set_status('Ответ скопирован')
        elif url.scheme() in ('kit-copy','kit-save','kit-open'):
            item=self.code_items.get(url.path())
            if not item:
                return
            name,code=item
            if url.scheme()=='kit-copy':
                QApplication.clipboard().setText(code)
                self.set_status('Код скопирован')
            elif url.scheme()=='kit-open':
                viewer=QDialog(self.dialog)
                viewer.setObjectName('codeViewer')
                viewer.setWindowTitle(name)
                viewer.resize(360,420)
                layout=QVBoxLayout(viewer)
                editor=QTextEdit()
                editor.setObjectName('codeEditor')
                editor.setReadOnly(True)
                editor.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
                editor.setFont(QFont('Consolas',10))
                editor.setPlainText(code)
                layout.addWidget(editor)
                row=QHBoxLayout()
                copy=QPushButton('Копировать')
                copy.clicked.connect(lambda: QApplication.clipboard().setText(code))
                row.addWidget(copy)
                back=QPushButton('Назад')
                back.clicked.connect(viewer.accept)
                row.addWidget(back)
                layout.addLayout(row)
                try:
                    viewer.exec()
                finally:
                    viewer.deleteLater()
            else:
                path,_=QFileDialog.getSaveFileName(self.dialog,'Сохранить файл',name,'Все файлы (*)')
                if path:
                    self.export_text(path,code)
    def render_history(self):
        from chat_history_view import render_history
        render_history(self)
    def scroll_changed(self, value):
        self.follow=value>=self.log.verticalScrollBar().maximum()-8
    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        if hasattr(self,'entry') and obj is self.entry and event.type()==QEvent.Type.KeyPress and event.matches(__import__('PySide6.QtGui',fromlist=['QKeySequence']).QKeySequence.StandardKey.Paste):
            image=QApplication.clipboard().image()
            if not image.isNull():
                self.add_image(image)
                return True
        if hasattr(self,'chat_page') and obj is self.chat_page:
            if event.type()==QEvent.Type.DragEnter and event.mimeData().hasUrls():
                event.acceptProposedAction()
                return True
            if event.type()==QEvent.Type.Drop and event.mimeData().hasUrls():
                for url in event.mimeData().urls():
                    if url.isLocalFile():
                        self.add_image(url.toLocalFile())
                event.acceptProposedAction()
                return True
        if hasattr(self,'log') and obj in (self.log.viewport(),self.log) and event.type()==QEvent.Type.KeyPress:
            self.log.begin_user_scroll()
            QTimer.singleShot(0,lambda:self.scroll_changed(self.log.verticalScrollBar().value()))
        return super().eventFilter(obj,event)
    def scroll_bottom(self):
        if self.follow:
            bar=self.log.verticalScrollBar()
            bar.setValue(bar.maximum())
    def reply(self):
        if self.reply_in_progress:
            return
        self.reply_in_progress=True
        try:
            self._reply()
        finally:
            self.reply_in_progress=False

    def _reply(self):
        if self.worker is not None and not self.worker.isRunning():
            return  # Pending Qt completion signal owns this worker.
        if self.quit_pending:
            return
        if self.history_clearing:
            self.set_status('Удаляю историю…')
            return
        if getattr(self,'image_worker',None) is not None:
            self.set_status('Подожди, фото ещё подготавливается.')
            return
        if self.worker and self.worker.isRunning() and self.worker.mode in ("chat","document","image","screen","search"):
            self.worker.requestInterruption()
            self.set_status("Отменяю…")
            return
        if getattr(self,'voice_worker',None) is not None:
            self.voice_worker.stop()
            return
        q=self.entry.text().strip()
        if (not q and not self.attachments) or (self.worker and self.worker.isRunning()):
            return
        action=command(q)
        mode="animation" if action else route(q)
        data=None
        if self.demo and not action:
            mode = 'demo'
        if mode=="chat":
            from websearch import followup
            expanded=followup(q,permitted_pairs(self.history_rows[-12:], frozenset({'chat','search'})))
            if expanded:
                mode="search"
                data=expanded
        if self.attachments and not self.demo:
            action=None
            mode='image'
            # QImage values are read-only snapshots, encoded by Brain off the GUI thread.
            data=[QImage(image) for image in self.attachments]
            q=q or 'Опиши изображение.'
            q+=f' [Фото: {len(data)}]'

        if mode=='search':
            if not self.prefs.get('internet',True):
                self.set_status('Интернет-поиск отключён в настройках.')
                return
            if (data or sensitive_search(q)) and QMessageBox.question(self.dialog,'Конфиденциальность','Отправить в Kit Core только этот поисковый запрос?\n'+str(data or q))!=QMessageBox.StandardButton.Yes:
                return
        if mode=='document':
            data,_=QFileDialog.getOpenFileName(self.dialog,'Выбери документ','','Документы (*.txt *.md *.pdf *.docx *.xlsx *.csv *.py)')
            if not data:
                return
            if QMessageBox.question(self.dialog, 'Документ', 'Передать извлечённый текст выбранного документа в Kit Core для анализа?') != QMessageBox.StandardButton.Yes:
                return
        if mode=='screen':
            if QMessageBox.question(self.dialog,'Экран','Разрешить локальный анализ снимка экрана?')!=QMessageBox.StandardButton.Yes:
                return
            data=self.screen().grabWindow(0).toImage()
        if mode!='image' and q.lower().strip()=='сохрани ответ':
            rows=[(role, text) for role,text,_ in self.history_rows[-10:]]
            answer=next((c for r,c in reversed(rows) if r=='assistant'),'')
            path,_=QFileDialog.getSaveFileName(self.dialog,'Сохранить ответ','Ответ.txt','Текст (*.txt)')
            if path:
                self.export_text(path,answer)
            return
        if self.quit_pending or self.history_clearing:
            return
        self.resume_animation(wake=True)
        self.entry.clear()
        self.attachments.clear()
        self.refresh_attachments()
        self.attach.setEnabled(False)
        self.send.setEnabled(False)
        self.entry.setEnabled(False)
        self.pending_question=q
        self.pending_error=None
        self.pending_status="…"
        self.follow=True
        self.render_history()
        self.fit_chat()
        self.scroll_bottom()
        QTimer.singleShot(0,self.scroll_bottom)
        self.storage_warning = ''
        if action:
            state, data = action
            self.face.set(state, 5 if state not in ('lie','sleep','back') else 0)
        else:
            self.set_status({'search':'Ищу информацию…','app':'Выполняю команду…'}.get(mode,'Кить думает…'))
            self.face.start_work()
        self.worker=Brain(q,self.think.isChecked(),self,mode,data)
        if mode in ('chat','document','image','screen','search'):
            if mode in ('image','screen','search'):
                self.set_status('Ищу информацию…' if mode=='search' else 'Анализирую фото…')
            self.send.setEnabled(True)
            self.send.setToolTip('Отменить')
            self.send.setAccessibleName('Отменить')
            self.send_cancel=True
            self.update_icons()
        self.worker.progress.connect(self.set_status)
        self.worker.emotion.connect(lambda state:self.face.set(state if state!='idle' else 'sit',6))
        self.worker.chunk.connect(self.add_chunk)
        self.worker.storage_warning.connect(self.on_storage_warning)
        self.worker.result.connect(self.complete)
        self.worker.error.connect(self.failed)
        self.worker.finished.connect(self.ready)
        self.worker.start()
    def chat_colors(self):
        return CHAT_THEMES[self.prefs['theme']]

    def colors(self):
        c=self.chat_colors()
        return (c['window'],c['panel'],c['text'],c['secondary'],c['hover'],c['row'],c['border'])
    def style(self):
        c=self.chat_colors()
        return f"""
        QWidget {{font-family:"Segoe UI";font-size:14px;font-weight:400;color:{c['text']};}}
        QDialog, QWidget#glass, QScrollArea, QStackedWidget, QWidget#resizeGrip {{background:transparent;border:0;}}
        QDialog#codeViewer {{background:{c['window']};}}
        QTextEdit#codeEditor {{background:{c['row']};color:{c['text']};border:1px solid {c['border']};border-radius:12px;padding:8px;font-family:Consolas;font-size:14px;}}
        QScrollArea#messages {{background:{c['window']};border:0;}}
        QWidget#settingsBody {{background:{c['window']};}}
        QLabel,QCheckBox {{color:{c['text']};background:transparent;}}
        QLabel#chatTitle {{font-size:19px;font-weight:700;}}
        QLabel#chatStatus {{font-size:13px;color:{c['secondary']};padding:4px 8px;}}
        QLabel#settingsHeading {{font-weight:600;font-size:14px;padding-top:5px;}}
        QLineEdit,QTextBrowser,QTextEdit#messageEntry {{background:{c['row']};border:1px solid {c['border']};border-radius:15px;padding:8px;color:{c['text']};selection-background-color:{c['focus']};selection-color:{c['window']};}}
        QLineEdit,QTextEdit#messageEntry {{padding:7px 10px;}}
        QLineEdit:focus,QTextBrowser:focus,QTextEdit#messageEntry:focus {{border:1px solid {c['focus']};}}
        QLineEdit:disabled,QTextEdit#messageEntry:disabled {{color:{c['disabledText']};background:{c['disabled']};}}
        QPushButton,QComboBox {{background:{c['tile']};border:1px solid transparent;border-radius:13px;padding:9px;color:{c['text']};font-weight:600;min-height:18px;}}
        QPushButton:hover,QComboBox:hover {{background:{c['hover']};}}
        QPushButton:pressed {{background:{c['row']};}}
        QPushButton:disabled {{background:{c['disabled']};color:{c['disabledText']};}}
        QPushButton:focus,QComboBox:focus {{border:1px solid {c['focus']};}}
        QPushButton#iconButton,QPushButton#sendButton {{padding:0;border:1px solid transparent;border-radius:15px;}}
        QWidget#voiceBar {{background:{c['row']};border:0;border-radius:14px;}}
        QLabel#voiceCaption {{color:{c['text']};font-size:13px;font-weight:500;}}
        QPushButton:checked {{background:{c['button']};color:{c['buttonText']};border-radius:13px;}}
        QPushButton#iconButton {{background:{c['tile']};}}
        QPushButton#iconButton:hover {{background:{c['hover']};}}
        QPushButton#iconButton:disabled {{background:{c['disabled']};}}
        QPushButton#iconButton:focus,QPushButton#sendButton:focus {{border:1px solid {c['focus']};}}
        QPushButton#sendButton {{background:{c['button']};color:{c['buttonText']};}}
        QPushButton#sendButton:hover {{background:{c['focus']};}}
        QPushButton#sendButton:disabled {{background:{c['disabled']};color:{c['disabledText']};}}
        QCheckBox {{spacing:9px;min-height:28px;}}
        QCheckBox::indicator {{width:18px;height:18px;border:1px solid {c['border']};border-radius:5px;background:{c['row']};}}
        QCheckBox::indicator:checked {{background:{c['button']};border:4px solid {c['tile']};}}
        QCheckBox::indicator:focus {{border-color:{c['focus']};}}
        QComboBox {{padding-right:28px;}}
        QComboBox::drop-down {{border:0;width:26px;background:transparent;}}
        QComboBox::down-arrow {{image:url("{(ROOT / ('chevron_'+self.prefs['theme']+'.svg')).as_posix()}");width:12px;height:12px;}}
        QComboBox QAbstractItemView {{background:{c['panel']};color:{c['text']};selection-background-color:{c['hover']};border:1px solid {c['border']};padding:5px;}}
        QScrollBar:vertical {{width:8px;background:transparent;margin:2px;}}
        QScrollBar::handle:vertical {{background:{c['border']};min-height:30px;border-radius:3px;}}
        QScrollBar::handle:vertical:hover {{background:{c['secondary']};}}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
        QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}}
        QProgressBar {{background:{c['row']};border:0;border-radius:4px;}}
        QProgressBar::chunk {{background:{c['button']};border-radius:4px;}}
        QSlider::groove:horizontal {{height:5px;background:{c['tile']};border-radius:2px;}}
        QSlider::sub-page:horizontal {{background:{c['focus']};border-radius:2px;}}
        QSlider::handle:horizontal {{background:{c['panel']};border:2px solid {c['focus']};width:16px;margin:-6px 0;border-radius:9px;}}
        QSlider[editing="false"]::sub-page:horizontal {{background:{c['secondary']};}}
        QSlider[editing="false"]::handle:horizontal {{border-color:{c['secondary']};}}
        """

    def clear_theme_fade(self):
        animation,self.theme_animation=self.theme_animation,None
        overlay,self.theme_overlay=self.theme_overlay,None
        if animation is not None:
            animation.stop()
        if overlay is not None:
            overlay.hide()
            overlay.deleteLater()

    def apply_theme(self, previous=None):
        if not self.dialog:
            return
        self.dialog.bg=self.colors()[0]
        self.dialog.edge=self.colors()[6]
        self.dialog.setStyleSheet(self.style())
        self.dialog.update()
        self.update_icons()
        # Recolor pending messages too; history and pending state remain unchanged.
        self.render_history()
        if previous is not None and not previous.isNull() and self.dialog.isVisible():
            self.clear_theme_fade()
            overlay=QLabel(self.dialog)
            overlay.setStyleSheet('background:transparent;border:0;padding:0;')
            overlay.setPixmap(previous)
            overlay.setScaledContents(True)
            overlay.setGeometry(self.dialog.rect())
            overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            overlay.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            effect=QGraphicsOpacityEffect(overlay)
            effect.setOpacity(1.0)
            overlay.setGraphicsEffect(effect)
            animation=QPropertyAnimation(effect,b'opacity',overlay)
            animation.setDuration(240)
            animation.setStartValue(1.0)
            animation.setEndValue(0.0)
            animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
            self.theme_overlay=overlay
            self.theme_animation=animation
            animation.finished.connect(self.clear_theme_fade)
            overlay.show()
            overlay.raise_()
            animation.start()
    def icon_button(self,name,tip,callback):
        button=QPushButton() if name in ('plus','mic','send') else RoundIconButton(self,name)
        button.setObjectName('sendButton' if name=='send' else 'iconButton')
        button.setFixedSize(42,42)
        button.setIconSize(QSize(24,24))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.clicked.connect(callback)
        if name not in ('plus','mic','send'):
            button.setFixedSize(36,36)
            button.setStyleSheet('background:transparent;border:0;padding:0;')
        if not hasattr(self,'icons'):
            self.icons=[]
        self.icons.append((button,name))
        return button
    def update_icons(self):
        from PySide6.QtSvg import QSvgRenderer
        from PySide6.QtCore import QByteArray
        paths={'plus':'<path d="M12 5v14M5 12h14"/>','help':'<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4 3c-1 1-1 1-1 2m0 3h.01"/>', 'settings':'<path d="M12 2h1.5l.7 3 2 .9 2.7-1.5 2.1 2.1-1.5 2.7.9 2 3 .7v3l-3 .7-.9 2 1.5 2.7-2.1 2.1-2.7-1.5-2 .9-.7 3h-3l-.7-3-2-.9-2.7 1.5-2.1-2.1 1.5-2.7-.9-2-3-.7v-3l3-.7.9-2-1.5-2.7 2.1-2.1 2.7 1.5 2-.9.7-3z" transform="translate(1 0) scale(.88)"/><circle cx="11.56" cy="11.88" r="3.1"/>','close':'<path d="m6 6 12 12M18 6 6 18"/>','mic':'<rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3m-3 0h6"/>','send':'<path d="m22 2-7 20-4-9-9-4 20-7ZM22 2 11 13"/>','back':'<path d="m14 6-6 6 6 6"/>'}
        paths['stop']='<rect x="6" y="6" width="12" height="12" rx="2"/>'
        paths['character']='<path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="3"/>'
        paths['character_hidden']=paths['character']+'<path d="M3 3l18 18"/>'
        c=self.chat_colors()
        for button,name in self.icons:
            glyph='stop' if name=='send' and getattr(self,'send_cancel',False) else name
            if glyph=='character' and self.character_hidden:
                glyph='character_hidden'
            weight=3.2 if glyph in ('close','back') else 2.2
            def pixmap(color):
                svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{weight}" stroke-linecap="round" stroke-linejoin="round">{paths[glyph]}</svg>'
                pix=QPixmap(48,48)
                pix.fill(Qt.GlobalColor.transparent)
                painter=QPainter(pix)
                QSvgRenderer(QByteArray(svg.encode())).render(painter)
                painter.end()
                pix.setDevicePixelRatio(2)
                return pix
            icon=QIcon(pixmap(('#21854d' if self.prefs['theme']=='light' else '#64d69a') if name=='mic' and self.voice_state=='recording' else c['buttonText'] if name=='send' else c['text']))
            icon.addPixmap(pixmap(c['disabledText']),QIcon.Mode.Disabled)
            button.setIcon(icon)
    def toggle_help(self):
        if self.pages.currentWidget()!=self.chat_page:
            self.show_chat_page()
        if hasattr(self,'help_anim'):
            self.help_anim.stop()
            self.help_anim.deleteLater()
        panel=self.help_panel
        target=0 if panel.maximumHeight()>0 else 150
        self.help_anim=QPropertyAnimation(panel,b'maximumHeight',self)
        self.help_anim.setDuration(220)
        self.help_anim.setStartValue(panel.maximumHeight())
        self.help_anim.setEndValue(target)
        self.help_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.help_anim.start()
    def show_chat_page(self):
        if getattr(self,"voice_worker",None) and self.voice_worker.isRunning() and self.voice_worker.test:
            self.voice_worker.stop()
        self.pages.setCurrentWidget(self.chat_page)
    def settings(self):
        if self.quit_pending:
            return
        if not self.dialog:
            self.chat()
        elif not self.dialog.isVisible():
            self.toggle_chat(True)
        if self.pages.currentWidget()==self.settings_page:
            self.show_chat_page()
            return
        if getattr(self,'voice_worker',None) and self.voice_worker.isRunning() and not self.voice_worker.test:
            self.voice_worker.cancel()
        self.pages.setCurrentWidget(self.settings_page)
        if not (getattr(self,'voice_worker',None) and self.voice_worker.isRunning()):
            self.refresh_mics()
    def build_settings(self):
        d=self.settings_page=QWidget()
        self.pages.addWidget(d)
        outer=QVBoxLayout(d)
        outer.setContentsMargins(0,0,0,0)
        header=QHBoxLayout()
        header.addWidget(self.icon_button('back','Назад',self.show_chat_page))
        header.addWidget(QLabel('Настройки'),1)
        outer.addLayout(header)
        scroll=SmoothChatScroll(self,track_chat=False)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        body=QWidget()
        body.setObjectName("settingsBody")
        scroll.setWidget(body)
        body.installEventFilter(scroll)
        layout=QVBoxLayout(body)
        layout.setContentsMargins(4,4,4,4)
        layout.setSpacing(10)
        def heading(text):
            label=QLabel(text)
            label.setObjectName("settingsHeading")
            return label
        def switch_row(text,checked,theme_switch=False):
            row=QHBoxLayout()
            label=QLabel(text)
            label.setWordWrap(True)
            row.addWidget(label,1)
            switch=PillSwitch(self,checked,theme_switch)
            switch.setAccessibleName(text)
            row.addWidget(switch)
            layout.addLayout(row)
            return switch
        layout.addWidget(heading('Оформление'))
        theme=switch_row('Светлая тема',self.prefs['theme']=='light',True)
        theme.setToolTip('Луна — тёмная тема; солнце — светлая')
        def choices(title,items,current):
            layout.addWidget(heading(title))
            row=QHBoxLayout()
            row.setSpacing(6)
            group=QButtonGroup(d)
            group.setExclusive(True)
            for value,caption,weight,px,tip in items:
                button=QPushButton(caption)
                button.setCheckable(True)
                button.setMinimumHeight(40)
                button.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
                button.setStyleSheet(f'QPushButton {{font-size:{px}px;font-weight:{weight};padding:4px;}}')
                button.setAccessibleName(tip)
                button.setToolTip(tip)
                group.addButton(button,value)
                row.addWidget(button,1)
                button.setChecked(value==current)
            layout.addLayout(row)
            return group
        text_size=choices('Размер текста',[(13,'А',400,13,'Мелкий текст'),(15,'А',400,17,'Обычный текст'),(17,'А',400,21,'Крупный текст')],self.prefs.get('text_size',15) if self.prefs.get('text_size',15) in (13,15,17) else 15)
        text_weight=choices('Толщина текста',[(300,'А',300,19,'Тонкий'),(400,'А',400,19,'Обычный'),(600,'А',600,19,'Полужирный')],self.prefs['text_weight'])
        layout.addWidget(heading('Микрофон'))
        mic=ChoiceBox()
        layout.addWidget(mic)
        mic.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        mic.setMinimumContentsLength(12)
        mic.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        status=QLabel()
        status.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        status.setWordWrap(True)
        layout.addWidget(status)
        def refresh():
            selected=self.prefs.get('mic')
            mic.blockSignals(True)
            mic.clear()
            mic.addItem('Системный микрофон',None)
            try:
                for label, key in ([] if self.demo else devices()):
                    mic.addItem(label,key)
                status.setText('Выбери устройство и проверь запись.' if mic.count()>1 else 'Устройства ввода не найдены.')
            except Exception as e:
                status.setText(str(e))
            idx=mic.findData(selected)
            if idx<0 and isinstance(selected,str):
                idx=mic.findData(selected.split(' | ',1)[-1])
            mic.setCurrentIndex(max(0,idx))
            self.prefs['mic']=mic.currentData()
            mic.blockSignals(False)
        self.refresh_mics=refresh
        refresh_btn=QPushButton('Обновить устройства')
        refresh_btn.clicked.connect(refresh)
        layout.addWidget(refresh_btn)
        refresh()
        layout.addWidget(heading('Чувствительность микрофона'))
        meter=QProgressBar()
        meter.setRange(0,100)
        meter.setTextVisible(False)
        meter.setFixedHeight(8)
        layout.addWidget(meter)
        threshold=IntentSlider(Qt.Orientation.Horizontal)
        threshold.kit_owner=self
        threshold.setRange(30,75)
        threshold.setValue(-int(self.prefs.get('threshold',-50)))
        layout.addWidget(threshold)
        threshold.setToolTip('Вправо — слышит более тихий голос; влево — игнорирует больше шума')
        test=QPushButton('Проверить микрофон')
        layout.addWidget(test)
        def check():
            if self.demo or self.quit_pending or self.history_clearing or self.reply_in_progress:
                return
            if getattr(self,'voice_worker',None) is not None:
                if self.voice_worker.test:
                    self.voice_worker.stop()
                return
            if self.worker and self.worker.isRunning():
                return
            test.setText('Остановить проверку')
            status.setText('Говори в микрофон')
            self.voice_worker=Voice(self,device=mic.currentData(),test=True)
            self.voice_worker.level.connect(meter.setValue)
            self.voice_worker.error.connect(status.setText)
            self.test_controls=(test,meter)
            self.voice_worker.finished.connect(self.voice_test_finished)
            self.voice_worker.start()
        test.clicked.connect(check)
        playback=QPushButton('Прослушать последнюю запись')
        layout.addWidget(playback)
        def play_recording():
            if self.quit_pending:
                return
            import threading
            if not getattr(self,'last_voice_audio',None):
                status.setText('Сначала запиши голос в чате.')
                return
            # Windows memory playback is synchronous; keep it off the GUI thread.
            if getattr(self, 'playback_thread', None) and self.playback_thread.is_alive():
                return
            data=self.last_voice_audio
            def play():
                import winsound
                try:
                    winsound.PlaySound(data,winsound.SND_MEMORY | winsound.SND_NODEFAULT)
                except RuntimeError:
                    pass
            self.playback_thread = threading.Thread(target=play, daemon=True, name='kit-playback')
            self.playback_thread.start()
        playback.clicked.connect(play_recording)
        if self.release_mode:
            from windows_startup import enabled, set_enabled
            try:
                startup = switch_row('Запускать вместе с Windows', enabled())
                def change_startup(value):
                    if self.quit_pending:
                        return
                    try:
                        set_enabled(value)
                    except (OSError, RuntimeError) as error:
                        startup.blockSignals(True)
                        startup.setChecked(not value)
                        startup.blockSignals(False)
                        status.setText(str(error))
                startup.toggled.connect(change_startup)
            except (OSError, RuntimeError):
                status.setText('Автозапуск недоступен в этом окружении.')
        internet=switch_row('Интернет-поиск по команде',bool(self.prefs.get('internet',True)))
        search_note=QLabel('Управляет командами поиска в клиенте. Политика инструментов Core проверяется отдельно.')
        search_note.setWordWrap(True)
        layout.addWidget(search_note)
        # Core does not currently implement this parameter. Do not expose a no-op switch.
        self.think=QCheckBox(self.settings_page)
        self.think.setChecked(bool(self.prefs.get('deep_think',False)))
        self.think.hide()
        if getattr(self,'corrector',None) is not None:
            layout.addWidget(heading('Автокорректор'))
            corrector_switch=switch_row('Ctrl+Shift+K',self.corrector.enabled)
            description=QLabel('Выдели текст в другом приложении и нажми горячие клавиши. Исправление выполняется локально, с автоматической заменой выделения. Проверь результат важных текстов.')
            description.setWordWrap(True)
            layout.addWidget(description)
            def toggle_corrector(active):
                if self.quit_pending:
                    return
                enabled=self.corrector.enable(active)
                if enabled!=active:
                    corrector_switch.blockSignals(True)
                    corrector_switch.setChecked(enabled)
                    corrector_switch.blockSignals(False)
                    description.setText('Горячая клавиша занята или недоступна.')
                self.prefs['corrector_enabled']=enabled
                self.persist_window_preferences()
            corrector_switch.toggled.connect(toggle_corrector)
        clear_button=QPushButton('Удалить локальную историю')
        clear_button.clicked.connect(self.clear_history)
        layout.addWidget(clear_button)
        link=QPushButton('Открыть ChatGPT')
        link.clicked.connect(self.chrome)
        layout.addWidget(link)
        layout.addStretch()
        def commit(*_):
            if self.quit_pending:
                return
            old=tuple(self.prefs.get(k) for k in ('theme','text_size','text_weight'))
            next_theme='light' if theme.isChecked() else 'dark'
            previous=self.dialog.grab() if old[0]!=next_theme and self.dialog.isVisible() else None
            self.clear_theme_fade() if old[0]!=next_theme else None
            self.prefs.update(text_size=text_size.checkedId(),text_weight=text_weight.checkedId(),theme='light' if theme.isChecked() else 'dark',palette='cream',mic=mic.currentData(),internet=internet.isChecked(),deep_think=self.think.isChecked(),threshold=-threshold.value())
            self.persist_window_preferences()
            new=tuple(self.prefs.get(k) for k in ('theme','text_size','text_weight'))
            if old!=new:
                self.apply_theme(previous)
        text_size.idClicked.connect(commit)
        text_weight.idClicked.connect(commit)
        theme.toggled.connect(commit)
        mic.currentIndexChanged.connect(commit)
        internet.toggled.connect(commit)
        self.think.toggled.connect(commit)
        threshold.sliderReleased.connect(commit)
        threshold.actionTriggered.connect(lambda _action: QTimer.singleShot(0,commit) if not threshold.isSliderDown() else None)
    def voice_test_finished(self):
        worker=self.voice_worker
        if worker is None or not worker.test:
            return
        test,meter=self.test_controls
        test.setText('Проверить микрофон')
        meter.setValue(0)
        self.voice_worker=None
        worker.deleteLater()
    def set_voice_state(self,state):
        self.voice_state=state
        self.voice_bar.setVisible(bool(state))
        self.voice_wave.setVisible(state=='recording')
        if state:
            self.voice_caption.setText({'opening':'Подключаю микрофон…','recording':'Слушаю…','processing':'Распознаю…'}[state])
            self.mic.setToolTip('Завершить запись' if state in ('opening','recording') else 'Распознавание речи')
            self.entry.setPlaceholderText({'opening':'Подключаю микрофон…','recording':'Говори…','processing':'Распознаю…'}[state])
        else:
            self.voice_wave.reset()
            self.mic.setToolTip('Микрофон')
            self.entry.setPlaceholderText('Напиши Кить…')
        self.mic.setAccessibleName(self.mic.toolTip())
        self.mic.setStyleSheet('QPushButton#iconButton {border:1px solid #30B857;}' if state=='recording' else '')
        self.update_icons()
        self.mic.update()
    def cancel_voice(self):
        worker=getattr(self,'voice_worker',None)
        if worker is not None and not worker.test:
            worker.cancel()
            self.voice_caption.setText('Отменяю…')
    def voice_input(self):
        if self.demo or self.quit_pending or self.history_clearing or self.reply_in_progress:
            return
        worker=getattr(self,'voice_worker',None)
        if worker is not None:
            if worker.test:
                worker.stop()
            elif self.voice_state in ('opening','recording'):
                worker.stop()
            return
        if self.worker and self.worker.isRunning():
            return
        # Do not create a worker, change the draft or enter recording state if
        # the model is missing. Recheck each click so installation needs no restart.
        try:
            local_model_path()
        except (RuntimeError, OSError) as error:
            message='Микрофон: '+str(error)
            self.voice_notice(message, log=message!=getattr(self,'_voice_model_notice',None))
            self._voice_model_notice=message
            return
        self._voice_model_notice=None
        self.resume_animation(wake=True)
        self.voice_draft=self.entry.text()
        self.voice_final=None
        self.voice_error=None
        self.set_status('')
        self.voice_wave.reset()
        self.set_voice_state('opening')
        self.voice_worker=Voice(self,device=self.prefs.get('mic'),threshold=int(self.prefs.get('threshold',-45)))
        self.last_voice_audio=None
        self.voice_worker.recording.connect(self.voice_recording)
        self.voice_worker.captured.connect(self.store_voice_audio)
        self.voice_worker.partial.connect(self.voice_preview)
        self.voice_worker.level.connect(self.voice_level)
        self.voice_worker.processing.connect(self.voice_processing)
        self.voice_worker.result.connect(self.voice_result)
        self.voice_worker.error.connect(self.voice_failed)
        self.voice_worker.finished.connect(self.voice_finished)
        self.voice_worker.start()
    def voice_recording(self):
        if self.voice_worker is not None and not self.voice_worker.cancelled:
            self.set_voice_state('recording')
    def voice_processing(self):
        if self.voice_worker is not None and not self.voice_worker.cancelled:
            self.set_voice_state('processing')
    def store_voice_audio(self,data):
        self.last_voice_audio=data
    def voice_preview(self,text):
        if self.voice_worker is not None and not self.voice_worker.cancelled:
            self.entry.setText(text)
    def voice_level(self,value):
        if self.voice_state=='recording' and self.voice_worker is not None and not self.voice_worker.cancelled:
            self.voice_wave.push(value)
    def voice_result(self,text):
        self.voice_final=text
    def voice_failed(self,error):
        self.voice_error=error
    def voice_notice(self,text, *, log=True):
        self.status_timer.stop()
        self.chat_status.setText(text)
        self.chat_status.setVisible(bool(text))
        if text and log:
            print('[Kit Voice] '+text,flush=True)
    def voice_finished(self):
        worker=self.voice_worker
        if worker is None or worker.test:
            return
        cancelled=worker.cancelled
        self.voice_worker=None
        worker.deleteLater()
        self.set_voice_state('')
        if cancelled:
            self.entry.setText(self.voice_draft)
            self.set_status('')
            return
        if self.voice_error:
            self.entry.setText(self.voice_draft)
            self.voice_notice('Микрофон: '+self.voice_error)
            return
        if self.voice_final and self.voice_final.strip():
            self.entry.setText(self.voice_final.strip())
            self.set_status('')
            print('[Kit Voice] Распознавание успешно.',flush=True)
            if not self.quit_pending and not self.history_clearing and not self.reply_in_progress and not self.attachments and self.dialog.isVisible() and self.pages.currentWidget()==self.chat_page:
                # The worker is already finished and its reference cleared above.
                self.reply()
            else:
                self.voice_notice('Текст готов. Нажми отправить.')
        else:
            self.entry.setText(self.voice_draft)
            self.voice_notice('Речь не распознана. Проверь запись и чувствительность.')
    def add_chunk(self,part):
        if self.pending_status != "Готовлю ответ…":
            self.set_status("Готовлю ответ…")

        self.schedule_fit()
        self.scroll_bottom()
    def on_storage_warning(self, message):
        self.storage_warning = message

    def complete(self,answer):
        if self.pending_question is not None:
            origin = self.worker.mode if self.worker is not None else "local"
            self.history_rows.extend([('user',self.pending_question,origin),('assistant',answer,origin)])
            self.history_rows = self.history_rows[-100:]
        self.pending_question=None
        self.pending_error=None
        self.render_history()
        self.set_status(self.storage_warning)
    def failed(self,error):
        self.face.set('sad',5)
        self.pending_error='Ошибка: '+error
        self.render_history()
        self.chat_status.hide()
    def ready(self):


        if self.face.working:
            self.face.finish_work()
        self.send_cancel=False
        self.update_icons()
        self.attach.setEnabled(not self.demo)
        self.send.setToolTip("Отправить")
        self.send.setAccessibleName("Отправить")
        self.send.setEnabled(True)
        self.entry.setEnabled(True)
        self.entry.setFocus()
        if self.worker and not self.worker.isRunning():
            self.worker.deleteLater()
            self.worker=None

if __name__=='__main__':
    # Participant entry point; owner access is not part of this distribution.
    from kit_participant_first_run import launch
    sys.exit(launch(sys.modules[__name__]))
