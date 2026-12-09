"""Local Windows OCR, used for image text; never uploads an image."""
import base64, json, os, re, subprocess, tempfile, time
from pathlib import Path

_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.FileAccessMode, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime] | Out-Null
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Await($operation, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    $task.GetAwaiter().GetResult()
}
$engine = $null
if ($env:KIT_OCR_LANG -eq 'en') {
    $lang = [Windows.Globalization.Language]::new('en-US')
    if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($lang)) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang) }
}
if ($null -eq $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if ($null -eq $engine) { throw 'Windows OCR language unavailable' }
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:KIT_OCR_IMAGE)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
try {
    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    try {
        $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        $lines = @($result.Lines | ForEach-Object {
            $line = $_; $words = @($line.Words | ForEach-Object { [pscustomobject]@{t=$_.Text; x=$_.BoundingRect.X; w=$_.BoundingRect.Width} })
            [pscustomobject]@{text=$line.Text; words=$words}
        })
        $output = ConvertTo-Json -InputObject $lines -Depth 5 -Compress
        [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
        [Console]::WriteLine($output)
    } finally { $bitmap.Dispose() }
} finally { $stream.Dispose() }
'''

def text_request(question):
    return bool(re.search(r'код|скриншот|проч[тч]|распозна|перепи[шс]|текст|документ|надпис|транскриб|ocr|transcrib|read\s+(?:the\s+)?(?:text|code)|source\s+code', question, re.I))

def code_request(question):
    return bool(re.search(r'\bкод\w*|\bcode\b|\bpython\b|\bскрипт\w*', question, re.I))

def transcription_request(question):
    return text_request(question) and not re.search(r'объясни|почему|исправ|проверь|что делает|найди ошиб|переведи|реши|анализ|суммар|кратко|explain|fix|debug|translate|summari', question, re.I)

def image_bytes(data, max_side=2560, min_side=0):
    from PySide6.QtGui import QImage
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    raw=base64.b64decode(data, validate=True)
    image=QImage.fromData(raw)
    if image.isNull() or image.width()*image.height()>40_000_000:
        raise ValueError('Некорректное изображение.')
    edge=max(image.width(),image.height())
    target=min(max_side,max(edge,min_side))
    if edge!=target:
        image=image.scaled(target,target,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
    buffer=QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer,'PNG'):
        raise ValueError('Не удалось подготовить изображение.')
    return bytes(buffer.data())

def vision_images(images, text=False, retry=False):
    return [base64.b64encode(image_bytes(img, max_side=2048 if text else 1280, min_side=(1200 if retry else 900) if text else 0)).decode('ascii') for img in images]

def reconstruct(lines, code):
    if not isinstance(lines,list):
        return ''
    if not code:
        return '\n'.join(str(line.get('text','')) for line in lines if isinstance(line,dict)).strip()
    import statistics
    usable=[]
    widths=[]
    for line in lines:
        if not isinstance(line,dict):
            continue
        words=[w for w in line.get('words',[]) if isinstance(w,dict) and w.get('t') and isinstance(w.get('x'),(float,int)) and isinstance(w.get('w'),(float,int)) and w['w']>0]
        if words:
            words.sort(key=lambda w:w['x'])
            usable.append(words)
            widths.extend(w['w']/max(1,len(w['t'])) for w in words if len(w['t'])>=2)
    if not usable:
        return reconstruct(lines,False)
    char=max(1.,statistics.median(widths) if widths else 8.)
    left=min(w[0]['x'] for w in usable)
    output=[]
    for words in usable:
        end=left
        s=''
        for i,w in enumerate(words):
            spaces=max(0,min(60,round((w['x']-end)/char)))
            if i and spaces==0 and w['x']-end>char*.35:
                spaces=1
            s+=' '*spaces+str(w['t'])
            end=w['x']+w['w']
        output.append(s.rstrip())
    return '\n'.join(output)

def recognize(images, question, cancelled=lambda:False, budget=35):
    if os.name!='nt':
        return []
    exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if not exe.is_file():
        return []
    end=time.monotonic()+budget
    texts=[]
    # No shell interpolation of paths or selected text; only per-process environment.
    encoded=base64.b64encode(_SCRIPT.encode('utf-16le')).decode('ascii')
    with tempfile.TemporaryDirectory(prefix='kit-ocr-') as tmp:
        for i,data in enumerate(images):
            if cancelled() or time.monotonic()>=end:
                break
            path=Path(tmp)/f'{i}.png'
            try:
                path.write_bytes(image_bytes(data,max_side=2560,min_side=1400))
                env=dict(os.environ,KIT_OCR_IMAGE=str(path),KIT_OCR_LANG='en' if code_request(question) else 'auto')
                proc=subprocess.Popen([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded],env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                deadline=min(end,time.monotonic()+15)
                raw=b''
                try:
                    while not cancelled() and time.monotonic()<deadline:
                        try:
                            raw,_=proc.communicate(timeout=min(.1,max(.01,deadline-time.monotonic())))
                            break
                        except subprocess.TimeoutExpired:
                            continue
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    proc.communicate()
                if proc.returncode==0 and raw and not cancelled() and len(raw)<=8*1024*1024:
                    text=reconstruct(json.loads(raw.decode('utf-8-sig')),code_request(question))
                    if text.strip():
                        texts.append((i+1,text[:24000]))
            except (OSError,ValueError,TypeError,subprocess.TimeoutExpired):
                pass
    return texts

def format_ocr(texts,count,code=False):
    parts=['Локальное распознавание текста (OCR). Возможны ошибки в символах'+(' и отступах кода' if code else '')+'; сверяй с оригиналом.']
    for i,text in texts:
        if count>1:
            parts.append(f'Фото {i}:')
        parts.append('```text\n'+text+'\n```' if code and '```' not in text else text)
    missing=sorted(set(range(1,count+1))-{i for i,_ in texts})
    if missing:
        parts.append('Не удалось прочитать фото: '+', '.join(map(str,missing))+'.')
    return '\n\n'.join(parts)
