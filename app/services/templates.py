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


# v1.2.2: актуальный стартовый набор для игроков и старшего состава
# Matreshka RP. Создаётся только при первом запуске (если data/templates.json
# ещё не существует); уже сохранённый пользовательский файл не перезаписывается.
DEFAULT_TEMPLATES: List[Dict[str, str]] = [
    {
        "id": "daily_report",
        "title": "Ежедневный отчет старшего состава",
        "body": (
            "[CENTER][B][COLOR=#E11D48]ЕЖЕДНЕВНЫЙ ОТЧЕТ СТАРШЕГО СОСТАВА[/COLOR][/B][/CENTER]\n"
            "\n"
            "[B]Игрок:[/B] {my_nick}\n"
            "[B]Фракция:[/B] {fraction}\n"
            "[B]Ранг:[/B] {rank}\n"
            "[B]Дата:[/B] {date}\n"
            "\n"
            "[B]Выполненная норма:[/B]\n"
            "{text:Выполненная норма}\n"
            "\n"
            "[B]Доказательства работы:[/B]\n"
            "{img:Доказательства работы}"
        ),
    },
    {
        "id": "promo_report",
        "title": "Заявление на повышение",
        "body": (
            "[CENTER][B][COLOR=#E11D48]ЗАЯВЛЕНИЕ НА ПОВЫШЕНИЕ[/COLOR][/B][/CENTER]\n"
            "\n"
            "[B]Игрок:[/B] {my_nick}\n"
            "[B]Фракция:[/B] {fraction}\n"
            "[B]Ранг:[/B] {rank}\n"
            "\n"
            "[B]На какой ранг повышаетесь:[/B]\n"
            "{text:На какой ранг повышаетесь}\n"
            "\n"
            "[B]Проделанная работа:[/B]\n"
            "{text:Проделанная работа}\n"
            "\n"
            "[B]Статистика (/stats):[/B]\n"
            "{img:Статистика (/stats)}\n"
            "\n"
            "[B]Доказательства работы:[/B]\n"
            "{img:Доказательства работы}"
        ),
    },
    {
        "id": "complaint_member",
        "title": "Жалоба на сотрудника",
        "body": (
            "[CENTER][B][COLOR=#E11D48]ЖАЛОБА НА СОТРУДНИКА[/COLOR][/B][/CENTER]\n"
            "\n"
            "[B]Игрок:[/B] {my_nick}\n"
            "[B]Ник нарушителя:[/B] {text:Ник нарушителя}\n"
            "[B]Дата:[/B] {date}\n"
            "\n"
            "[B]Суть нарушения:[/B]\n"
            "{text:Суть нарушения}\n"
            "\n"
            "[B]Доказательства нарушения:[/B]\n"
            "{img:Доказательства нарушения}"
        ),
    },
    {
        "id": "complaint_player",
        "title": "Жалоба на игрока",
        "body": (
            "[CENTER][B][COLOR=#E11D48]ЖАЛОБА НА ИГРОКА[/COLOR][/B][/CENTER]\n"
            "\n"
            "[B]Игрок:[/B] {my_nick}\n"
            "[B]Сервер:[/B] {server}\n"
            "[B]Ник нарушителя:[/B] {text:Ник нарушителя}\n"
            "\n"
            "[B]Суть жалобы:[/B]\n"
            "{text:Суть жалобы}\n"
            "\n"
            "[B]Доказательства:[/B]\n"
            "{img:Доказательства}"
        ),
    },
    {
        "id": "unwarn_report",
        "title": "Заявление на снятие выговора",
        "body": (
            "[CENTER][B][COLOR=#E11D48]ЗАЯВЛЕНИЕ НА СНЯТИЕ ВЫГОВОРА[/COLOR][/B][/CENTER]\n"
            "\n"
            "[B]Игрок:[/B] {my_nick}\n"
            "[B]Фракция:[/B] {fraction}\n"
            "[B]Ранг:[/B] {rank}\n"
            "\n"
            "[B]Причина выговора:[/B]\n"
            "{text:Причина выговора}\n"
            "\n"
            "[B]Проделанная работа:[/B]\n"
            "{text:Проделанная работа}\n"
            "\n"
            "[B]Доказательства:[/B]\n"
            "{img:Доказательства}"
        ),
    },
]

# v1.2.3: точные названия старого дефолтного набора из v1.0 — по ним
# распознаём «нетронутые» дефолты и мягко обновляем их до нового набора.
OLD_DEFAULT_TITLES = [
    "Жалоба на игрока",
    "Жалоба на администрацию",
    "Отчет на повышение",
    "Снятие выговора",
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
                        # v1.2.3: если на диске ровно старый дефолтный набор из
                        # v1.0 (пользователь ничего не менял) — мягко заменяем его
                        # на актуальные DEFAULT_TEMPLATES. Кастомные шаблоны
                        # пользователя никогда не трогаются.
                        if (
                            len(templates) == 4
                            and [t["title"] for t in templates] == OLD_DEFAULT_TITLES
                        ):
                            print("[templates] Найден старый дефолтный набор — обновляю до актуального (v1.2.3).")
                            _write_json_atomic(TEMPLATES_FILE, [dict(t) for t in DEFAULT_TEMPLATES])
                            return [dict(t) for t in DEFAULT_TEMPLATES]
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


def reorder_templates(ids: List[str]) -> List[Dict[str, str]]:
    """Пересортировывает шаблоны строго по переданному порядку id (v1.2.2).

    Шаблоны, чьих id нет в списке, сохраняются в конце в исходном порядке —
    так порядок никогда не теряется целиком даже при частичном списке.
    Возвращает итоговый сохранённый список.
    """
    with _lock:
        templates = load_templates()
        by_id = {t["id"]: t for t in templates}
        ordered: List[Dict[str, str]] = [by_id[i] for i in ids if i in by_id]
        seen = set(ids)
        ordered.extend(t for t in templates if t["id"] not in seen)
        save_templates(ordered)
        return ordered