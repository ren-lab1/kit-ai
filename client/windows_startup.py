"""Opt-in per-user autostart for the participant build only."""
from pathlib import Path
import subprocess
import sys

ENTRY = 'Kit AI Participant'
KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'


def command():
    pythonw = Path(sys.executable).with_name('pythonw.exe')
    launcher = Path(__file__).resolve().parents[1] / 'launch.pyw'
    if not pythonw.is_file() or not launcher.is_file():
        raise RuntimeError('Автозапуск доступен после установки рабочего клиента.')
    value = subprocess.list2cmdline([str(pythonw), str(launcher)])
    if len(value) > 260:
        raise RuntimeError('Путь установки слишком длинный для автозапуска Windows.')
    return value


def current():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return winreg.QueryValueEx(key, ENTRY)[0]
    except FileNotFoundError:
        return None


def enabled():
    return current() == command()


def set_enabled(value):
    import winreg
    target = command()
    existing = current()
    if existing is not None and existing != target:
        raise RuntimeError('Автозапуск уже настроен для другой копии Kit AI. Настройка не изменена.')
    if value:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, ENTRY, 0, winreg.REG_SZ, target)
    elif existing == target:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, ENTRY)
