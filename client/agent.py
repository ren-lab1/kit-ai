import re, os, subprocess, json, urllib.request
from pathlib import Path
HELP='''Команды Кить\n\nПосмотри на экран — анализ снимка (локальная vision-модель).\nПереведи текст на экране — перевод видимого текста.\nПрочитай документ / исправь документ — выбор файла, анализ или подготовка новой версии текста.\nОткрой калькулятор / блокнот / проводник — запуск программы.\nНайди в интернете ... — поиск через Kit Core (если разрешён в настройках).\nПереведи на английский: ... — перевод через Kit Core.\nМикрофон — запись до окончания речи, локальное распознавание.\nСохрани ответ — сохранение последнего ответа в TXT.\nЛожись, поспи, зевни, потянись — анимации.\n'''
def route(q):
    t=re.sub(r'^(?:кить|китя)[,\s]+','',q.lower().strip())
    if re.match(r'закрой (?:папку|окно)\b',t):
        return 'app'
    if re.search(r'экран|скриншот',t) and re.search(r'посмотр|перев|анализ|ошиб|что|прочит',t):
        return 'screen'
    if re.search(r'документ|\bpdf\b|\bword\b|\bexcel\b|файл',t) and re.search(r'прочит|изуч|откро|исправ|поменя|перев|анализ|сравн',t):
        return 'document'
    if re.fullmatch(r'открой (калькулятор|блокнот|проводник)[.!]?',t):
        return 'app'
    if re.match(r'(?:пожалуйста[ ,]+)?(?:найди|поищи|погугли|поищи в интернете|посмотри в интернете)\b',t) or re.match(r'(?:можешь|сможешь)\s+(?:найти|поискать|погуглить)\b',t):
        return 'search'
    return 'chat'
def launch(q):
    t=re.sub(r'^(?:кить|китя)[,\s]+','',q.strip(),flags=re.I)
    m=re.fullmatch(r'закрой (?:папку|окно) (.+?)[.!]?',t,re.I)
    if m:
        import ctypes, time
        from ctypes import wintypes
        u=ctypes.windll.user32
        callback=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        matches=[]
        @callback
        def visit(hwnd,unused):
            if u.IsWindowVisible(hwnd):
                title=ctypes.create_unicode_buffer(512)
                cls=ctypes.create_unicode_buffer(128)
                u.GetWindowTextW(hwnd,title,512)
                u.GetClassNameW(hwnd,cls,128)
                if cls.value in ('CabinetWClass','ExploreWClass') and title.value.casefold()==m.group(1).casefold():
                    matches.append(hwnd)
            return True
        u.EnumWindows(visit,0)
        if len(matches)!=1:
            return 'Не удалось однозначно найти окно папки. Укажи точное название.'
        hwnd=matches[0]
        u.PostMessageW(hwnd,0x0010,0,0)
        for _ in range(20):
            if not u.IsWindow(hwnd):
                return 'Окно папки закрыто.'
            time.sleep(.1)
        return 'Не удалось подтвердить закрытие окна.'

    for word,exe in [('калькулятор','calc.exe'),('блокнот','notepad.exe'),('проводник','explorer.exe')]:
        if word in q.lower():
            subprocess.Popen([exe])
            return 'Открываю '+word+'.'
    raise ValueError('Программа не разрешена.')
def _office_budget(path):
    """Reject oversized Office containers before XML parsers decompress them."""
    from zipfile import ZipFile
    with ZipFile(path) as archive:
        members = archive.infolist()
        if len(members) > 4096 or sum(x.file_size for x in members) > 64 * 1024 * 1024:
            raise ValueError('Документ слишком велик после распаковки.')


def _bounded_text(parts, limit=10000):
    chunks = []
    remaining = limit + 1
    for part in parts:
        if chunks:
            chunks.append('\n')
            remaining -= 1
        chunks.append(part[:max(0, remaining)])
        remaining -= len(chunks[-1])
        if remaining <= 0:
            break
    return ''.join(chunks)


def read_doc(path):
    p = Path(path)
    if p.stat().st_size > 20 * 1024 * 1024:
        raise ValueError('Файл больше 20 МБ.')
    ext = p.suffix.lower()
    truncated = False
    if ext == '.pdf':
        from pypdf import PdfReader
        with p.open('rb') as stream:
            reader = PdfReader(stream)
            count = len(reader.pages)
            text = _bounded_text(reader.pages[i].extract_text() or '' for i in range(min(count, 30)))
            truncated = count > 30
    elif ext == '.docx':
        from docx import Document
        from itertools import chain
        _office_budget(p)
        doc = Document(p)
        text = _bounded_text(chain((x.text for x in doc.paragraphs),
                            (' | '.join(c.text for c in row.cells) for table in doc.tables for row in table.rows)))
    elif ext == '.xlsx':
        from openpyxl import load_workbook
        _office_budget(p)
        workbook = load_workbook(p, read_only=True, data_only=True)
        try:
            def rows():
                for sheet in workbook.worksheets[:5]:
                    yield sheet.title
                    for row in sheet.iter_rows(max_row=min(sheet.max_row or 100, 100),
                                               max_col=min(sheet.max_column or 20, 20), values_only=True):
                        yield ' | '.join(str(v if v is not None else '') for v in row)
            text = _bounded_text(rows())
        finally:
            workbook.close()
        truncated = True
    else:
        with p.open(encoding='utf-8-sig', errors='replace') as stream:
            text = stream.read(10001)
    if not text.strip():
        raise ValueError('Текст не найден; скан PDF требует OCR.')
    return text[:10000] + ('\n[Документ представлен частично.]' if truncated or len(text) > 10000 else '')


def local_opener():
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

def models(opener=None):
    with (opener or local_opener()).open("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        data = json.loads(response.read(2_000_001))
    return [m["name"] for m in data["models"] if isinstance(m, dict) and isinstance(m.get("name"), str) and not m.get("remote_host") and not m.get("remote_model")]
def sensitive_search(q):
    """Conservative local check; not a guarantee of detecting all personal data."""
    return bool(re.search(r'(?i)паспорт|парол[ьяи]|снилс|секретный ключ|api[_ -]?key|токен|номер карты|адрес проживания|\b[\w.+-]+@[\w.-]+\.[a-zа-я]{2,}\b|(?:\d[ -]?){10,}', q))
