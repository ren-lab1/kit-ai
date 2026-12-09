"""Offline Kit AI onboarding preview for Windows."""
import re
import sys
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, QPropertyAnimation, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QCheckBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QStackedWidget, QTextBrowser, QToolButton,
    QVBoxLayout, QWidget,
)

from kit_onboarding_motion import JumpPreview, fitted_position


EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
DOCS = Path(__file__).resolve().with_name("kit_documents_preview.md")
# Visible bounds of the approved start frame in its original 220×212 widget.
REST_BOUNDS = (10, 76, 200, 132)
THEMES = {
    "dark": {
        "window": "#1b1c1e", "panel": "#252628", "row": "#292a2c",
        "tile": "#353639", "text": "#f5f4f2", "secondary": "#c0bfbe",
        "border": "#535457", "hover": "#414245", "focus": "#afafb1",
        "button": "#eeedeb", "buttonText": "#1b1c1e",
        "disabled": "#424346", "disabledText": "#d0cfcd",
    },
    "light": {
        "window": "#faf9f6", "panel": "#eeece8", "row": "#f0efec",
        "tile": "#e2e0db", "text": "#232426", "secondary": "#545556",
        "border": "#a9a8a4", "hover": "#d8d6d2", "focus": "#626368",
        "button": "#232426", "buttonText": "#faf9f6",
        "disabled": "#e7e5e0", "disabledText": "#525356",
    },
}


def valid_form(name, email, accepted):
    name, email = name.strip(), email.strip()
    return (
        accepted
        and 1 <= len(name) <= 80
        and name.isprintable()
        and len(email) <= 254
        and EMAIL_RE.fullmatch(email) is not None
        and email.isprintable()
    )


def split_documents(text):
    terms, separator, privacy = text.partition("\n## Политика конфиденциальности Кить\n")
    if not separator or not terms.startswith("## Пользовательское соглашение"):
        raise ValueError("Не удалось прочитать документы Кить.")
    return {
        "terms": ("Пользовательское соглашение", terms),
        "privacy": ("Политика конфиденциальности", separator.lstrip() + privacy),
    }


def text_font(widget, pixels, weight=QFont.Weight.Normal):
    font = QFont("Segoe UI")
    font.setPixelSize(pixels)
    font.setWeight(weight)
    widget.setFont(font)


def draw_glyph(painter, name, center, color):
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(center)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(color), 3.2 if name == "close" else 2.2,
                        Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin))
    if name == "close":
        painter.drawLine(QPointF(-6, -6), QPointF(6, 6))
        painter.drawLine(QPointF(6, -6), QPointF(-6, 6))
    elif name == "person":
        painter.drawEllipse(QRectF(-5, -10.5, 10, 10))
        painter.drawArc(QRectF(-10, 2, 20, 18), 15 * 16, 150 * 16)
    elif name == "mail":
        painter.drawRoundedRect(QRectF(-11, -8, 22, 16), 4, 4)
        flap = QPainterPath(QPointF(-9, -5))
        flap.lineTo(0, 1)
        flap.lineTo(9, -5)
        painter.drawPath(flap)
    elif name == "sun":
        painter.drawEllipse(QRectF(-4.5, -4.5, 9, 9))
        for step in range(8):
            painter.drawLine(QPointF(0, -8), QPointF(0, -11))
            painter.rotate(45)
    elif name == "moon":
        moon = QPainterPath(QPointF(4.8, -9))
        moon.cubicTo(-4, -11, -11, -4, -8.5, 3)
        moon.cubicTo(-6, 11, 3.5, 12, 9, 5.8)
        moon.cubicTo(1, 7, -3, -1, 4.8, -9)
        painter.drawPath(moon)
    painter.restore()


class GlyphTile(QWidget):
    def __init__(self, glyph, parent=None):
        super().__init__(parent)
        self.glyph = glyph
        self.colors = THEMES["dark"]
        self.setFixedSize(44, 44)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.colors["tile"]))
        painter.drawRoundedRect(QRectF(self.rect()), 15, 15)
        draw_glyph(painter, self.glyph, QPointF(22, 22), self.colors["text"])


