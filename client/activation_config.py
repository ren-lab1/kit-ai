"""Validate deployment configuration before creating a local account profile."""

import hashlib
import ipaddress
import json
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_ssh_public_key


def open_config(path: Path) -> tuple[dict, Path]:
    """Return validated public connection settings and their bound terms file."""
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Некорректный формат настроек активации.")
    mode = config["mode"]
    if mode not in {"staging", "release"}:
        raise ValueError("Настройки активации ещё не установлены.")
    ipaddress.IPv4Address(config["host"])
    terms = config["terms_version"]
    if not isinstance(terms, str) or not terms.strip():
        raise ValueError("Не задана версия документов активации.")
    pin = config["ssh_host_public_key"]
    if not isinstance(pin, str) or len(pin.split()) != 2 or not pin.startswith("ssh-ed25519 "):
        raise ValueError("Не задан проверенный публичный ключ SSH-сервера.")
    load_ssh_public_key(pin.encode("ascii"))
    docs = path.with_name("kit_activation_documents.md")
    document_bytes = docs.read_bytes()
    if hashlib.sha256(document_bytes).hexdigest() != config["documents_sha256"]:
        raise ValueError("Документы активации не совпадают с настройками выпуска.")
    if mode == "release" and (terms == "test-1" or "Тестовая редакция" in document_bytes.decode("utf-8")):
        raise ValueError("Для выпуска нужны утверждённые документы активации.")
    for name in ("local_port", "ssh_port", "core_port"):
        if type(config[name]) is not int or not 1 <= config[name] <= 65535:
            raise ValueError("Недопустимый порт активации.")
    if mode == "staging":
        port = config["https_tunnel_port"]
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Недопустимый порт тестового HTTPS.")
    return config, docs
