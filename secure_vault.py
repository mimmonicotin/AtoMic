"""
secure_vault.py — Cassaforte locale cifrata per le API key di AtoMic (zero dipendenze esterne).
Usa Windows DPAPI nativo (CryptProtectData / crypt32.dll -> AES-256 + SHA-512 legati all'account Windows)
con entropia applicativa dedicata, così le API key non restano mai in chiaro su disco.
"""
import ctypes
import ctypes.wintypes as wt
import json
from pathlib import Path

crypt32 = ctypes.windll.crypt32
kernel32 = ctypes.windll.kernel32

CRYPTPROTECT_UI_FORBIDDEN = 0x01
APP_ENTROPY = b"AtoMic-PQ-Safe-DPAPI-Vault-v1::AES256-SHA512"


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _make_blob(data: bytes) -> tuple[DATA_BLOB, ctypes.Array]:
    buf = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), buf), buf


def encrypt_bytes(plaintext: bytes) -> bytes:
    """Cifra bytes con Windows DPAPI (AES-256, leggibile solo da questo utente su questo PC)."""
    in_blob, _b1 = _make_blob(plaintext)
    ent_blob, _b2 = _make_blob(APP_ENTROPY)
    out_blob = DATA_BLOB()
    ok = crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "AtoMic Vault",
        ctypes.byref(ent_blob),
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError("DPAPI CryptProtectData fallita.")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def decrypt_bytes(ciphertext: bytes) -> bytes:
    """Decifra bytes cifrati con Windows DPAPI."""
    in_blob, _b1 = _make_blob(ciphertext)
    ent_blob, _b2 = _make_blob(APP_ENTROPY)
    out_blob = DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        ctypes.byref(ent_blob),
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError("DPAPI CryptUnprotectData fallita.")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def save_vault(vault_path: Path, data: dict):
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    enc = encrypt_bytes(raw)
    vault_path.write_bytes(enc)


def load_vault(vault_path: Path) -> dict:
    if not vault_path.exists():
        return {}
    try:
        raw = decrypt_bytes(vault_path.read_bytes())
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}
