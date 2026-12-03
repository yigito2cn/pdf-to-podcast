from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path
from typing import Mapping


APP_DIRECTORY_NAME = "PDF to Podcast"
CREDENTIAL_FILE_NAME = "credentials.dat"
API_KEYS = ("GEMINI_API_KEY", "GROQ_API_KEY")
CRYPTPROTECT_UI_FORBIDDEN = 0x1
KEYCHAIN_SERVICE = "com.yigito2cn.pdf-to-podcast"

if os.name == "nt":
    from ctypes import wintypes

    class _DataBlob(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_byte)),
        ]


def credentials_file_path() -> Path:
    local_app_data = os.getenv("LOCALAPPDATA")
    if not local_app_data:
        raise RuntimeError("Windows kullanıcı verisi klasörü bulunamadı.")
    return Path(local_app_data) / APP_DIRECTORY_NAME / CREDENTIAL_FILE_NAME


def _require_windows() -> None:
    if os.name != "nt":
        raise OSError("API anahtarlarının DPAPI ile korunması Windows'ta gerekir.")


def _input_blob(data: bytes) -> tuple[_DataBlob, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(
        len(data),
        ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)),
    )
    return blob, buffer


def _protect(data: bytes) -> bytes:
    _require_windows()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    input_blob, input_buffer = _input_blob(data)
    output_blob = _DataBlob()
    try:
        result = crypt32.CryptProtectData(
            ctypes.byref(input_blob),
            "PDF to Podcast API keys",
            None,
            None,
            None,
            CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(output_blob),
        )
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        del input_buffer
        if output_blob.pbData:
            kernel32.LocalFree(output_blob.pbData)


def _unprotect(data: bytes) -> bytes:
    _require_windows()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    input_blob, input_buffer = _input_blob(data)
    output_blob = _DataBlob()
    try:
        result = crypt32.CryptUnprotectData(
            ctypes.byref(input_blob),
            None,
            None,
            None,
            None,
            CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(output_blob),
        )
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        del input_buffer
        if output_blob.pbData:
            kernel32.LocalFree(output_blob.pbData)


def store_api_keys(
    values: Mapping[str, str],
    destination: Path | None = None,
) -> Path | None:
    unknown_keys = set(values) - set(API_KEYS)
    if unknown_keys:
        raise ValueError("Bilinmeyen API anahtarı alanı.")

    gemini_key = values.get("GEMINI_API_KEY", "").strip()
    groq_key = values.get("GROQ_API_KEY", "").strip()
    if not gemini_key:
        raise ValueError("Gemini API anahtarı boş olamaz.")
    if any("\n" in value or "\r" in value for value in (gemini_key, groq_key)):
        raise ValueError("API anahtarı yeni satır içeremez.")

    if sys.platform == "darwin":
        if destination is not None:
            raise ValueError("macOS API anahtarları Keychain'e kaydedilir.")
        import keyring

        for key in API_KEYS:
            keyring.set_password(
                KEYCHAIN_SERVICE,
                key,
                gemini_key if key == "GEMINI_API_KEY" else groq_key,
            )
        return None

    _require_windows()
    payload = json.dumps(
        {
            "GEMINI_API_KEY": gemini_key,
            "GROQ_API_KEY": groq_key,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    encrypted = _protect(payload)
    output_file = destination or credentials_file_path()
    output_file.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = output_file.with_suffix(output_file.suffix + ".tmp")
    try:
        temporary_file.write_bytes(encrypted)
        temporary_file.replace(output_file)
    finally:
        temporary_file.unlink(missing_ok=True)
    return output_file


def load_api_keys(source: Path | None = None) -> dict[str, str]:
    if sys.platform == "darwin":
        if source is not None:
            raise ValueError("macOS API anahtarları Keychain'den okunur.")
        import keyring

        return {
            key: keyring.get_password(KEYCHAIN_SERVICE, key) or ""
            for key in API_KEYS
        }

    _require_windows()
    input_file = source or credentials_file_path()
    encrypted = input_file.read_bytes()
    try:
        payload = json.loads(_unprotect(encrypted))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError("Korunmuş API anahtarları okunamadı.") from error

    if not isinstance(payload, dict) or set(payload) != set(API_KEYS):
        raise RuntimeError("Korunmuş API anahtarları geçersiz.")
    if not all(isinstance(payload[key], str) for key in API_KEYS):
        raise RuntimeError("Korunmuş API anahtarlarının biçimi geçersiz.")
    if not payload["GEMINI_API_KEY"].strip():
        raise RuntimeError("Korunmuş Gemini API anahtarı boş.")
    return {key: payload[key] for key in API_KEYS}


def import_api_keys_file(source: Path) -> Path:
    try:
        lines = source.read_text(encoding="utf-8").splitlines()
        if len(lines) not in (1, 2):
            raise ValueError("Kurulumdaki API anahtarı dosyasının biçimi geçersiz.")
        stored_path = store_api_keys(
            {
                "GEMINI_API_KEY": lines[0],
                "GROQ_API_KEY": lines[1] if len(lines) == 2 else "",
            }
        )
        if stored_path is None:
            raise RuntimeError("Kurulum API anahtarları dosyası Windows içindir.")
        return stored_path
    finally:
        source.unlink(missing_ok=True)
