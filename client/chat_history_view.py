"""Incrementally scheduled Qt history layout, separate from the desktop controller."""
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSizePolicy
from brain import clean_emoji

def render_history(self):
    import html
    from codefiles import render, blocks
    self._history_rendering=True
    self._history_generation=getattr(self,'_history_generation',0)+1
    generation=self._history_generation
    # Keep the old widgets and their link targets live until the new batch is
    # complete. In particular, do not flash the beginning of a long history.
    if not hasattr(self,'code_items'):
        self.code_items={}
        self.answer_items={}
        self.pending_status_label=None
    code_items={}
    answer_items={}
    pending_label=None
    pending_heading=''
    def register(name,code):
        key=str(len(code_items))
        code_items[key]=(name,code)
        return key
    c=self.chat_colors()
    rows=[(role,text,'saved') for role,text,_ in self.history_rows[-100:]]
    if self.pending_question is not None:
        rows.append(('user',self.pending_question,'pending'))
        if self.pending_error:
            rows.append(('assistant',self.pending_error,'error'))
        elif self.pending_status:
            rows.append(('assistant',self.pending_status,'waiting'))
    size=self.prefs.get('text_size',15)
    if size not in (13,15,17):
        size=15
    content=QWidget()
    content.setStyleSheet('background:transparent;')
    stack=QVBoxLayout(content)
    stack.setContentsMargins(5,6,5,8)
    stack.setSpacing(12)
    content.installEventFilter(self.log)
    iterator=iter(rows)
    import time
    def batch():
        nonlocal pending_label,pending_heading
        if generation!=self._history_generation or self.quit_pending:
            content.deleteLater()
            return
        deadline=time.monotonic()+0.006
        for role,text,kind in iterator:
            user=role=='user'
            waiting=kind=='waiting'
            bubble=c['tile'] if user else c['panel']
            ink=c['secondary'] if waiting else c['text']
            label=QLabel()
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
            label.setOpenExternalLinks(False)
            label.linkActivated.connect(lambda url:self.open_link(QUrl(url)))
            corners='border-bottom-right-radius:5px;' if user else 'border-bottom-left-radius:5px;'
            outline=f'border:1px solid {c["border"]};' if user or kind=='error' else 'border:0;'
            label.setStyleSheet(f'QLabel {{background:{bubble};color:{ink};{outline}border-radius:18px;{corners}padding:12px;font-family:"Segoe UI";font-size:{size}px;font-weight:{self.prefs["text_weight"]};}}')
            if waiting:
                pending_label = label
                rendered=html.escape(self.pending_status or text)
            elif len(text)>24000:
                rendered=html.escape(text[:12000]).replace('\n','<br>')+'<p>Большой ответ: показано начало. Полный текст доступен через копирование.</p>'
            else:
                shown=text
                if not user:
                    parts=[]
                    pos=0
                    for match, _, _ in blocks(text):
                        parts.extend((clean_emoji(text[pos:match.start()]), match.group()))
                        pos=match.end()
                    parts.append(clean_emoji(text[pos:]))
                    shown=''.join(parts)
                rendered=render(shown,register,ink,bubble)
            # Keep all hrefs from the existing safe renderer, only set their visual style.
            rendered=rendered.replace('<a href=',f'<a style="color:{c["text"]};text-decoration:underline;" href=')
            if (not user and kind=='saved') or len(text)>24000:
                key=str(len(answer_items))
                answer_items[key]=text
                if len(text)>24000:
                    rendered+=f'<p><a href="kit-full-answer:{key}">Открыть полный текст</a></p>'
                rendered+=(f'<p style="margin-top:12px;margin-bottom:0px;font-size:13px;">'
                           f'<a style="color:{c["secondary"]};text-decoration:underline;" href="kit-copy-answer:{key}">Копировать ответ</a></p>')
            speaker='Вы' if user else 'Кить'
            heading=(f'<p style="margin-top:0px;margin-bottom:6px;color:{c["secondary"]};font-size:12px;font-weight:600;">{speaker}</p>')
            if waiting:
                pending_heading=heading
            label.setText(heading+rendered)
            # Layout negotiates width once; do not loop over the entire history during resize.
            policy=QSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
            policy.setHeightForWidth(True)
            label.setSizePolicy(policy)
            label.setMinimumWidth(60)
            label.installEventFilter(self.log)
            row=QHBoxLayout()
            row.setContentsMargins(0,0,0,0)
            row.setSpacing(0)
            if user:
                row.addStretch(2)
            row.addWidget(label,8 if user else 9)
            if not user:
                row.addStretch(1)
            stack.addLayout(row)
            if time.monotonic()>=deadline:
                QTimer.singleShot(0,batch)
                return
        stack.addStretch(1)
        if pending_label is not None:
            pending_label.setText(pending_heading+html.escape(self.pending_status))
        # Capture the user's CURRENT scroll position, not the position from
        # before the batched build. The previous view remained usable.
        self.log.begin_history_update()
        self.code_items=code_items
        self.answer_items=answer_items
        self.pending_status_label=pending_label
        self.log.setWidget(content)
        self._history_rendering=False
        stack.activate()
        self.log.sync_history_position()
        QTimer.singleShot(0,lambda: self.log.sync_history_position()
                          if generation==self._history_generation and not self.quit_pending else None)
        # Qt can update the scrollbar range after this batch returns. The range
        # handler uses live follow state and is cancelled by manual interaction.
    batch()
