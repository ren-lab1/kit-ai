"""Per-user Windows device identity and encrypted activation receipt."""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class Blob(c.Structure):
    _fields_ = [("size", w.DWORD), ("data", c.POINTER(c.c_ubyte))]


def dpapi(data, *, decrypt=False):
    crypt = c.WinDLL("crypt32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    flag = 1  # CRYPTPROTECT_UI_FORBIDDEN
    source = (c.c_ubyte * len(data)).from_buffer_copy(data)
    incoming, outgoing = Blob(len(data), source), Blob()
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    operation.argtypes = [c.POINTER(Blob), c.c_void_p, c.POINTER(Blob),
                          c.c_void_p, c.c_void_p, w.DWORD, c.POINTER(Blob)]
    operation.restype = w.BOOL
    kernel.LocalFree.argtypes = [c.c_void_p]
    kernel.LocalFree.restype = c.c_void_p
    if not operation(c.byref(incoming), None, None, None, None, flag, c.byref(outgoing)):
        raise c.WinError(c.get_last_error())
    try:
        return c.string_at(outgoing.data, outgoing.size)
    finally:
        kernel.LocalFree(outgoing.data)


def restrict_key_file(path):
    identity = subprocess.check_output(["whoami.exe", "/user", "/fo", "csv", "/nh"],
                                       creationflags=subprocess.CREATE_NO_WINDOW)
    match = re.search(rb'"(S-1-[0-9]+(?:-[0-9]+)+)"\s*$', identity)
    if not match:
        raise RuntimeError("Не удалось определить учётную запись Windows.")
    sid = match.group(1).decode("ascii")
    for options in (["/grant:r", f"*{sid}:F"], ["/inheritance:r"]):
        subprocess.run(["icacls.exe", str(path), *options], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                       creationflags=subprocess.CREATE_NO_WINDOW)


def atomic_write(path, data, *, private_key=False):
    # No key bytes are written until the temporary file has a restrictive ACL.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
    try:
        if private_key:
            restrict_key_file(temporary)
        with temporary.open("wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class DeviceAccess:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.key_path = self.directory / "device_key"
        self.receipt_path = self.directory / "access.bin"

    def get_key(self):
        if self.key_path.is_file():
            key = serialization.load_ssh_private_key(self.key_path.read_bytes(), password=None)
            if not isinstance(key, Ed25519PrivateKey):
                raise ValueError("Неподдерживаемый ключ устройства.")
            return key
        if self.receipt_path.exists():
            raise ValueError("Ключ потерян. Для восстановления обратись к владельцу.")
        key = Ed25519PrivateKey.generate()
        atomic_write(self.key_path, key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH,
            serialization.NoEncryption(),
        ), private_key=True)
        return key

    def receipt(self):
        try:
            encrypted = self.receipt_path.read_bytes()
        except FileNotFoundError:
            return None
        from enrollment import validate_receipt
        return validate_receipt(json.loads(dpapi(encrypted, decrypt=True)))

    def save_receipt(self, receipt):
        from enrollment import validate_receipt
        atomic_write(self.receipt_path, dpapi(json.dumps(validate_receipt(receipt)).encode("utf-8")))
