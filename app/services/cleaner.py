"""Фоновая автоочистка папки uploads/ по TTL из настроек."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import List, Tuple

from app.config import load_settings
from app.paths import UPLOADS_DIR

# Интервал проверки: 15 минут.
CHECK_INTERVAL_SECONDS = 15 * 60


def _collect_stale_items(ttl_hours: float) -> List[Tuple[Path, bool]]:
    """Возвращает список устаревших (путь, is_dir) внутри uploads/."""
    stale: List[Tuple[Path, bool]] = []
    now = time.time()
    cutoff = now - ttl_hours * 3600

    try:
        entries = list(UPLOADS_DIR.iterdir())
    except OSError as exc:
        print(f"[cleaner] Не удалось прочитать uploads/: {exc}")
        return stale

    for entry in entries:
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            # Файл исчез между iterdir и stat — пропускаем.
            continue
        if mtime < cutoff:
            stale.append((entry, entry.is_dir()))
    return stale


def _remove_item(path: Path) -> None:
    """Безопасно удаляет файл или папку с содержимым."""
    try:
        if path.is_dir():
            for child in sorted(path.rglob("*"), reverse=True):
                try:
                    if child.is_dir():
                        child.rmdir()
                    else:
                        child.unlink()
                except OSError as exc:
                    print(f"[cleaner] Не удалось удалить {child}: {exc}")
            path.rmdir()
        else:
            path.unlink()
        print(f"[cleaner] Удалён устаревший объект: {path.name}")
    except OSError as exc:
        print(f"[cleaner] Ошибка удаления {path}: {exc}")


def run_cleanup_once() -> int:
    """Один проход очистки. Возвращает количество удалённых объектов."""
    settings = load_settings()
    # v1.2.0: чекбокс «Не удалять» в настройках — автоочистка полностью выключена.
    if settings.get("auto_delete_disabled") is True:
        return 0
    try:
        ttl_hours = float(settings.get("cleanup_ttl_hours", 24))
    except (TypeError, ValueError):
        ttl_hours = 24.0
    if ttl_hours <= 0:
        return 0

    removed = 0
    for path, is_dir in _collect_stale_items(ttl_hours):
        _remove_item(path)
        removed += 1
    return removed


async def cleaner_loop() -> None:
    """Асинхронный бесконечный цикл: проверка uploads/ каждые 15 минут."""
    print("[cleaner] Фоновая задача автоочистки запущена (интервал 15 мин).")
    while True:
        try:
            # Очистку выполняем в потоке, чтобы блокирующий I/O не висел на event loop.
            removed = await asyncio.to_thread(run_cleanup_once)
            if removed:
                print(f"[cleaner] За цикл удалено объектов: {removed}")
        except Exception as exc:  # noqa: BLE001 — цикл не должен падать никогда
            print(f"[cleaner] Неожиданная ошибка в цикле очистки: {exc}")
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)