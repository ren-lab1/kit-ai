"""Kit Core requests through the configured local SSH tunnel."""
import http.client
import json
import time

import ssh_tunnel
from polling_http import connection as polling_connection

_participant_token = None


def configure_participant(token):
    global _participant_token
    _participant_token = token


def _token():
    if not _participant_token:
        raise RuntimeError("Сначала активируй профиль участника Кить.")
    return _participant_token


def session():
    """Identify the account without using the model or sending chat content."""
    token = _token()
    ssh_tunnel.ensure_connected()
    connection = http.client.HTTPConnection("127.0.0.1", ssh_tunnel.LOCAL_PORT, timeout=8)
    try:
        connection.request("GET", "/v1/session", headers={"Authorization": "Bearer " + token})
        response = connection.getresponse()
        if response.status == 401:
            raise RuntimeError("Kit Core не принял текущий токен.")
        if response.status in (404, 501):
            raise RuntimeError("На сервере ещё не установлена проверка аккаунта.")
        if response.status != 200:
            raise RuntimeError(f"Kit Core: ошибка проверки аккаунта HTTP {response.status}.")
        data = response.read(4097)
        if len(data) > 4096:
            raise RuntimeError("Kit Core вернул неожиданный ответ.")
        result = json.loads(data)
        if not isinstance(result, dict):
            raise RuntimeError("Kit Core вернул неожиданный ответ.")
        return result
    except (OSError, ValueError, http.client.HTTPException):
        raise RuntimeError("Не удалось получить сведения об аккаунте через SSH.") from None
    finally:
        connection.close()


def chat(messages, *, cancelled=None, deadline_seconds=180):
    """Send one request to the loopback tunnel; never follow redirects or retry POST."""
    token = _token()
    deadline = time.monotonic() + deadline_seconds
    if cancelled is None and deadline_seconds == 180:
        ssh_tunnel.ensure_connected()
    else:
        ssh_tunnel.ensure_connected(timeout=min(45, deadline_seconds), cancelled=cancelled)
    if cancelled and cancelled():
        raise RuntimeError("Запрос отменён до отправки.")
    body = json.dumps({"agent": "kit", "messages": messages}, ensure_ascii=False).encode("utf-8")
    def check():
        if (cancelled and cancelled()) or time.monotonic() >= deadline:
            raise TimeoutError('HTTP cancelled or deadline exceeded')

    connection = polling_connection(
        ssh_tunnel.LOCAL_PORT, deadline=deadline, check=check,
        timeout=180 if cancelled is None and deadline_seconds == 180
        else max(0.1, deadline-time.monotonic()))
    response = None
    try:
        connection.request("POST", "/v1/chat", body, {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + token,
        })
        check()
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Kit Core: ошибка HTTP {response.status}")
        limit = 4 * 1024 * 1024
        raw = response.read(limit + 1)
        check()
        if len(raw) > limit:
            raise RuntimeError("Kit Core вернул слишком большой ответ.")
        try:
            result = json.loads(raw)
        except (ValueError, UnicodeError):
            raise RuntimeError("Kit Core вернул некорректный ответ.") from None
        if not isinstance(result, dict) or not isinstance(result.get("answer"), str) or not result["answer"].strip():
            raise RuntimeError("Kit Core вернул некорректный ответ.")
        return result["answer"]
    except (OSError, http.client.HTTPException):
        raise RuntimeError(
            "Связь с Kit Core прервалась во время запроса. "
            "Запрос мог быть обработан сервером. Проверь ответ перед повторной отправкой."
        ) from None
    finally:
        if response is not None:
            response.close()
        connection.close()
