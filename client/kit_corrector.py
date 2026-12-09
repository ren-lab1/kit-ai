"""Windows global hotkey, selection capture and guarded clipboard replacement."""

import ctypes as C
from ctypes import wintypes as W
import os
import threading
import time

from PySide6.QtCore import (
    QObject, QAbstractNativeEventFilter, QTimer, Signal, QMimeData, QByteArray,
)
from PySide6.QtWidgets import QApplication, QToolTip
from PySide6.QtGui import QCursor

from corrector_engine import LIMIT, local_correct
from local_transport import LocalModelTransport

HOTKEY_LABEL = 'Ctrl+Shift+K'
HOTKEY_ID = 0x4B17


class _GUI(C.Structure):
    _fields_=[('cbSize',W.DWORD),('flags',W.DWORD),('hwndActive',W.HWND),('hwndFocus',W.HWND),('hwndCapture',W.HWND),('hwndMenuOwner',W.HWND),('hwndMoveSize',W.HWND),('hwndCaret',W.HWND),('rcCaret',W.RECT)]
class _KEY(C.Structure):
    _fields_=[('wVk',W.WORD),('wScan',W.WORD),('dwFlags',W.DWORD),('time',W.DWORD),('dwExtraInfo',C.c_size_t)]
class _MOUSE(C.Structure):
    _fields_=[('dx',W.LONG),('dy',W.LONG),('mouseData',W.DWORD),('dwFlags',W.DWORD),('time',W.DWORD),('dwExtraInfo',C.c_size_t)]
class _HARD(C.Structure):
    _fields_=[('uMsg',W.DWORD),('wParamL',W.WORD),('wParamH',W.WORD)]
class _UNION(C.Union):
    _fields_=[('ki',_KEY),('mi',_MOUSE),('hi',_HARD)]
class _INPUT(C.Structure):
    _fields_=[('type',W.DWORD),('u',_UNION)]

class Windows:
    def __init__(self):
        self.u=C.WinDLL('user32',use_last_error=True)
        types={
            'RegisterHotKey':([W.HWND,C.c_int,W.UINT,W.UINT],W.BOOL),
            'UnregisterHotKey':([W.HWND,C.c_int],W.BOOL),
            'GetForegroundWindow':([],W.HWND),
            'GetWindowThreadProcessId':([W.HWND,C.POINTER(W.DWORD)],W.DWORD),
            'GetGUIThreadInfo':([W.DWORD,C.POINTER(_GUI)],W.BOOL),
            'GetClipboardSequenceNumber':([],W.DWORD),
            'GetClipboardOwner':([],W.HWND),
            'GetAsyncKeyState':([C.c_int],C.c_short),
            'IsWindow':([W.HWND],W.BOOL),
            'SetForegroundWindow':([W.HWND],W.BOOL),
            'SendInput':([W.UINT,C.POINTER(_INPUT),C.c_int],W.UINT),
            'GetClassNameW':([W.HWND,W.LPWSTR,C.c_int],C.c_int),
            'GetWindowLongW':([W.HWND,C.c_int],W.LONG),
        }
        for name,(args,result) in types.items():
            fn=getattr(self.u,name)
            fn.argtypes=args
            fn.restype=result
    def foreground(self):
        hwnd=self.u.GetForegroundWindow()
        if not hwnd:
            return None
        pid=W.DWORD()
        tid=self.u.GetWindowThreadProcessId(hwnd,C.byref(pid))
        info=_GUI()
        info.cbSize=C.sizeof(info)
        if not tid or not self.u.GetGUIThreadInfo(tid,C.byref(info)) or not info.hwndFocus:
            return None
        focus=info.hwndFocus
        cls=C.create_unicode_buffer(256)
        self.u.GetClassNameW(focus,cls,256)
        if cls.value.lower()=='edit' and self.u.GetWindowLongW(focus,-16)&0x20:
            return None
        return (int(hwnd),int(focus),int(pid.value))
    def sequence(self):
        return self.u.GetClipboardSequenceNumber()
    def clipboard_owner_pid(self):
        hwnd = self.u.GetClipboardOwner()
        pid = W.DWORD()
        if hwnd:
            self.u.GetWindowThreadProcessId(hwnd, C.byref(pid))
        return int(pid.value)
    def keys_released(self):
        return not any(self.u.GetAsyncKeyState(k)&0x8000 for k in (0x10,0x11,0x12,0x5B,0x5C,0x4B,0x43,0x56))
    def chord(self,letter):
        if not self.keys_released():
            return False
        events=(_INPUT*4)()
        for i,(key,flags) in enumerate(((0x11,0),(ord(letter),0),(ord(letter),2),(0x11,2))):
            events[i].type=1
            events[i].u.ki=_KEY(key,0,flags,0,0)
        count=self.u.SendInput(4,events,C.sizeof(_INPUT))
        if count!=4:
            release=(_INPUT*2)()
            for i,key in enumerate((ord(letter),0x11)):
                release[i].type=1
                release[i].u.ki=_KEY(key,0,2,0,0)
            self.u.SendInput(2,release,C.sizeof(_INPUT))
        return count==4

