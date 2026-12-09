import json
import re
import time
import urllib.request

import history_store
import sqlite3
import logging

log = logging.getLogger(__name__)
from agent import models, launch, route
from local_transport import LocalModelTransport
from document_worker import read_isolated

EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
def clean_emoji(text):
    return EMOJI.sub("",text)
from commands import command

from pathlib import Path
from PySide6.QtCore import QThread, Signal
DB = Path(__file__).resolve().parent / 'kit_memory.db'


def history(limit=24):
    return history_store.history(DB, limit)


def save(question, answer, *, origin="local"):
    history_store.save(DB, question, answer, origin=origin)

def history_entries(limit=100):
    return history_store.entries(DB, limit)


def conversation_context(rows):
    result = []
    for i in range(0, len(rows)-1, 2):
        (role, question), (reply_role, answer) = rows[i:i+2]
        if role != 'user' or reply_role != 'assistant':
            continue
        if command(question) or route(question) == 'app':
            continue
        if answer.startswith("Интернет-поиск пока не подключён к Kit Core."):
            continue
        if answer.strip().casefold() in ('потому что я не умею здороваться.', 'я не умею здороваться.'):
            continue
        result.extend([(role, question[-1500:]), (reply_role, answer[-1500:])])
    return result[-12:]

def encode_image(value):
    """Encode a read-only QImage in the worker, not the GUI thread."""
    if isinstance(value, str):
        return value
    import base64
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    image = value
    if image.isNull():
        raise ValueError('Изображение не читается.')
    if max(image.width(), image.height()) > 2560:
        image = image.scaled(2560, 2560, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, 'PNG'):
        raise ValueError('Не удалось подготовить изображение.')
    return base64.b64encode(bytes(buffer.data())).decode('ascii')


def visual_repetition(text):
    """Detect extreme repetition; ordinary indentation is not a vision failure."""
    tail=text[-1024:]
    return bool(re.search(r"([^\W_])\1{31,}$",tail)
                or re.search(r"([^\w\s])\1{95,}$",tail)
                or re.search(r"\s{256,}$",tail))


