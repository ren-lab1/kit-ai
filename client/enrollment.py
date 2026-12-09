"""Activation contract, independent of GUI and Windows DPAPI."""
import time
from kit_activation_client import ActivationError


def validate_receipt(value):
    if not isinstance(value, dict):
        raise ValueError('Квитанция доступа повреждена. Ключ сохранён; обратись к владельцу.')
    for key in ('account_id', 'token', 'terms'):
        item = value.get(key)
        if not isinstance(item, str) or not item.strip() or len(item) > 8192 or any(ord(c) < 32 or ord(c) == 127 for c in item):
            raise ValueError('Квитанция доступа повреждена. Ключ сохранён; обратись к владельцу.')
    if type(value.get('introduced', False)) is not bool or type(value.get('schema', 1)) is not int or value.get('schema', 1) != 1:
        raise ValueError('Неподдерживаемая квитанция доступа. Ключ сохранён.')
    return {**value, 'schema': 1}


def verify_status(status, receipt, accepted_version):
    """Verify the server's authenticated, persisted consent version, never infer it."""
    if not isinstance(status, dict) or status.get('account_id') != receipt['account_id']:
        raise RuntimeError('Сервер вернул другой аккаунт.')
    if receipt['terms'] != accepted_version or status.get('terms_version') != accepted_version:
        raise ActivationError('terms_config_mismatch')


def enroll(store, api, accepted_version, form=None, progress=lambda _: None, *, on_registered=lambda: None):
    progress('Проверяю локальный профиль…')
    previous = store.receipt()
    if previous is not None:
        previous = validate_receipt(previous)
    if form is None:
        if previous is None:
            raise RuntimeError('Требуется активация.')
        if previous['terms'] != accepted_version:
            raise ActivationError('terms_changed')
        store.get_key()
        receipt = previous
    else:
        progress('Готовлю ключ устройства…')
        key = store.get_key()
        progress('Отправляю запрос активации по HTTPS…')
        _, account, token = api.register(key, *form, accepted_version)
        if previous is not None and previous['account_id'] != account:
            raise RuntimeError('Сервер вернул другой аккаунт. Обратись к владельцу.')
        receipt = validate_receipt({'account_id': account, 'token': token, 'terms': accepted_version,
                                    'introduced': bool(previous and previous.get('introduced'))})
        # Preserve granted access if subsequent status is temporarily unreachable.
        progress('Сохраняю доступ на компьютере…')
        store.save_receipt(receipt)
        on_registered()
    progress('Проверяю токен по HTTPS…')
    for attempt in range(3):
        try:
            status = api.status(receipt['token'])
            break
        except (TimeoutError, ConnectionError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    verify_status(status, receipt, accepted_version)
    return receipt
