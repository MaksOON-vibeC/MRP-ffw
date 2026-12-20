"""Хранилище профиля игрока и шаблонов «Кодов подачи» (Milestone 3).

Файлы data/profile.json и data/templates.json создаются автоматически
при первом обращении, при повреждении восстанавливаются дефолтами.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Dict, List

from app.paths import DATA_DIR

PROFILE_FILE = DATA_DIR / "profile.json"
TEMPLATES_FILE = DATA_DIR / "templates.json"

# v1.0.4: все базовые поля нового профиля пустые — номер сервера больше не
# предзаполняется, игрок вводит его сам (placeholder подсказывает пример).
DEFAULT_PROFILE: Dict[str, Any] = {
    "my_nick": "",
    "server": "",
    "fraction": "",
    "rank": "",
    "vk_link": "",
    # Пользовательские постоянные теги: {"ключ_тега": "значение"}.
    "custom_tags": {},
}

# Системные имена тегов, которые нельзя занимать под кастомные.
RESERVED_TAG_NAMES = {"my_nick", "server", "fraction", "rank", "fraction_rank", "vk", "date"}


def _normalize_tag_key(raw_key: Any) -> str:
    """Нормализует ключ тега: срезает фигурные скобки и пробелы, приводит к нижнему
    регистру, оставляет только латиницу, цифры и подчёркивание."""
    key = str(raw_key).strip().strip("{}").strip().lower()
    return re.sub(r"[^a-z0-9_]", "", key)


def _clean_custom_tags(raw: Any) -> Dict[str, str]:
    """Чистит словарь кастомных тегов: игнорирует пустые ключи и зарезервированные имена."""
    cleaned: Dict[str, str] = {}
    if not isinstance(raw, dict):
        return cleaned
    for raw_key, raw_value in raw.items():
        key = _normalize_tag_key(raw_key)
        if not key or key in RESERVED_TAG_NAMES:
            continue
        cleaned[key] = str(raw_value)
    return cleaned


DEFAULT_TEMPLATES: List[Dict[str, str]] = [
    {
        "id": "complaint_player",
        "title": "Жалоба на игрока",
        "body": (
            "1. Ваш игровой ник: {my_nick}\n"
            "2. Ник нарушителя: {text:Ник нарушителя}\n"
            "3. Краткое содержание: {text:Суть нарушения}\n"
            "4. Доказательства:\n"
            "{img:Доказательства}"
        ),
    },
    {
        "id": "complaint_admin",
        "title": "Жалоба на администрацию",
        "body": (
            "1. Ваш игровой ник: {my_nick}\n"
            "2. Никнейм администратора: {text:Ник администратора}\n"
            "3. Суть жалобы: {text:Описание ситуации}\n"
            "4. Обязательно скриншот/видеозапись от своего лица:\n"
            "{img:Скриншот наказания}\n"
            "5. Дата и время выдачи наказания: {date} {text:Точное время (МСК)}"
        ),
    },
    {
        "id": "promo_report",
        "title": "Отчет на повышение",
        "body": (
            "1. Ваш Nick_Name: {my_nick}\n"
            "2. Ваша статистика (/stats):\n"
            "{img:Статистика}\n"
            "3. С какой на какую должность повышаетесь: {text:Повышение (например: 1 -> 2)}\n"
            "4. Проделанная работа (описание): {text:Описание работы}\n"
            "5. Доказательства проделанной работы:\n"
            "{img:Доказательства работы}\n"
            "6. Дата и подпись: {date} | {my_nick}"
        ),
    },
    {
        "id": "unwarn_report",
        "title": "Снятие выговора",
        "body": (
            "1. Ваш Nick_Name: {my_nick}\n"
            "2. Фракция / Должность: {fraction_rank}\n"
            "3. Ваша статистика (/stats):\n"
            "{img:Статистика}\n"
            "4. Доказательства проделанной работы:\n"
            "{img:Доказательства}\n"
            "5. Дата: {date}"
        ),
    },
]

_lock = threading.RLock()


def _write_json_atomic(path: Path, data: Any) -> None:
    """Атомарная запись JSON во временный файл с последующим переименованием."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def load_profile() -> Dict[str, Any]:
    """Читает профиль игрока; при отсутствии/битом файле создаёт дефолтный.

    Старый profile.json без custom_tags мягко дополняется пустым словарём.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _lock:
        try:
            if PROFILE_FILE.exists():
                raw = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    profile: Dict[str, Any] = {
                        key: (dict(value) if isinstance(value, dict) else value)
                        for key, value in DEFAULT_PROFILE.items()
                    }
                    for key in DEFAULT_PROFILE:
                        value = raw.get(key)
                        if key == "custom_tags":
                            profile["custom_tags"] = _clean_custom_tags(value)
                        elif isinstance(value, str):
                            profile[key] = value
                    # v1.0.4: мягкий сброс старого дефолта — если в профиле только
                    # предзаполненный сервером "30" и ничего больше не сохранено,
                    # очищаем его, чтобы поле не выглядело заполненным при первом запуске.
                    # Если игрок сохранял любые свои данные — всё остаётся без изменений.
                    if (
                        profile["server"] == "30"
                        and not profile["my_nick"].strip()
                        and not profile["fraction"].strip()
                        and not profile["rank"].strip()
                        and not profile["vk_link"].strip()
                        and not profile["custom_tags"]
                    ):
                        profile["server"] = ""
                    return profile
        except (json.JSONDecodeError, OSError, ValueError):
            print("[templates] profile.json повреждён — восстанавливаю дефолтный профиль.")

        _write_json_atomic(PROFILE_FILE, dict(DEFAULT_PROFILE))
        return dict(DEFAULT_PROFILE)


def save_profile(profile: Dict[str, Any]) -> None:
    """Сохраняет профиль игрока (строковые поля + очищенный словарь custom_tags)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _lock:
        cleaned: Dict[str, Any] = {
            key: str(profile.get(key, ""))
            for key in DEFAULT_PROFILE
            if key != "custom_tags"
        }
        cleaned["custom_tags"] = _clean_custom_tags(profile.get("custom_tags"))
        try:
            _write_json_atomic(PROFILE_FILE, cleaned)
        except OSError as exc:
            raise RuntimeError(f"Не удалось сохранить profile.json: {exc}") from exc


