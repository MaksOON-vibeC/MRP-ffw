"""Загрузка и сохранение настроек приложения в data/settings.json."""

from __future__ import annotations

import copy
import json
import threading
from typing import Any, Dict

from app.paths import DATA_DIR, UPLOADS_DIR

SETTINGS_FILE = DATA_DIR / "settings.json"

DEFAULT_SETTINGS: Dict[str, Any] = {
    "port": 8000,
    # Ручное переопределение IP для QR-кода. Пустая строка — автоопределение.
    # Нужно, если на ПК есть VPN/виртуальные адаптеры, перехватывающие маршрут.
    "host_ip": "",
    "cleanup_ttl_hours": 24,
    # v1.2.0: если True — автоочистка uploads/ полностью отключена
    # (чекбокс «Не удалять» в шторке настроек).
    "auto_delete_disabled": False,
    "active_uploader": "freeimage",
    "api_keys": {
        "freeimage": "6d207e02198a847aa98d0a2a901485a5",
        "imgbb": "",
        "imgur": "",
    },
    # Настройки видеохостинга Яндекс.Диск (REST API cloud-api.yandex.net):
    # access_token — OAuth-токен пользователя (Полигон Яндекс.Диска);
    # folder_name  — папка на Диске, куда загружаются видео.
    "yandex_disk": {
        "access_token": "",
        "folder_name": "MatreshkaHelper",
    },
}

# RLock: load_settings может вызывать save_settings, пока удерживает лок.
_lock = threading.RLock()


def _ensure_dirs() -> None:
    """Гарантирует существование каталогов data/ и uploads/."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:  # noqa: BLE001
        raise RuntimeError(f"Не удалось создать каталоги проекта: {exc}") from exc


def load_settings() -> Dict[str, Any]:
    """Читает settings.json; при отсутствии или ошибке создаёт дефолтные настройки."""
    _ensure_dirs()
    with _lock:
        try:
            if SETTINGS_FILE.exists():
                raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("settings.json должен содержать JSON-объект")
                # Слияние с дефолтами: новые поля добавляются автоматически.
                merged = copy.deepcopy(DEFAULT_SETTINGS)
                for key, value in raw.items():
                    if key in ("api_keys", "yandex_disk") and isinstance(value, dict):
                        merged[key] = {**DEFAULT_SETTINGS[key], **value}
                    else:
                        merged[key] = value
                return merged
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            # Битый файл не должен ронять приложение — пересоздаём дефолт.
            print(f"[config] Не удалось прочитать settings.json ({exc}), использую значения по умолчанию.")

        defaults = copy.deepcopy(DEFAULT_SETTINGS)
        save_settings(defaults)
        return defaults


def save_settings(settings: Dict[str, Any]) -> None:
    """Атомарно сохраняет настройки в data/settings.json."""
    _ensure_dirs()
    with _lock:
        tmp = SETTINGS_FILE.with_suffix(".json.tmp")
        try:
            tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(SETTINGS_FILE)
        except OSError as exc:
            raise RuntimeError(f"Не удалось сохранить settings.json: {exc}") from exc
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass


def update_ttl(hours: int) -> Dict[str, Any]:
    """Обновляет cleanup_ttl_hours и сохраняет настройки. Возвращает актуальные настройки."""
    settings = load_settings()
    settings["cleanup_ttl_hours"] = hours
    save_settings(settings)
    return settings