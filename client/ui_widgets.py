"""Reusable chat controls, window geometry and scroll behavior."""

from PySide6.QtCore import (
    QEasingCurve, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QCursor, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication, QAbstractButton, QComboBox, QDialog, QLabel, QPushButton,
    QScrollArea, QSlider, QWidget,
)

from window_geometry import resize_bounds


class RoundIconButton(QPushButton):
    """Paint the full hit area consistently, independently of native QSS frames."""
    def __init__(self, owner, name):
        super().__init__()
        self.owner=owner
        self.name=name
        self.setStyleSheet("background:transparent;border:0;padding:0;")
    def paintEvent(self, event):
        c=self.owner.chat_colors()
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect=QRectF(self.rect()).adjusted(1,1,-1,-1)
        # No permanent circle or tile behind header icons. Keyboard focus remains visible.
        if self.hasFocus() and self.window().isActiveWindow():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(c['focus']),1.2))
            p.drawRoundedRect(rect,10,10)
        size=self.iconSize()
        icon_rect=QRect((self.width()-size.width())//2,(self.height()-size.height())//2,size.width(),size.height())
        self.icon().paint(p,icon_rect,Qt.AlignmentFlag.AlignCenter,QIcon.Mode.Normal if self.isEnabled() else QIcon.Mode.Disabled)


class PillSwitch(QAbstractButton):
    def __init__(self, owner, checked=False, theme_switch=False):
        super().__init__()
        self.owner=owner
        self.theme_switch=theme_switch
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(84 if theme_switch else 64,34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("background:transparent;border:0;")
        self.position=float(checked)
        self._theme_locked_until=0.0
        self.motion=QVariantAnimation(self)
        self.motion.setDuration(160)
        self.motion.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.motion.valueChanged.connect(self._position)
        self.toggled.connect(self._animate)
    def _position(self,value):
        self.position=float(value)
        self.update()
    def nextCheckState(self):
        if self.theme_switch:
            from time import monotonic
            if monotonic()<self._theme_locked_until or self.owner.theme_overlay is not None:
                return
        super().nextCheckState()
    def _animate(self,value):
        if self.theme_switch:
            from time import monotonic
            self._theme_locked_until=monotonic()+.28
        self.motion.stop()
        self.motion.setStartValue(self.position)
        self.motion.setEndValue(float(value))
        self.motion.start()
    def paintEvent(self,event):
        c=self.owner.chat_colors()
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect=QRectF(1,2,self.width()-2,self.height()-4)
        light=self.owner.prefs['theme']=='light'
        off=QColor('#deddd9' if light else '#414245')
        on=QColor('#353639' if light else '#eeedeb')
        t=self.position if not self.theme_switch else 0.
        track=QColor(round(off.red()+(on.red()-off.red())*t),round(off.green()+(on.green()-off.green())*t),round(off.blue()+(on.blue()-off.blue())*t))
        p.setPen(QPen(QColor(c['focus']),1.5) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(rect,15,15)
        diameter=26
        x=4+(self.width()-8-diameter)*self.position
        if self.theme_switch:
            knob=QColor(c['button'])
        else:
            a=QColor('#faf9f6')
            b=QColor('#faf9f6' if light else '#353639')
            knob=QColor(round(a.red()+(b.red()-a.red())*t),round(a.green()+(b.green()-a.green())*t),round(a.blue()+(b.blue()-a.blue())*t))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(knob)
        p.drawRoundedRect(QRectF(x,4,diameter,diameter),13,13)
        if self.theme_switch:
            # Both symbols are drawn with paths, independent of emoji/font support.
            for i,cx in enumerate((17,self.width()-17)):
                color=c['buttonText'] if (i==0 and self.position<.5) or (i==1 and self.position>=.5) else c['secondary']
                p.setPen(QPen(QColor(color),1.6))
                p.setBrush(Qt.BrushStyle.NoBrush)
                if i==0:
                    path=QPainterPath()
                    path.moveTo(cx+3,10)
                    path.cubicTo(cx-7,8,cx-9,24,cx+3,24)
                    path.cubicTo(cx-3,21,cx-3,14,cx+3,10)
                    p.drawPath(path)
                else:
                    p.drawEllipse(QRectF(cx-4,13,8,8))
                    import math
                    for j in range(8):
                        a=j*math.pi/4
                        p.drawLine(QPointF(cx+6*math.cos(a),17+6*math.sin(a)),QPointF(cx+8*math.cos(a),17+8*math.sin(a)))


class VoiceWave(QWidget):
    """Only repainted on actual recording-level signals; no running timer."""
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        self.levels=[0]*23
        self.setFixedHeight(32)
        self.setMinimumWidth(75)
        self.setAccessibleName('Уровень звука микрофона')
    def push(self,value):
        self.levels=self.levels[1:]+[max(0,min(1,(value-20)/65))]
        self.update()
    def reset(self):
        self.levels=[0]*23
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#268552' if self.owner.prefs['theme']=='light' else '#64d69a'))
        step=self.width()/len(self.levels)
        w=max(1,min(3,step-1))
        for i,v in enumerate(self.levels):
            h=3+25*v
            p.drawRoundedRect(QRectF(i*step+(step-w)/2,(self.height()-h)/2,w,h),w/2,w/2)


class ChoiceBox(QComboBox):
    def wheelEvent(self, event):
        event.ignore()

class IntentSlider(QSlider):
    def __init__(self, *args):
        super().__init__(*args)
        self._dragging=False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(30)
        self.setStyleSheet("background:transparent;border:0;")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
    def wheelEvent(self,event):
        event.ignore()
    def _move(self,event):
        fraction=max(0.,min(1.,(event.position().x()-11)/max(1,self.width()-22)))
        self.setValue(round(self.minimum()+fraction*(self.maximum()-self.minimum())))
    def mousePressEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton:
            event.ignore()
            return
        self._dragging=True
        self.setSliderDown(True)
        self.grabMouse()
        self.update()
        event.accept()
    def mouseMoveEvent(self,event):
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton:
            self._move(event)
        event.accept()
    def mouseReleaseEvent(self,event):
        if self._dragging and event.button()==Qt.MouseButton.LeftButton:
            self._dragging=False
            self.setSliderDown(False)
            self.releaseMouse()
            self.update()
            event.accept()
            return
        event.ignore()
    def hideEvent(self,event):
        if self._dragging:
            self._dragging=False
            self.setSliderDown(False)
            self.releaseMouse()
        super().hideEvent(event)
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal=self.palette()
        from PySide6.QtGui import QPalette
        track=pal.color(QPalette.ColorRole.Mid)
        fg=pal.color(QPalette.ColorRole.WindowText)
        bg=pal.color(QPalette.ColorRole.Base)
        # The stylesheet supplies text/foreground; explicit theme colors avoid native square handles.
        owner=getattr(self,'kit_owner',None)
        if owner is not None:
            c=owner.chat_colors()
            track=QColor(c['tile'])
            fg=QColor(c['secondary'])
            bg=QColor(c['panel'])
        y=self.height()/2
        width=max(1,self.width()-22)
        f=(self.value()-self.minimum())/max(1,self.maximum()-self.minimum())
        x=11+width*f
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(11,y-3,width,6),3,3)
        p.setBrush(fg)
        p.drawRoundedRect(QRectF(11,y-3,width*f,6),3,3)
        p.setPen(QPen(fg,2 if self.hasFocus() or self._dragging else 1.5))
        p.setBrush(bg)
        p.drawEllipse(QRectF(x-10,y-10,20,20))

class DragTitle(QLabel):
    def __init__(self, dialog):
        super().__init__('Kit’ AI', dialog)
        self.dialog=dialog
        self.setCursor(Qt.CursorShape.OpenHandCursor)
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.dialog.begin_move(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)


class ResizeGrip(QWidget):
    """The resize cursor belongs to the narrow edge, not to the dialog."""
    def __init__(self, dialog, edges):
        super().__init__(dialog)
        self.dialog=dialog
        self.edges=edges
        self.setObjectName('resizeGrip')
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setCursor(QCursor(dialog.cursor_shape(edges)))
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.dialog.begin_resize(event.globalPosition().toPoint(),self.edges)
            event.accept()
            return
        super().mousePressEvent(event)


class GlassDialog(QDialog):
    EDGE=10
    def __init__(self,owner,flags):
        # Independent top-level window: hiding the character must not hide chat.
        super().__init__(None,flags); self.owner=owner; self._resize_drag=None; self._move_drag=None
        self.geometry_timer=QTimer(self)
        self.geometry_timer.setSingleShot(True)
        self.geometry_timer.setInterval(350)
        self.geometry_timer.timeout.connect(self.save_geometry)
        self.grips=[]
        for edges in ((True,False,False,False),(False,True,False,False),
                      (False,False,True,False),(False,False,False,True),
                      (True,True,False,False),(False,True,True,False),
                      (True,False,False,True),(False,False,True,True)):
            self.grips.append(ResizeGrip(self,edges))
        self.layout_grips()
    def layout_grips(self):
        w,h=self.width(),self.height()
        m=self.EDGE
        c=16
        rects=((0,c,m,max(0,h-2*c)),(c,0,max(0,w-2*c),m),
               (w-m,c,m,max(0,h-2*c)),(c,h-m,max(0,w-2*c),m),
               (0,0,c,c),(w-c,0,c,c),(0,h-c,c,c),(w-c,h-c,c,c))
        for grip,rect in zip(self.grips,rects):
            grip.setGeometry(*rect)
            grip.raise_()
    @staticmethod
    def cursor_shape(edges):
        l,t,r,b=edges
        if (l and t) or (r and b):
            return Qt.CursorShape.SizeFDiagCursor
        if (r and t) or (l and b):
            return Qt.CursorShape.SizeBDiagCursor
        if l or r:
            return Qt.CursorShape.SizeHorCursor
        if t or b:
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor
    def begin_move(self,point):
        self.owner.chat_positioned=True
        self.unsetCursor()
        handle=self.windowHandle()
        if handle is not None and handle.startSystemMove():
            return
        self._move_drag=(point,self.pos())
        self.grabMouse(QCursor(Qt.CursorShape.ClosedHandCursor))
    def begin_resize(self,point,edges):
        flags=Qt.Edge(0)
        for enabled,flag in zip(edges,(Qt.Edge.LeftEdge,Qt.Edge.TopEdge,Qt.Edge.RightEdge,Qt.Edge.BottomEdge)):
            if enabled:
                flags |= flag
        self.owner.chat_positioned=True
        self.unsetCursor()
        handle=self.windowHandle()
        if handle is not None and handle.startSystemResize(flags):
            return
        g=self.geometry()
        self._resize_drag=(point,(g.x(),g.y(),g.width(),g.height()),edges)
        self.grabMouse(QCursor(self.cursor_shape(edges)))
    def mouseMoveEvent(self,event):
        if self._move_drag is not None or self._resize_drag is not None:
            if not event.buttons() & Qt.MouseButton.LeftButton:
                self._finish_drag()
                event.accept()
                return
            if self._move_drag is not None:
                origin,pos=self._move_drag
                self.move(pos+event.globalPosition().toPoint()-origin)
            else:
                origin,rect,edges=self._resize_drag
                delta=event.globalPosition().toPoint()-origin
                a=self.screen().availableGeometry()
                geometry=resize_bounds(rect,(delta.x(),delta.y()),edges,(self.minimumWidth(),self.minimumHeight()),(self.maximumWidth(),self.maximumHeight()),(a.x(),a.y(),a.width(),a.height()))
                if tuple((self.x(),self.y(),self.width(),self.height()))!=geometry:
                    self.setGeometry(*geometry)
            event.accept()
            return
        super().mouseMoveEvent(event)
    def _finish_drag(self):
        was_drag=self._resize_drag is not None or self._move_drag is not None
        self._resize_drag=None
        self._move_drag=None
        if QWidget.mouseGrabber() is self:
            self.releaseMouse()
        self.unsetCursor()
        if was_drag:
            self.geometry_timer.start()
    def mouseReleaseEvent(self,event):
        if (self._resize_drag is not None or self._move_drag is not None) and event.button()==Qt.MouseButton.LeftButton:
            self._finish_drag()
            event.accept()
            return
        super().mouseReleaseEvent(event)
    def event(self,event):
        from PySide6.QtCore import QEvent
        if event.type() in (QEvent.Type.UngrabMouse,QEvent.Type.WindowDeactivate) and hasattr(self,'_resize_drag'):
            if self._resize_drag is not None or self._move_drag is not None:
                self._finish_drag()
            else:
                self.unsetCursor()
        return super().event(event)
    def save_geometry(self):
        if getattr(self.owner,'chat_positioned',False) and self.owner.dialog is self:
            self.owner.remember_chat_size()
    def hideEvent(self,event):
        self._finish_drag()
        self.geometry_timer.stop()
        self.save_geometry()
        self.owner.clear_theme_fade()
        if hasattr(self.owner,'log'):
            self.owner.log.cancel_scroll()
        super().hideEvent(event)
    def closeEvent(self,event):
        # Alt+F4 and the header cross have the same safe behavior.
        if not self.owner.quit_pending:
            self.owner.chat_visible = False
            self.owner.prefs['chat_visible'] = False
            self.owner.persist_window_preferences()
        if getattr(self.owner,'character_hidden',False) and not (self.owner.tray and self.owner.tray.available):
            self.owner.set_character_hidden(False)
        worker=getattr(self.owner,'voice_worker',None)
        if worker is not None and worker.isRunning():
            worker.cancel()
        self.unsetCursor()
        super().closeEvent(event)
    def moveEvent(self,event):
        super().moveEvent(event)
        if self.isVisible():
            self.geometry_timer.start()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if event.oldSize()!=event.size():
            if getattr(self.owner,'theme_overlay',None) is not None:
                self.owner.clear_theme_fade()
            if hasattr(self,'grips'):
                self.layout_grips()
        if self.isVisible():
            self.geometry_timer.start()
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(0.5, 0.5, self.width()-1, self.height()-1, 22, 22)
        painter.setClipPath(path)
        if getattr(self, 'backdrop', None) is not None:
            painter.drawPixmap(self.rect(), self.backdrop)
        painter.fillPath(path, QColor(getattr(self,"bg", "#171717")))
        painter.setPen(QColor(getattr(self,"edge", "#45474B")))
        painter.drawPath(path)

class SmoothChatScroll(QScrollArea):
    """Short, interruptible wheel animation. Nothing runs when the wheel is idle."""
    def __init__(self,owner,track_chat=True):
        super().__init__()
        self.owner=owner
        self.target=None
        self.history_offset=None
        self.track_chat=track_chat
        self.motion=QPropertyAnimation(self.verticalScrollBar(),b'value',self)
        self.motion.setDuration(190)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.finished.connect(self._finished)
        bar=self.verticalScrollBar()
        bar.sliderPressed.connect(self.begin_user_scroll)
        bar.sliderReleased.connect(lambda: self._notify_position(bar.value()))
        bar.actionTriggered.connect(self._bar_action)
        bar.rangeChanged.connect(self._range_changed)
    def cancel_scroll(self):
        self.motion.stop()
        self.target=None
    def begin_user_scroll(self):
        self.cancel_scroll()
        self.history_offset=None
        if self.track_chat:
            self.owner.follow=False
    def begin_history_update(self):
        # Keep the original reading offset across overlapping batched renders.
        self.cancel_scroll()
        if getattr(self.owner,'follow',False):
            self.history_offset=None
        elif self.history_offset is None:
            self.history_offset=self.verticalScrollBar().value()
    def sync_history_position(self):
        if not self.track_chat or self.target is not None:
            return
        bar=self.verticalScrollBar()
        if getattr(self.owner,'follow',False):
            self.history_offset=None
            bar.setValue(bar.maximum())
        elif self.history_offset is not None:
            bar.setValue(min(self.history_offset,bar.maximum()))
    def _notify_position(self,value):
        if self.track_chat:
            self.owner.scroll_changed(value)
    def _finished(self):
        self.target=None
        self._notify_position(self.verticalScrollBar().value())
    def _bar_action(self,*_):
        self.begin_user_scroll()
        if self.track_chat:
            QTimer.singleShot(0,lambda:self._notify_position(self.verticalScrollBar().value()))
    def _range_changed(self,*_):
        if self.target is not None:
            bar=self.verticalScrollBar()
            target=max(bar.minimum(),min(self.target,bar.maximum()))
            if target!=self.target:
                self.cancel_scroll()
                self._notify_position(bar.value())
        self.sync_history_position()
    def wheelEvent(self,event):
        bar=self.verticalScrollBar()
        pixel=event.pixelDelta().y()
        angle=event.angleDelta().y()
        if not pixel and not angle:
            super().wheelEvent(event)
            return
        # Ctrl+wheel and horizontal gestures retain their ordinary Qt behavior.
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            super().wheelEvent(event)
            return
        if self.track_chat:
            self.history_offset=None
            self.owner.follow=False
        if pixel:
            self.cancel_scroll()
            bar.setValue(bar.value()-pixel)
            self._notify_position(bar.value())
            event.accept()
            return
        step=max(1,QApplication.wheelScrollLines())*32
        delta=-round(angle*step/120)
        value=bar.value()
        base=self.target if self.target is not None else value
        if (base-value)*delta<0:
            base=value
        target=max(bar.minimum(),min(bar.maximum(),base+delta))
        self.cancel_scroll()
        if target==value:
            self._notify_position(value)
            event.accept()
            return
        self.target=target
        self.motion.setStartValue(value)
        self.motion.setEndValue(target)
        self.motion.start()
        event.accept()
    def eventFilter(self,obj,event):
        from PySide6.QtCore import QEvent
        if event.type()==QEvent.Type.Wheel and obj is not self.viewport():
            self.wheelEvent(event)
            return event.isAccepted()
        return super().eventFilter(obj,event)
    def hideEvent(self,event):
        self.cancel_scroll()
        super().hideEvent(event)