def _migrate_template(template: Dict[str, str]) -> bool:
    """Мягкая миграция стандартного пресета «Снятие выговора» (Milestone 4.1).

    Заменяет устаревшую строку «2. Ваша должность: {fraction}» на
    «2. Фракция / Должность: {fraction_rank}». Возвращает True, если тело изменено.
    """
    old_line = "2. Ваша должность: {fraction}"
    new_line = "2. Фракция / Должность: {fraction_rank}"
    if template.get("id") == "unwarn_report" and old_line in template.get("body", ""):
        template["body"] = template["body"].replace(old_line, new_line)
        return True
    return False


def load_templates() -> List[Dict[str, str]]:
    """Читает список шаблонов; при отсутствии создаёт 4 базовых пресета."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _lock:
        try:
            if TEMPLATES_FILE.exists():
                raw = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    templates: List[Dict[str, str]] = []
                    for item in raw:
                        if not isinstance(item, dict):
                            continue
                        tpl_id = str(item.get("id", "")).strip()
                        title = str(item.get("title", "")).strip()
                        body = item.get("body")
                        if tpl_id and title and isinstance(body, str):
                            templates.append({"id": tpl_id, "title": title, "body": body})
                    if templates:
                        # Мягкая миграция стандартных пресетов до Milestone 4.1.
                        changed = any(_migrate_template(t) for t in templates)
                        if changed:
                            _write_json_atomic(TEMPLATES_FILE, [dict(t) for t in templates])
                        return templates
        except (json.JSONDecodeError, OSError, ValueError):
            print("[templates] templates.json повреждён — восстанавливаю базовые пресеты.")

        _write_json_atomic(TEMPLATES_FILE, [dict(t) for t in DEFAULT_TEMPLATES])
        return [dict(t) for t in DEFAULT_TEMPLATES]


def save_templates(templates: List[Dict[str, str]]) -> None:
    """Сохраняет список шаблонов."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _lock:
        try:
            _write_json_atomic(TEMPLATES_FILE, templates)
        except OSError as exc:
            raise RuntimeError(f"Не удалось сохранить templates.json: {exc}") from exc