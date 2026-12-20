"""Модуль автообновлений через GitHub Releases (Milestone 5).

check_for_updates() — асинхронно опрашивает /releases/latest и сравнивает теги.
apply_update()      — только в собранном .exe: скачивает новый бинарник,
                      атомарно подменяет текущий и перезапускается.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict

import httpx

from app.paths import APP_DIR, FROZEN
from app.version import APP_VERSION, GITHUB_REPO

# Имя исполняемого файла в релизе GitHub (совпадает с --name в build.bat).
EXE_NAME = "MatreshkaHelper.exe"


def _parse_version(raw: str) -> tuple:
    """Разбирает строку версии вида 'v1.0.1' в кортеж целых чисел (1, 0, 1)."""
    cleaned = str(raw).strip().lstrip("vV")
    parts = []
    for chunk in cleaned.split("."):
        digits = ""
        for ch in chunk:
            if ch.isdigit():
                digits += ch
            else:
                break
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def _is_newer(latest_version: str, current_version: str) -> bool:
    """Сравнивает версии по кортежу чисел; некорректные строки считаются старыми."""
    try:
        return _parse_version(latest_version) > _parse_version(current_version)
    except (ValueError, TypeError):
        return False


async def check_for_updates() -> Dict[str, Any]:
    """Проверяет наличие новой версии на GitHub Releases.

    Возвращает {"update_available", "current_version", "latest_version",
    "download_url", "release_notes"} либо {"reason": ...} при ошибке/настройках.
    """
    if not GITHUB_REPO:
        return {
            "update_available": False,
            "current_version": APP_VERSION,
            "reason": "repo_not_set",
        }

    url = f"https://github.com/{GITHUB_REPO}/releases/latest"
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            response = await client.get(url, headers={"Accept": "application/vnd.github+json"})
            response.raise_for_status()
            data = response.json()
    except Exception as exc:  # noqa: BLE001 — любая сетевая ошибка не критична
        return {
            "update_available": False,
            "current_version": APP_VERSION,
            "reason": f"network_error: {exc}",
        }

    if not isinstance(data, dict):
        return {
            "update_available": False,
            "current_version": APP_VERSION,
            "reason": "bad_response",
        }

    tag = str(data.get("tag_name", "") or "")
    latest_version = tag.lstrip("vV") or tag

    download_url = ""
    assets = data.get("assets")
    if isinstance(assets, list):
        for asset in assets:
            if isinstance(asset, dict) and str(asset.get("name", "")) == EXE_NAME:
                download_url = str(asset.get("browser_download_url", "") or "")
                break

    return {
        "update_available": bool(download_url) and _is_newer(latest_version, APP_VERSION),
        "current_version": APP_VERSION,
        "latest_version": latest_version,
        "download_url": download_url,
        "release_notes": str(data.get("body", "") or ""),
    }


def apply_update(download_url: str) -> Dict[str, Any]:
    """Скачивает новый .exe и атомарно подменяет текущий (только в собранном виде).

    Порядок замены: текущий exe → MatreshkaHelper.exe.old, новый → имя текущего.
    При сбое на этапе переименования выполняется откат. Через 1 секунду запускается
    новый процесс и старый завершается.
    """
    if not FROZEN:
        return {"status": "error", "message": "Автообновление работает только в собранном .exe"}

    if not download_url.startswith("https://"):
        return {"status": "error", "message": "Некорректная ссылка для скачивания обновления"}

    current_exe = Path(sys.executable).resolve()
    old_path = APP_DIR / (current_exe.name + ".old")
    new_path = APP_DIR / (current_exe.name + ".new")

    # 1. Скачивание нового бинарника во временный файл .new.
    try:
        with httpx.Client(timeout=300.0, follow_redirects=True) as client:
            with client.stream("GET", download_url) as response:
                response.raise_for_status()
                with open(new_path, "wb") as fh:
                    for chunk in response.iter_bytes(64 * 1024):
                        fh.write(chunk)
    except Exception as exc:  # noqa: BLE001 — сетевые ошибки и проблемы записи
        try:
            new_path.unlink(missing_ok=True)
        except OSError:
            pass
        return {"status": "error", "message": f"Не удалось скачать обновление: {exc}"}

    # 2. Атомарная подмена с откатом при сбое.
    try:
        if old_path.exists():
            old_path.unlink()
        current_exe.rename(old_path)
        new_path.replace(current_exe)
    except OSError as exc:
        # Откат: возвращаем старый exe на место, если он ещё цел.
        try:
            if old_path.exists() and not current_exe.exists():
                old_path.rename(current_exe)
        except OSError:
            pass
        return {"status": "error", "message": f"Не удалось заменить .exe файл: {exc}"}

    # 3. Перезапуск нового процесса через 1 секунду и выход старого.
    def restart() -> None:
        time.sleep(1.0)
        try:
            subprocess.Popen([str(current_exe)])
        finally:
            os._exit(0)

    threading.Thread(target=restart, daemon=True).start()
    return {"status": "restarting"}