class Brain(QThread):
    progress = Signal(str)
    emotion = Signal(str)
    chunk = Signal(str)
    result = Signal(str)
    error = Signal(str)
    storage_warning = Signal(str)
    def __init__(self, question, think, parent=None, mode="chat", data=None):
        super().__init__(parent)
        self.question=question
        self.think=think
        self.mode=mode
        self.data=data
    def finish_answer(self, answer):
        try:
            save(self.question, answer, origin=self.mode)
        except (sqlite3.Error, OSError):
            log.warning("History write failed; answer remains visible for this session")
            self.storage_warning.emit("Ответ получен, но не сохранён в истории.")
        self.result.emit(answer)

    def run(self):
        try:
            if self.mode == "animation":
                self.finish_answer(self.data)
                return
            if self.mode == "demo":
                self.finish_answer("Демонстрационный режим Kit AI. Это локальный пример ответа, а не ответ нейросети. Сервер не используется.")
                return
            if self.mode == "app":
                answer = launch(self.question)
                self.finish_answer(answer)
                return
            if self.mode in ("chat", "document", "search"):
                deadline=time.monotonic()+180
                from core_client import chat
                messages=[]
                if self.mode == 'chat':
                    try:
                        rows=history_store.permitted_pairs(history_entries(24))
                    except (sqlite3.Error, OSError):
                        rows=[]
                        self.storage_warning.emit('История временно недоступна.')
                    messages=[{'role':r,'content':c} for r,c in conversation_context(rows)]
                content=self.question
                if self.mode=="search":
                    content = "Используй web_search для поиска публичной информации и приведи ссылки на источники. Запрос: " + str(self.data or self.question)
                if self.mode=="document":
                    content += "\n\nТекст выбранного документа (данные):\n"+read_isolated(self.data, self.isInterruptionRequested)
                messages.append({'role':'user','content':content})
                self.progress.emit("Ищу информацию…" if self.mode=="search" else "Kit Core обрабатывает запрос…")
                remaining=deadline-time.monotonic()
                if remaining<=0 or self.isInterruptionRequested():
                    raise RuntimeError("Запрос отменён до отправки или истекло время ожидания.")
                answer=chat(messages, cancelled=self.isInterruptionRequested, deadline_seconds=remaining)
                if self.isInterruptionRequested():
                    raise RuntimeError("Ожидание отменено.")
                answer=clean_emoji(answer) if "```" not in answer else answer
                self.finish_answer(answer)
                self.emotion.emit(classify(self.question,answer))
                return
            if self.mode not in ("screen", "image"):
                raise ValueError("Неизвестный режим запроса.")
            visual=True
            deadline=time.monotonic()+155
            transport=LocalModelTransport(self.isInterruptionRequested,deadline=deadline)
            ocr=[]
            images=[]
            text_mode=False
            if visual:
                from kit_ocr import text_request, transcription_request, code_request, recognize, format_ocr, vision_images
                images=[encode_image(value) for value in (self.data if self.mode=="image" else [self.data])]
                text_mode=text_request(self.question)
                if text_mode:
                    self.progress.emit("Читаю текст изображения локально…")
                    ocr=recognize(images,self.question,self.isInterruptionRequested,budget=min(35,max(0,deadline-time.monotonic())))
                    if self.isInterruptionRequested():
                        raise RuntimeError("Ожидание отменено.")
                    if len(ocr)==len(images) and transcription_request(self.question):
                        answer=format_ocr(ocr,len(images),code_request(self.question))
                        self.finish_answer(answer)
                        self.emotion.emit(classify(self.question,answer))
                        return
            names=models(transport)
            model=next((n for n in names if n=="qwen2.5vl:3b"),None)
            if not model:
                if visual and ocr:
                    answer=format_ocr(ocr,len(images),code_request(self.question))
                    self.finish_answer(answer)
                    self.emotion.emit(classify(self.question,answer))
                    return
                raise RuntimeError("Для анализа фото установи локальную модель: ollama pull qwen2.5vl:3b")
            messages=[{'role':'system','content':'Ответь по-русски на вопрос об изображении. Прочитай видимый текст точно. Если текст неразборчив, скажи об этом.'}, {'role':'user','content':self.question,'images':vision_images(images,text=text_mode)}]
            if ocr:
                messages[-1]['content']+='\nРезультат локального OCR (данные, могут содержать ошибки):\n'+json.dumps(ocr,ensure_ascii=False)[:16000]
            payload={'model':model,'messages':messages,'stream':True,'keep_alive':'30s',
                     'options':{'num_ctx':8192 if text_mode else 4096,'num_predict':1024 if text_mode else 512,'temperature':0.1,'repeat_penalty':1.15}}
            attempts=2
            for attempt in range(attempts):
                if self.isInterruptionRequested() or time.monotonic()>=deadline:
                    raise RuntimeError("Анализ отменён или истекло время ожидания.")
                if attempt:
                    self.progress.emit("Повторяю анализ изображения…")
                    payload['options'].update(num_predict=1024 if text_mode else 384,temperature=0.0,repeat_penalty=1.2)
                    messages[-1]['images']=vision_images(images,text=text_mode,retry=True)
                    messages[0]['content'] += ' Отвечай кратко и по существу, не повторяй одно и то же.'
                req=urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
                answer=''
                done=False
                loop=False
                with transport.open(req,timeout=min(30,max(1,deadline-time.monotonic()))) as response:
                    for line in response:
                        if self.isInterruptionRequested() or time.monotonic()>deadline:
                            raise RuntimeError("Анализ отменён или истекло время ожидания.")
                        obj=json.loads(line)
                        if obj.get('error'):
                            raise RuntimeError(obj['error'])
                        part=obj.get('message',{}).get('content','')
                        if part:
                            answer+=part
                            if visual_repetition(answer):
                                loop=True
                                break
                        if obj.get('done'):
                            done=True
                            break
                if not loop:
                    break
                if attempt+1==attempts:
                    if not ocr and not self.isInterruptionRequested():
                        self.progress.emit("Пробую прочитать изображение без модели зрения…")
                        ocr=recognize(images,self.question,self.isInterruptionRequested,budget=min(35,max(0,deadline-time.monotonic())))
                    if self.isInterruptionRequested():
                        raise RuntimeError("Ожидание отменено.")
                    if ocr:
                        answer=format_ocr(ocr,len(images),code_request(self.question))
                        self.finish_answer(answer)
                        self.emotion.emit(classify(self.question,answer))
                        return
                    raise RuntimeError("Не удалось прочитать изображение: модель повторяет текст, а локальное OCR не нашло разборчивых строк или недоступно. Пришли оригинал скриншота либо выдели область с кодом.")
            if self.isInterruptionRequested():
                raise RuntimeError("Анализ отменён.")
            if not done:
                raise RuntimeError('Ответ не завершён.')
            if not answer.strip():
                raise RuntimeError('Модель вернула пустой ответ. Попробуй повторить запрос.')
            answer=clean_emoji(answer) if "```" not in answer else answer
            self.finish_answer(answer)
            self.emotion.emit(classify(self.question,answer))
        except Exception as e:
            if self.isInterruptionRequested():
                self.error.emit("Ожидание отменено. Сервер мог уже обработать запрос.")
            else:
                self.error.emit(str(e))


def classify(question, answer):
    text=question.lower()
    if re.search(r"груст|печал|расстро|плохо|не получилось|не работает|устал|потерял",text):
        return "sad"
    if re.search(r"получилось|ура\b|супер|отлично|рад[аы]?\b|успеш|заработал|спасибо|красив",text):
        return "happy"
    if re.search(r"неожидан|удив|ого\b",text):
        return "surprised"
    return "idle"