class _Filter(QAbstractNativeEventFilter):
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
    def nativeEventFilter(self,eventType,message):
        if bytes(eventType) in (b'windows_generic_MSG',b'windows_dispatcher_MSG'):
            msg=W.MSG.from_address(int(message))
            if msg.message==0x0312 and msg.wParam==HOTKEY_ID:
                self.owner.trigger()
                return True,0
        return False,0

class Corrector(QObject):
    finished=Signal(int,str,str,bool)
    def __init__(self,kit):
        super().__init__(kit)
        self.kit=kit
        self.app=QApplication.instance()
        self.win=Windows()
        self.filter=_Filter(self)
        self.app.installNativeEventFilter(self.filter)
        self.enabled=False
        self.busy=False
        self.worker_active=False
        self.cancel_event=threading.Event()
        self.capture_busy=False
        self.paste_pending=False
        self.ticket=0
        self.target=None
        self.original=''
        self.corrected=''
        self.manual_result=''
        self.finished.connect(self.on_finished)
        self.app.aboutToQuit.connect(self.shutdown)
    def enable(self,enabled):
        if bool(enabled)==self.enabled:
            return self.enabled
        if enabled:
            self.enabled=bool(self.win.u.RegisterHotKey(None,HOTKEY_ID,0x0002|0x0004|0x4000,ord('K')))
            if not self.enabled:
                print('[Kit] Автокорректор: Ctrl+Shift+K уже занят или недоступен.',flush=True)
        else:
            self.win.u.UnregisterHotKey(None,HOTKEY_ID)
            self.enabled=False
            self.cancel_event.set()
            self.manual_result=''
            self.ticket+=1
            self.target=None
            self.original=""
            self.corrected=""
            self.busy=False
        return self.enabled
    def shutdown(self):
        self.cancel_event.set()
        self.manual_result=''
        self.enabled=False
        self.ticket+=1
        self.win.u.UnregisterHotKey(None,HOTKEY_ID)
        self.app.removeNativeEventFilter(self.filter)
    def trigger(self):
        if not self.enabled or self.busy or self.capture_busy or self.worker_active or self.paste_pending:
            return
        if any(w is not None and w.isRunning() for w in (getattr(self.kit,'worker',None),getattr(self.kit,'voice_worker',None))):
            self.notify('Сначала заверши текущий запрос или запись.')
            return
        target=self.win.foreground()
        if not target or target[2]==os.getpid():
            self.notify('Выдели текст в другом приложении.')
            return
        self.target=target
        self.capture_busy=True
        self.ticket+=1
        ticket=self.ticket
        self.capture(target,ticket,self.start_correction)
    def capture(self,target,ticket,callback):
        deadline=time.monotonic()+2
        def fail(reason):
            if ticket==self.ticket:
                self.capture_busy=False
                callback(None,reason)
        def ready():
            if ticket!=self.ticket or not self.enabled:
                self.capture_busy=False
                return
            if self.win.foreground()!=target:
                fail('Активное окно изменилось. Ничего не заменено.')
                return
            if not self.win.keys_released():
                if time.monotonic()<deadline:
                    QTimer.singleShot(40,ready)
                else:
                    fail('Отпусти горячие клавиши и повтори.')
                return
            clipboard=self.app.clipboard()
            seq=self.win.sequence()
            mime=clipboard.mimeData()
            snapshot=QMimeData()
            total=0
            # Preserve ordinary clipboard formats; refuse unusually large clipboard instead of destroying it.
            if mime is not None:
                try:
                    for fmt in mime.formats():
                        data=QByteArray(mime.data(fmt))
                        total+=data.size()
                        if total>8_000_000:
                            fail('В буфере обмена большой объект. Скопируй обычный текст и повтори.')
                            return
                        snapshot.setData(fmt,data)
                except RuntimeError:
                    fail('Буфер обмена занят. Повтори.')
                    return
            if self.win.sequence()!=seq or self.win.foreground()!=target:
                fail('Буфер обмена или окно изменились. Повтори.')
                return
            if not self.win.chord('C'):
                fail('Приложение не разрешило копирование.')
                return
            stop=time.monotonic()+1.5
            def poll():
                invalid = ticket!=self.ticket or not self.enabled
                now=self.win.sequence()
                if now==seq:
                    if time.monotonic()<stop:
                        QTimer.singleShot(35,poll)
                    else:
                        self.capture_busy=False
                        if not invalid:
                            fail('Не удалось скопировать выделенный текст.')
                    return
                if invalid:
                    self.capture_busy=False
                    if self.win.clipboard_owner_pid()==target[2] and self.win.sequence()==now:
                        clipboard.setMimeData(snapshot)
                    return
                if self.win.foreground()!=target:
                    if self.win.clipboard_owner_pid()==target[2] and self.win.sequence()==now:
                        clipboard.setMimeData(snapshot)
                    fail('Фокус изменился. Вставка отменена.')
                    return
                selected=clipboard.text()
                if self.win.clipboard_owner_pid() not in (0, target[2]) or self.win.sequence()!=now:
                    fail('Буфер обмена изменился. Повтори.')
                    return
                clipboard.setMimeData(snapshot)
                self.capture_busy=False
                if not selected.strip():
                    callback(None,'Выдели текст и повтори.')
                    return
                if len(selected)>LIMIT:
                    callback(None,'Выдели не больше 10000 символов.')
                    return
                callback(selected,'')
            QTimer.singleShot(60,poll)
        QTimer.singleShot(40,ready)
    def notify(self,message):
        # Never activate a dialog or steal the selection from the source app.
        print('[Kit] Автокорректор: '+message,flush=True)
        QToolTip.showText(QCursor.pos(),message)

    def reset(self):
        self.busy=False
        self.capture_busy=False
        self.target=None
        self.original=''
        self.corrected=''

    def start_correction(self,text,error):
        if error:
            self.reset()
            self.notify(error)
            return
        self.original=text
        self.manual_result=''
        self.corrected=''
        self.busy=True
        self.worker_active=True
        self.cancel_event=threading.Event()
        cancel=self.cancel_event
        ticket=self.ticket
        self.notify('Исправляю текст локально…')
        def work():
            result=''
            error=''
            report={}
            try:
                result=local_correct(text,opener=LocalModelTransport(cancel.is_set,deadline=time.monotonic()+240),report=report)
            except Exception as exc:
                error=str(exc) if isinstance(exc,(ValueError,RuntimeError)) else 'Не удалось получить исправление от локальной модели.'
            try:
                self.finished.emit(ticket,result,error,bool(report.get('partial')))
            except RuntimeError:
                pass
        threading.Thread(target=work,daemon=True,name='kit-local-corrector').start()

    def on_finished(self,ticket,result,error,partial=False):
        self.worker_active=False
        if ticket!=self.ticket or not self.enabled:
            return
        if error:
            self.reset()
            self.notify(error)
            return
        if result==self.original:
            self.reset()
            self.notify('Не все фрагменты проверены. Исходный текст сохранён.' if partial else 'Модель не предложила исправлений. Текст оставлен без изменений.')
            return
        self.manual_result=result
        target=self.target
        original=self.original
        if not target or not self.win.u.IsWindow(target[0]) or self.win.foreground()!=target:
            self.reset()
            self.notify('Окно изменилось. Можно скопировать результат через меню Кить.')
            return
        self.corrected=result
        self.capture_busy=True
        def verified(text,error):
            if ticket!=self.ticket or not self.enabled:
                return
            if error or text!=original or self.win.foreground()!=target:
                self.reset()
                self.notify('Выделение или окно изменилось. Ничего не заменено.')
                return
            # Preserve the clipboard immediately before paste. Never overwrite
            # a newer clipboard revision, even if it happens to contain equal text.
            if not self.win.keys_released():
                self.reset()
                self.notify('Клавиши ещё нажаты. Ничего не заменено.')
                return
            clipboard = self.app.clipboard()
            before = self.win.sequence()
            snapshot = QMimeData()
            total = 0
            mime = clipboard.mimeData()
            if mime is not None:
                try:
                    for fmt in mime.formats():
                        value = QByteArray(mime.data(fmt))
                        total += value.size()
                        if total > 8_000_000:
                            raise ValueError('large clipboard')
                        snapshot.setData(fmt, value)
                except (RuntimeError, ValueError):
                    self.reset()
                    self.notify('Буфер обмена занят или слишком велик. Ничего не заменено.')
                    return
            if self.win.sequence()!=before or self.win.foreground()!=target:
                self.reset()
                self.notify('Буфер обмена или окно изменились. Ничего не заменено.')
                return
            clipboard.setText(result)
            owned = self.win.sequence()
            self.paste_pending = True
            def restore():
                try:
                    if self.win.sequence()==owned and clipboard.text()==result and self.win.sequence()==owned:
                        clipboard.setMimeData(snapshot)
                finally:
                    self.paste_pending=False
            if self.win.foreground()!=target or not self.win.chord('V'):
                restore()
                self.reset()
                self.notify('Автовставка недоступна. Скопируй исправление через меню Кить.')
                return
            # Windows has no universal acknowledgement that another app has
            # consumed Ctrl+V. A short grace period is a best-effort compromise.
            QTimer.singleShot(750, restore)
            self.reset()
            self.notify('Частичная проверка: спорные фрагменты сохранены.' if partial else 'Исправление отправлено в выделение.')
        self.capture(target,ticket,verified)

    def copy_last_result(self):
        if self.enabled and not self.capture_busy and not self.paste_pending and self.manual_result and not self.kit.quit_pending:
            self.app.clipboard().setText(self.manual_result)
            self.manual_result=''
            self.notify('Исправление скопировано по твоей команде.')
