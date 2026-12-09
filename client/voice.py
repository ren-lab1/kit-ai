from PySide6.QtCore import QThread, Signal

def wav_bytes(audio,rate):
    import io,wave,numpy as np
    buf=io.BytesIO()
    with wave.open(buf,'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(rate))
        wav.writeframes((np.clip(audio,-1,1)*32767).astype('<i2').tobytes())
    return buf.getvalue()

def devices():
    from PySide6.QtMultimedia import QMediaDevices
    return [(d.description(), d.description()) for d in QMediaDevices.audioInputs()]

class NativeCapture:
    """Qt native Windows audio endpoint, using its preferred PCM format."""
    def __init__(self, name):
        from PySide6.QtMultimedia import QMediaDevices, QAudioSource, QAudioFormat
        self.device = next((d for d in QMediaDevices.audioInputs() if d.description()==name), None) if name else QMediaDevices.defaultAudioInput()
        if self.device is None or self.device.isNull():
            raise RuntimeError('Микрофон недоступен. Выбери устройство в настройках.')
        self.format=self.device.preferredFormat()
        self.rate=self.format.sampleRate()
        self.channels=self.format.channelCount()
        self.kind=self.format.sampleFormat()
        self.frame=self.format.bytesPerFrame()
        if self.rate<=0 or self.channels<=0 or self.frame<=0:
            raise RuntimeError("Некорректный формат аудио Windows.")
        self.source=QAudioSource(self.device,self.format)
        self.source.setBufferSize(self.rate*self.frame*2)
        self.pending=bytearray()
    def __enter__(self):
        self.io=self.source.start()
        if self.io is None:
            raise RuntimeError('Не удалось открыть микрофон Windows.')
        if not self.io.isOpen():
            self.source.stop()
            raise RuntimeError("Микрофон Windows не открыл поток.")
        return self
    def __exit__(self,*args):
        self.source.stop()
    def read(self):
        import numpy as np
        from PySide6.QtMultimedia import QAudioFormat
        from PySide6.QtCore import QCoreApplication
        QCoreApplication.processEvents()
        self.pending.extend(bytes(self.io.readAll()))
        n=len(self.pending)//self.frame*self.frame
        if not n:
            error=self.source.error()
            if getattr(error,"name","") not in ("", "NoError", "UnderrunError"):
                raise RuntimeError("Ошибка аудиоустройства Windows: "+str(error))
            return None
        raw=bytes(self.pending[:n])
        del self.pending[:n]
        formats={QAudioFormat.SampleFormat.Int16:('<i2',32768),QAudioFormat.SampleFormat.Int32:('<i4',2147483648),QAudioFormat.SampleFormat.Float:('<f4',1),QAudioFormat.SampleFormat.UInt8:('u1',128)}
        if self.kind not in formats:
            raise RuntimeError("Неподдерживаемый PCM-формат микрофона.")
        dtype,scale=formats[self.kind]
        a=np.frombuffer(raw,dtype=dtype).astype(np.float32)
        if self.kind==QAudioFormat.SampleFormat.UInt8:
            a-=128
        return (a/scale).reshape(-1,self.channels)

def local_model_path():
    """Find a complete local Whisper snapshot without touching the owner installation."""
    from pathlib import Path
    from whisper_assets import find_local_model
    return find_local_model(Path(__file__).resolve().parent)


class Voice(QThread):
    result=Signal(str)
    error=Signal(str)
    level=Signal(int)
    partial=Signal(str)
    processing=Signal()
    captured=Signal(bytes)
    recording=Signal()
    def __init__(self,parent=None,device=None,test=False,threshold=-45):
        super().__init__(parent)
        self.device=device
        self.test=test
        self.threshold=max(-75,min(-30,threshold))
        self.stopping=False
        self.cancelled=False
    def stop(self):
        self.stopping=True
    def cancel(self):
        self.cancelled=True
        self.stopping=True
    def run(self):
        try:
            self._run()
        except Exception as e:
            if not self.cancelled:
                self.error.emit(str(e))
    def _run(self):
        import math,time
        import numpy as np
        if self.cancelled:
            return
        # Fail before recording if the decoder or model is unavailable.
        path=None
        if not self.test:
            path=local_model_path()
            try:
                from faster_whisper import WhisperModel
            except ImportError as e:
                raise RuntimeError('Не установлен faster-whisper в окружении Кить.') from e
            print('[Kit Voice] Локальная модель найдена.',flush=True)
        capture=NativeCapture(self.device)
        rate=capture.rate
        blocks=[]
        heard=False
        above=0.
        silence=0.
        samples=0
        peak=0.
        first=True
        started=time.monotonic()
        last_data=started
        last_level=-1.
        timed_out=False
        def consume(block,now):
            nonlocal heard,above,silence,samples,peak,first,last_level,last_data
            if block is None or not len(block):
                return
            last_data=now
            # Pick the strongest channel for this block, not a possibly silent channel chosen at startup.
            a=np.nan_to_num(block,nan=0.,posinf=0.,neginf=0.)
            channel=int(np.argmax(np.mean(a*a,axis=0)))
            mono=np.clip(a[:,channel],-1,1).astype(np.float32,copy=True)
            if first:
                first=False
                self.recording.emit()
            db=20*math.log10(max(1e-5,float(np.sqrt(np.mean(mono*mono)))))
            if now-last_level>=.065:
                self.level.emit(max(0,min(100,round(db+100))))
                last_level=now
            if self.test:
                return
            remaining=max(0,rate*300-samples)
            mono=mono[:remaining]
            if not len(mono):
                return
            blocks.append(mono)
            samples+=len(mono)
            peak=max(peak,float(np.max(np.abs(mono))))
            dt=len(mono)/rate
            if db>=self.threshold:
                above+=dt
                silence=0.
            else:
                above=max(0.,above-dt/2)
                silence+=dt if heard else 0.
            if above>=.20:
                heard=True
        with capture as stream:
            while not self.stopping:
                now=time.monotonic()
                block=stream.read()
                consume(block,now)
                if now-last_data>=8:
                    raise RuntimeError('Нет аудиоданных от Windows. Проверь доступ к микрофону и выбранное устройство.')
                if not self.test:
                    if heard and silence>=3.:
                        break
                    if not heard and now-started>=30:
                        timed_out=True
                        break
                    if samples>=rate*300 or now-started>=300:
                        break
                elif now-started>=300:
                    break
                # Yield to the native Qt audio backend and keep polling inexpensive.
                time.sleep(.015)
            if not self.cancelled and not self.test:
                # Preserve the last complete PCM frames queued when Stop was pressed.
                consume(stream.read(),time.monotonic())
        if self.cancelled or self.test:
            return
        if not blocks or samples<rate*.12:
            raise RuntimeError('Слишком короткая запись или микрофон не передал звук.')
        audio=np.concatenate(blocks)
        del blocks
        self.captured.emit(wav_bytes(audio,rate))
        if peak<.0005:
            raise RuntimeError('Запись почти без звука. Проверь выбранный микрофон и громкость входа Windows.')
        if self.cancelled:
            return
        self.processing.emit()
        # One final pass over the entire recording. No competing preview jobs or truncated prefix.
        print('[Kit Voice] Запись завершена; локальное распознавание.',flush=True)
        if rate!=16000:
            import av
            frame=av.AudioFrame.from_ndarray(audio.reshape(1,-1),format='fltp',layout='mono')
            frame.sample_rate=rate
            resampler=av.AudioResampler(format='fltp',layout='mono',rate=16000)
            frames=resampler.resample(frame)+resampler.resample(None)
            if not frames:
                raise RuntimeError('Не удалось преобразовать частоту записи.')
            audio=np.concatenate([f.to_ndarray().reshape(-1) for f in frames]).astype('float32')
        audio=np.clip(audio-np.mean(audio),-1,1).astype('float32')
        if self.cancelled:
            return
        model=WhisperModel(str(path),device='cpu',compute_type='int8',local_files_only=True,cpu_threads=2)
        if self.cancelled:
            return
        def recognize(use_vad):
            options=dict(language='ru',task='transcribe',beam_size=5,temperature=0.0,condition_on_previous_text=False,vad_filter=use_vad,no_speech_threshold=0.6,log_prob_threshold=-1.0,compression_ratio_threshold=2.4)
            if use_vad:
                options['vad_parameters']=dict(min_silence_duration_ms=500,speech_pad_ms=400)
            segments,_=model.transcribe(audio,**options)
            texts=[]
            for seg in segments:
                if self.cancelled:
                    return []
                text=seg.text.strip()
                if text and seg.no_speech_prob<0.7 and seg.avg_logprob>=-1.0:
                    if not any(x in text.casefold() for x in ('редактор субтитров','субтитры сделал','субтитры создавал')):
                        texts.append(text)
                        self.partial.emit(' '.join(texts))
            return texts
        texts=recognize(True)
        if not texts and heard and not self.cancelled:
            print('[Kit Voice] Повторное распознавание без фильтра тишины.',flush=True)
            texts=recognize(False)
        if self.cancelled:
            return
        if not texts and timed_out:
            raise RuntimeError('Речь не распознана за 30 секунд. Проверь уровень входа и чувствительность.')
        self.result.emit(' '.join(texts))