class HeaderButton(QToolButton):
    def __init__(self, glyph, label, parent=None):
        super().__init__(parent)
        self.glyph = glyph
        self.colors = THEMES["dark"]
        self.setObjectName("onboardingTool")
        self.setFixedSize(42, 42)
        self.setAccessibleName(label)
        self.setToolTip(label)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        draw_glyph(painter, self.glyph, QPointF(21, 21), self.colors["text"])


class AgreementCheckBox(QCheckBox):
    def __init__(self, parent=None):
        super().__init__("Я принимаю", parent)
        self.colors = THEMES["dark"]
        self.setMinimumSize(117, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = self.colors
        top = (self.height() - 18) / 2
        painter.setPen(QPen(QColor(colors["focus"] if self.hasFocus() else colors["border"]),
                           2 if self.hasFocus() else 1))
        painter.setBrush(QColor(colors["button"] if self.isChecked() else colors["row"]))
        painter.drawRoundedRect(QRectF(1, top, 18, 18), 5, 5)
        if self.isChecked():
            painter.setPen(QPen(QColor(colors["buttonText"]), 2,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))
            check = QPainterPath(QPointF(5, top + 9))
            check.lineTo(8.5, top + 12)
            check.lineTo(15, top + 5.5)
            painter.drawPath(check)
        painter.setPen(QColor(colors["text"]))
        painter.setFont(self.font())
        painter.drawText(QRectF(26, 0, self.width() - 26, self.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         self.text())


class TitleBar(QWidget):
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
        super().mousePressEvent(event)


class KitStill(QWidget):
    def __init__(self, sprite, parent):
        super().__init__(parent)
        self.sprite = sprite
        self.setAccessibleName("Кить")

    def local_origin(self):
        left, top, width, height = REST_BOUNDS
        return QPoint((self.width() - width) // 2 - left,
                      (self.height() - height) // 2 - top)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.translate(self.local_origin())
        self.sprite.face.draw(painter, self.sprite.width(), self.sprite.height())


class FirstRunPreview(JumpPreview):
    def __init__(self, documents_path=DOCS):
        self.document_open = False
        self.fade_overlay = None
        self.theme_animation = None
        self.glyphs = []
        self.theme = "dark"
        self.colors = THEMES[self.theme]
        super().__init__()
        self.documents = split_documents(documents_path.read_text(encoding="utf-8"))
        self.setWindowTitle("Кить · знакомство")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.sprite.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.sprite.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        layout = self.layout()
        layout.removeWidget(self.stage)
        layout.takeAt(0).widget().deleteLater()
        layout.removeWidget(self.launch)
        layout.setContentsMargins(21, 13, 21, 21)
        layout.setSpacing(13)

        self.theme_button = HeaderButton("sun", "Светлая тема", self)
        self.theme_button.clicked.connect(self.toggle_theme)
        close = HeaderButton("close", "Закрыть", self)
        close.clicked.connect(self.exit_preview)
        self.glyphs.extend((self.theme_button, close))
        bar = TitleBar(self)
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(3, 0, 0, 0)
        title = QLabel("Kit’ AI", bar)
        text_font(title, 16, QFont.Weight.DemiBold)
        bar_layout.addWidget(title, 1)
        bar_layout.addWidget(self.theme_button)
        bar_layout.addWidget(close)
        layout.addWidget(bar)

        self.pages = QStackedWidget(self)
        layout.addWidget(self.pages, 1)
        self.welcome_page = QWidget(self.pages)
        self.pages.addWidget(self.welcome_page)
        layout = QVBoxLayout(self.welcome_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(13)

        self.hero = QFrame(self)
        self.hero.setObjectName("heroCard")
        self.hero_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self.hero)
        self.hero_layout.setContentsMargins(18, 12, 12, 12)
        self.hero_layout.setSpacing(6)
        copy_widget = QWidget(self.hero)
        copy = QVBoxLayout(copy_widget)
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(8)
        copy.addStretch()
        self.greeting = QLabel("Давай\nпознакомимся!", copy_widget)
        self.greeting.setWordWrap(True)
        text_font(self.greeting, 26, QFont.Weight.Bold)
        copy.addWidget(self.greeting)
        self.subtitle = QLabel("Привет! Я Кить,\nтвой ИИ-помощник.", copy_widget)
        self.subtitle.setProperty("tone", "secondary")
        self.subtitle.setWordWrap(True)
        text_font(self.subtitle, 14)
        copy.addWidget(self.subtitle)
        copy.addStretch()
        self.hero_layout.addWidget(copy_widget, 1)
        self.stage.setMinimumWidth(220)
        self.hero_layout.addWidget(self.stage, 0)
        still_layout = QVBoxLayout(self.stage)
        still_layout.setContentsMargins(0, 0, 0, 0)
        self.still = KitStill(self.sprite, self.stage)
        self.sprite.frame("jump1")
        still_layout.addWidget(self.still)
        layout.addWidget(self.hero)

        area = QScrollArea(self)
        area.setObjectName("onboardingScroll")
        area.viewport().setObjectName("onboardingViewport")
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(area)
        body.setObjectName("formBody")
        fields = QVBoxLayout(body)
        fields.setContentsMargins(0, 0, 4, 4)
        fields.setSpacing(10)

        trust = QLabel("Пока ты доверяешь мне, я буду стараться оправдывать твоё доверие.", body)
        text_font(trust, 13)
        trust.setProperty("tone", "secondary")
        trust.setWordWrap(True)
        fields.addWidget(trust)
        self.name = self.field(fields, "Имя или псевдоним", "person", 80)
        self.email = self.field(fields, "Почта для связи", "mail", 254)
        self.email.setInputMethodHints(Qt.InputMethodHint.ImhEmailCharactersOnly)

        self.accepted = AgreementCheckBox(body)
        self.accepted.setAccessibleName("Я принимаю пользовательское соглашение")
        text_font(self.accepted, 13)
        terms = self.link("terms", "пользовательское соглашение")
        privacy = self.link("privacy", "Политика конфиденциальности")
        agreement = QHBoxLayout()
        agreement.setContentsMargins(2, 3, 0, 0)
        agreement.setSpacing(7)
        agreement.addWidget(self.accepted)
        agreement.addWidget(terms, 1)
        fields.addLayout(agreement)
        fields.addWidget(privacy)
        privacy.setIndent(26)
        self.preview_notice = preview_notice = QLabel("Предпросмотр. Данные не отправляются.", body)
        text_font(preview_notice, 11)
        preview_notice.setProperty("tone", "secondary")
        fields.addWidget(preview_notice)
        fields.addStretch()
        area.setWidget(body)
        layout.addWidget(area, 1)

        self.launch.setText("Давай дружить!")
        self.launch.setObjectName("launchButton")
        self.launch.setCursor(Qt.CursorShape.PointingHandCursor)
        text_font(self.launch, 17, QFont.Weight.DemiBold)
        self.launch.setMinimumHeight(53)
        self.launch.setEnabled(False)
        layout.addWidget(self.launch)

        self.name.textChanged.connect(self.update_button)
        self.email.textChanged.connect(self.update_button)
        self.accepted.toggled.connect(self.update_button)
        self.setTabOrder(self.name, self.email)
        self.setTabOrder(self.email, self.accepted)
        self.setTabOrder(self.accepted, terms)
        self.setTabOrder(terms, privacy)
        self.setTabOrder(privacy, self.launch)
        self.build_document_page()

        screen_area = self.screen().availableGeometry()
        target_width = min(510, screen_area.width() - 32)
        self.sync_hero_layout(target_width)
        self.resize(target_width, min(712, screen_area.height() - 44))
        self.move(screen_area.center() - self.rect().center())
        initial = "dark" if QApplication.palette().window().color().lightness() < 128 else "light"
        self.apply_theme(initial)
        self.name.setFocus()

    def field(self, layout, label, icon, maximum):
        row = QFrame(self)
        row.setObjectName("fieldRow")
        row.setMinimumHeight(63)
        children = QHBoxLayout(row)
        children.setContentsMargins(10, 7, 11, 7)
        children.setSpacing(12)
        tile = GlyphTile(icon, row)
        children.addWidget(tile)
        self.glyphs.append(tile)
        entry = QLineEdit(row)
        entry.setMaxLength(maximum)
        entry.setPlaceholderText(label)
        entry.setAccessibleName(label)
        text_font(entry, 15)
        children.addWidget(entry, 1)
        layout.addWidget(row)
        return entry

    def link(self, key, title):
        label = QLabel()
        label.setProperty("documentKey", key)
        label.setProperty("documentTitle", title)
        text_font(label, 13)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse
                                      | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
        label.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        label.setOpenExternalLinks(False)
        label.linkActivated.connect(self.open_document)
        return label

    def apply_theme(self, name):
        self.theme = name
        self.colors = c = THEMES[name]
        self.setStyleSheet(f"""
            QLabel, QCheckBox, QLineEdit, QTextBrowser, QPushButton {{color:{c['text']};}}
            QLabel[tone="secondary"] {{color:{c['secondary']};}}
            QFrame#heroCard {{background:{c['panel']};border-radius:26px;
                             border-bottom-right-radius:5px;}}
            QWidget#formBody, QWidget#onboardingViewport {{background:{c['window']};}}
            QScrollArea#onboardingScroll {{background:transparent;border:0;}}
            QFrame#fieldRow {{background:{c['row']};border-radius:20px;}}
            QLineEdit {{background:transparent;border:1px solid transparent;padding:6px;}}
            QLineEdit:focus {{border-color:{c['focus']};border-radius:8px;}}
            QToolButton#onboardingTool {{background:{c['tile']};border:0;border-radius:15px;}}
            QToolButton#onboardingTool:hover {{background:{c['hover']};}}
            QToolButton#onboardingTool:focus, QPushButton#launchButton:focus
                {{border:2px solid {c['focus']};}}
            QPushButton#launchButton {{background:{c['button']};color:{c['buttonText']};
                                      border:0;border-radius:20px;}}
            QPushButton#launchButton:disabled
                {{background:{c['disabled']};color:{c['disabledText']};}}
            QPushButton#documentBack {{background:{c['tile']};border:0;border-radius:13px;
                                      padding:8px 13px;}}
            QPushButton#documentBack:hover {{background:{c['hover']};}}
            QTextBrowser {{background:{c['panel']};border:1px solid {c['border']};
                           border-radius:12px;padding:10px;}}
        """)
        self.theme_button.glyph = "sun" if name == "dark" else "moon"
        label = "Светлая тема" if name == "dark" else "Тёмная тема"
        self.theme_button.setAccessibleName(label)
        self.theme_button.setToolTip(label)
        for widget in self.glyphs:
            widget.colors = c
            widget.update()
        self.accepted.colors = c
        self.accepted.update()
        for entry in (self.name, self.email):
            palette = entry.palette()
            palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["secondary"]))
            entry.setPalette(palette)
        for link in self.findChildren(QLabel):
            key = link.property("documentKey")
            if key:
                title = link.property("documentTitle")
                link.setText(f'<a href="{key}" style="color:{c["text"]}">{title}</a>')
        self.update()

    def toggle_theme(self):
        if self.transition_started:
            return
        next_theme = "light" if self.theme == "dark" else "dark"
        previous = self.grab()
        self.clear_fade()
        self.apply_theme(next_theme)

        overlay = QLabel(self)
        overlay.setPixmap(previous)
        overlay.setScaledContents(True)
        overlay.setGeometry(self.rect())
        overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        overlay.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        effect = QGraphicsOpacityEffect(overlay)
        effect.setOpacity(1.0)
        overlay.setGraphicsEffect(effect)
        self.fade_overlay = overlay
        animation = QPropertyAnimation(effect, b"opacity", overlay)
        animation.setDuration(240)
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
        animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        animation.finished.connect(self.clear_fade)
        self.theme_animation = animation
        overlay.show()
        overlay.raise_()
        animation.start()

    def clear_fade(self):
        animation, self.theme_animation = self.theme_animation, None
        overlay, self.fade_overlay = self.fade_overlay, None
        if animation is not None:
            animation.stop()
        if overlay is not None:
            overlay.hide()
            overlay.deleteLater()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(self.colors["border"]))
        painter.setBrush(QColor(self.colors["window"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 29, 29)

    def update_button(self, *_):
        self.launch.setEnabled(
            not self.transition_started and
            valid_form(self.name.text(), self.email.text(), self.accepted.isChecked())
        )

    def place_sprite(self):
        # The inherited move/show callbacks only repaint the inline still.
        if hasattr(self, "still") and not self.transition_started:
            self.still.update()

    def sync_hero_layout(self, width):
        # The heading can wrap on small monitors; the cat always gets its full footprint.
        word_width = self.greeting.fontMetrics().horizontalAdvance("познакомимся!")
        wide = width >= 42 + 30 + 6 + 220 + word_width
        direction = QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom
        if self.hero_layout.direction() != direction:
            self.hero_layout.setDirection(direction)
        alignment = Qt.AlignmentFlag.AlignLeft if wide else Qt.AlignmentFlag.AlignHCenter
        self.greeting.setAlignment(alignment)
        self.subtitle.setAlignment(alignment)
        self.stage.setFixedHeight(170 if wide else 146)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "greeting"):
            self.sync_hero_layout(event.size().width())
        if self.fade_overlay is not None:
            self.fade_overlay.setGeometry(self.rect())

    def build_document_page(self):
        self.document_page = QWidget(self.pages)
        self.pages.addWidget(self.document_page)
        layout = QVBoxLayout(self.document_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        header = QHBoxLayout()
        self.document_back = QPushButton("Назад", self.document_page)
        self.document_back.setObjectName("documentBack")
        self.document_back.setMinimumHeight(36)
        self.document_back.clicked.connect(self.close_document)
        text_font(self.document_back, 13, QFont.Weight.DemiBold)
        header.addWidget(self.document_back, 0, Qt.AlignmentFlag.AlignTop)
        self.document_title = QLabel(self.document_page)
        self.document_title.setWordWrap(True)
        text_font(self.document_title, 17, QFont.Weight.DemiBold)
        header.addWidget(self.document_title, 1)
        image = QLabel(self.document_page)
        image.setPixmap(self.sprite.face.frames["jump1"].scaled(
            76, 66, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
        ))
        image.setAccessibleName("Кить")
        header.addWidget(image)
        layout.addLayout(header)
        self.document_view = QTextBrowser(self.document_page)
        text_font(self.document_view, 15)
        self.document_view.setOpenExternalLinks(False)
        self.document_view.setOpenLinks(False)
        layout.addWidget(self.document_view, 1)

    def open_document(self, key):
        if self.transition_started or key not in self.documents:
            return
        title, markdown = self.documents[key]
        self.document_open = True
        self.document_title.setText(title)
        self.document_view.setMarkdown(markdown)
        self.document_view.verticalScrollBar().setValue(0)
        self.pages.setCurrentWidget(self.document_page)
        self.document_back.setFocus()

    def close_document(self):
        self.document_open = False
        self.pages.setCurrentWidget(self.welcome_page)
        self.accepted.setFocus()

    def exit_preview(self):
        self.clear_fade()
        super().reject()

    def reject(self):
        if self.document_open:
            self.close_document()
            return
        super().reject()

    def start_jump(self):
        if self.document_open or self.transition_started or not valid_form(
            self.name.text(), self.email.text(), self.accepted.isChecked()
        ):
            return
        self.play_approved_jump()

    def play_approved_jump(self):
        self.clear_fade()
        origin = self.still.mapToGlobal(self.still.local_origin())
        area = self.screen().availableGeometry()
        start = fitted_position(origin.x(), origin.y(), area, self.sprite.size())
        self.name.clear()
        self.email.clear()
        self.sprite.move(start)
        self.sprite.frame("jump1")
        self.sprite.show()
        self.sprite.raise_()
        super().start_jump()
        self.hide()

    def finish_jump(self):
        self.sprite.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        super().finish_jump()


def main():
    app = QApplication(sys.argv)
    preview = FirstRunPreview()
    preview.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
