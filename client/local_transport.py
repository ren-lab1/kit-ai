"""Cancellable local-only HTTP transport for Ollama; no proxies or redirects."""
import http.client
import time
from urllib.parse import urlsplit
from polling_http import connection as polling_connection

PORT = 11434


class ModelCancelled(Exception):
    """Not a retryable RuntimeError/OSError in the frozen v14 engine."""


class _Response:
    def __init__(self, response, check, close):
        self.response = response
        self.check = check
        self.close = close

    def read(self, size):
        self.check()
        try:
            data = self.response.read(size)
        except (OSError, http.client.HTTPException):
            self.check()
            raise
        self.check()
        return data

    def __iter__(self):
        total = 0
        while True:
            self.check()
            try:
                line = self.response.readline(1024 * 1024 + 1)
            except (OSError, http.client.HTTPException):
                self.check()
                raise
            self.check()
            if not line:
                return
            total += len(line)
            if len(line) > 1024 * 1024 or total > 4 * 1024 * 1024:
                raise RuntimeError('Локальная модель вернула слишком большой ответ.')
            yield line

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class LocalModelTransport:
    def __init__(self, cancelled=lambda: False, *, deadline):
        self.cancelled = cancelled
        self.deadline = deadline

    def _check(self):
        if self.cancelled():
            raise ModelCancelled('Локальный запрос отменён.')
        if time.monotonic() >= self.deadline:
            raise ModelCancelled('Превышено общее время локального запроса.')

    def open(self, request, timeout=30):
        self._check()
        # urllib Request is the only object shape used by the local engine.
        url = request if isinstance(request, str) else request.full_url
        parsed = urlsplit(url)
        if (parsed.scheme != 'http' or parsed.netloc != f'127.0.0.1:{PORT}'
                or parsed.path not in ('/api/tags', '/api/chat') or parsed.query or parsed.fragment):
            raise ValueError('Разрешён только локальный API Ollama.')
        end = min(self.deadline, time.monotonic() + timeout)
        response = None

        def check():
            self._check()
            if time.monotonic() >= end:
                raise RuntimeError('Локальная модель не ответила вовремя.')

        connection = polling_connection(PORT, deadline=end, check=check,
                                        timeout=max(.01, end-time.monotonic()))

        def close():
            if response is not None:
                response.close()
            connection.close()

        try:
            method = 'GET' if isinstance(request, str) else request.get_method()
            data = None if isinstance(request, str) else request.data
            headers = {} if isinstance(request, str) else dict(request.header_items())
            if method not in ('GET','POST'):
                raise ValueError('Неподдерживаемый метод локальной модели.')
            connection.request(method, parsed.path, data, headers)
            check()
            response = connection.getresponse()
            check()
            if response.status != 200:
                raise RuntimeError(f'Локальная модель: HTTP {response.status}.')
            return _Response(response, check, close)
        except BaseException:
            close()
            check()
            raise
