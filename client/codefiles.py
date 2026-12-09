"""Render chat Markdown safely and export fenced code without changing its text."""
import html
import re
from urllib.parse import urlsplit

FENCE = re.compile(r'^```([^\n`]*)\n(.*?)^```[ \t]*(?=\n|$)', re.M | re.S)
EXT = {'python':'py','py':'py','javascript':'js','js':'js','html':'html','css':'css','json':'json','text':'txt','txt':'txt','markdown':'md','md':'md','typescript':'ts','ts':'ts','sql':'sql','csv':'csv','xml':'xml','yaml':'yaml','yml':'yml','bash':'sh','powershell':'ps1'}


def blocks(text):
    for i, m in enumerate(FENCE.finditer(text), 1):
        info = m.group(1).strip().split()
        lang = info[0].lower() if info else 'text'
        ext = EXT.get(lang, 'txt')
        name = f'code_{i}.{ext}'
        if len(info) > 1:
            candidate = info[1].removeprefix('filename=')
            if re.fullmatch(r'[\w-][\w. -]{0,80}\.' + ext, candidate, re.I) and '..' not in candidate:
                name = candidate
        yield m, name, m.group(2)


# Only the explicit numeric service marker is hidden, not ordinary [1] references.
SOURCE = r'\[sources\s*=\s*\[\s*(?:\d+\s*(?:,\s*\d+\s*)*)?\]\s*\]'
# Tokenize the original text, not the generated HTML. Inline code is protected.
INLINE = re.compile(
    r'(?P<code>`[^`\n]+`)|(?P<source>' + SOURCE + r')'
    r'|(?P<escaped>\\[\\`*_{}\[\]()#+.!-])'
    r'|(?P<link>\[(?P<label>[^\[\]\n]+)\]\((?P<target>https?://(?:[^\s<>()]|\([^\s<>()]*\))+)\))'
    r'|(?P<url>https?://[^\s<>`]+)'
    r'|(?P<strong>\*\*(?=\S).+?(?<=\S)\*\*|__(?=\S).+?(?<=\S)__)'
    r'|(?P<em>(?<!\w)\*(?!\*)(?=\S)[^*\n]+?(?<=\S)\*(?!\w)|(?<!\w)_(?!_)(?=\S)[^_\n]+?(?<=\S)_(?!\w))',
    re.I,
)
HEADING = re.compile(r'^\s*#{1,6}\s+(.+?)\s*#*\s*$')
LIST = re.compile(r'^\s*(?:\\?([-+*])|([0-9]{1,6})[.)])\s+(.+)$')


def _url_ok(url):
    if any(ord(c) < 33 or ord(c) == 127 for c in url):
        return False
    try:
        parsed = urlsplit(url)
        return parsed.scheme.lower() in ('http', 'https') and bool(parsed.hostname) and parsed.username is None and parsed.password is None
    except ValueError:
        return False


def _anchor(url, label):
    if not _url_ok(url):
        return html.escape(label)
    return '<a href="' + html.escape(url, quote=True) + '">' + html.escape(label) + '</a>'


def _split_url(raw):
    url = raw.rstrip('.,;:!?')
    while url.endswith(')') and url.count(')') > url.count('('):
        url = url[:-1].rstrip('.,;:!?')
    while url.endswith(']') and url.count(']') > url.count('['):
        url = url[:-1].rstrip('.,;:!?')
    return url, raw[len(url):]


def _inline(text, depth=0):
    if depth >= 8:
        return html.escape(text)
    out = []
    pos = 0
    for m in INLINE.finditer(text):
        out.append(html.escape(text[pos:m.start()]))
        token = m.group()
        if m.group('code') is not None:
            out.append('<code>' + html.escape(token[1:-1]) + '</code>')
        elif m.group('source') is not None:
            # Hide only metadata. Do not generate or guess source URLs.
            pass
        elif m.group('escaped') is not None:
            out.append(html.escape(token[1:]))
        elif m.group('link') is not None:
            out.append(_anchor(m.group('target'), m.group('label')))
        elif m.group('url') is not None:
            url, tail = _split_url(token)
            if _url_ok(url):
                out.append(_anchor(url, 'Открыть источник') + html.escape(tail))
            else:
                out.append(html.escape(token))
        elif m.group('strong') is not None:
            out.append('<b>' + _inline(token[2:-2], depth + 1) + '</b>')
        elif m.group('em') is not None:
            out.append('<i>' + _inline(token[1:-1], depth + 1) + '</i>')
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return ''.join(out)


def _prose(text):
    out = []
    paragraph = []
    list_kind = None
    expected_number = None

    def flush_paragraph():
        if paragraph:
            out.append('<p style="margin-top:0px;margin-bottom:6px;">' + '<br>'.join(paragraph) + '</p>')
            paragraph.clear()

    def close_list():
        nonlocal list_kind, expected_number
        if list_kind:
            out.append('</' + list_kind + '>')
            list_kind = None
            expected_number = None

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            flush_paragraph()
            close_list()
            continue
        heading = HEADING.match(line)
        item = LIST.match(line)
        if heading:
            flush_paragraph()
            close_list()
            body = _inline(heading.group(1)).strip()
            if body:
                out.append('<p style="margin-top:8px;margin-bottom:4px;"><b>' + body + '</b></p>')
        elif item:
            body = _inline(item.group(3)).strip()
            if not body:
                continue
            flush_paragraph()
            number = int(item.group(2)) if item.group(2) else None
            kind = 'ol' if number is not None else 'ul'
            if kind != list_kind or (kind == 'ol' and number != expected_number):
                close_list()
                start = f' start="{number}"' if number is not None else ''
                out.append(f'<{kind}{start} style="margin-top:2px;margin-bottom:6px;">')
                list_kind = kind
            out.append('<li>' + body + '</li>')
            expected_number = number + 1 if number is not None else None
        else:
            body = _inline(line).strip()
            if not body:
                continue
            close_list()
            paragraph.append(body)
    flush_paragraph()
    close_list()
    return ''.join(out)


def render(text, register, fg, bg):
    out = []
    pos = 0
    for m, name, code in blocks(text):
        out.append(_prose(text[pos:m.start()]))
        key = html.escape(str(register(name, code)), quote=True)
        ink = html.escape(fg, quote=True)
        fill = html.escape(bg, quote=True)
        out.append(f'<table width="100%" bgcolor="{fill}" cellspacing="0" cellpadding="7"><tr><td style="color:{ink}"><b>{html.escape(name)}</b> · {len(code.splitlines())} стр.<br><a href="kit-open:{key}">Открыть</a> · <a href="kit-copy:{key}">Копировать</a> · <a href="kit-save:{key}">Сохранить</a></td></tr></table>')
        pos = m.end()
    out.append(_prose(text[pos:]))
    return ''.join(out)
