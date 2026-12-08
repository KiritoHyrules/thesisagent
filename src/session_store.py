"""Persist non-sensitive session preferences and optionally the API key.

The key is only stored with Windows DPAPI (current-user scope) and is never
written in plaintext. Without DPAPI the app keeps the key in memory only and
reports that limitation. The store lives outside the repository, under the
user's local application data directory.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import tempfile
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.operation import RATIFIED_MODEL, SessionConfig

SCHEMA_VERSION = 1
CRYPTPROTECT_UI_FORBIDDEN = 0x1


class SecureStoreUnavailable(RuntimeError):
    """The OS credential protection is unavailable on this machine."""


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def default_store_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CONFIG_HOME")
    if base:
        root = Path(base)
    else:
        try:
            root = Path.home() / ".local" / "share"
        except RuntimeError:
            root = Path(os.environ.get("USERPROFILE") or os.getcwd()) / ".thesisagent"
    return root / "ThesisAgentAI" / "session.json"


def secure_store_available() -> bool:
    if os.name != "nt":
        return False
    try:
        return hasattr(ctypes.windll, "crypt32") and hasattr(ctypes.windll, "kernel32")
    except Exception:  # noqa: BLE001
        return False


def _blob(data: bytes) -> tuple[_DataBlob, Any]:
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    return blob, buffer


def protect_key(key: str) -> str:
    if not secure_store_available():
        raise SecureStoreUnavailable("dpapi_unavailable")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob), wintypes.LPCWSTR, ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    source, _keep = _blob(key.encode("utf-8"))
    output = _DataBlob()
    if not crypt32.CryptProtectData(
        ctypes.byref(source), "ThesisAgent AI", None, None, None,
        CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(output),
    ):
        raise SecureStoreUnavailable("dpapi_protect_failed")
    try:
        encrypted = ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel32.LocalFree(output.pbData)
    return base64.b64encode(encrypted).decode("ascii")


def unprotect_key(encoded: str) -> str:
    if not secure_store_available():
        raise SecureStoreUnavailable("dpapi_unavailable")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError):
        raise SecureStoreUnavailable("dpapi_corrupt") from None
    source, _keep = _blob(raw)
    output = _DataBlob()
    if not crypt32.CryptUnprotectData(
        ctypes.byref(source), None, None, None, None,
        CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(output),
    ):
        raise SecureStoreUnavailable("dpapi_unprotect_failed")
    try:
        plain = ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel32.LocalFree(output.pbData)
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError:
        raise SecureStoreUnavailable("dpapi_corrupt") from None


def _atomic_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    fd, temp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            try:
                os.unlink(temp)
            except OSError:
                pass


def load(path: str | Path | None = None) -> tuple[dict | None, str | None, str | None]:
    """Return (config, key, error); corrupt or unreadable stores fail safe."""
    target = Path(path) if path is not None else default_store_path()
    if not target.is_file():
        return None, None, None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None, "store_corrupt"
    if not isinstance(data, dict) or data.get("schema") != SCHEMA_VERSION:
        return None, None, "store_corrupt"
    config = data.get("config")
    if not isinstance(config, dict):
        return None, None, "store_corrupt"
    if not (
        config.get("model") == RATIFIED_MODEL
        and config.get("free_tier_confirmed") is True
        and config.get("consent_accepted") is True
        and isinstance(config.get("confirmed_at"), str)
    ):
        return None, None, "store_corrupt"
    key = None
    if data.get("remember_key") is True and isinstance(data.get("protected_key"), str):
        try:
            key = unprotect_key(data["protected_key"])
        except SecureStoreUnavailable:
            return config, None, "key_unavailable"
    return config, key, None


def session_from_config(config: dict) -> SessionConfig:
    return SessionConfig.create(
        model=config["model"],
        free_tier_confirmed=config["free_tier_confirmed"],
        consent_accepted=config["consent_accepted"],
        now=datetime.fromisoformat(config["confirmed_at"].replace("Z", "+00:00")).astimezone(timezone.utc),
    )


def save(
    config: dict,
    *,
    key: str | None = None,
    remember_key: bool = False,
    path: str | Path | None = None,
) -> dict:
    target = Path(path) if path is not None else default_store_path()
    existing, _, _ = load(target)
    protected = None
    if remember_key:
        if key:
            protected = protect_key(key)
        else:
            try:
                data = json.loads(target.read_text(encoding="utf-8"))
                protected = data.get("protected_key") if isinstance(data, dict) else None
            except (OSError, ValueError):
                protected = None
        if not protected:
            raise SecureStoreUnavailable("missing_key")
    payload = {
        "schema": SCHEMA_VERSION,
        "config": {
            "model": config["model"],
            "free_tier_confirmed": True,
            "consent_accepted": True,
            "confirmed_at": config["confirmed_at"],
        },
        "remember_key": bool(remember_key),
        "protected_key": protected,
    }
    text = json.dumps(payload, ensure_ascii=False)
    if key and key in text:
        raise SecureStoreUnavailable("plaintext_key_rejected")
    _atomic_write(target, payload)
    return payload


def clear_key(path: str | Path | None = None) -> None:
    target = Path(path) if path is not None else default_store_path()
    if not target.is_file():
        return
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {"schema": SCHEMA_VERSION, "config": None}
    if isinstance(data, dict):
        data["remember_key"] = False
        data["protected_key"] = None
        _atomic_write(target, data)


def delete(path: str | Path | None = None) -> None:
    target = Path(path) if path is not None else default_store_path()
    try:
        target.unlink()
    except FileNotFoundError:
        pass
