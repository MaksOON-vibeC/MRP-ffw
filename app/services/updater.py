"""Модуль автообновлений через GitHub Releases (Milestone 5, фикс v1.0.3).

check_for_updates() — асинхронно опрашивает официальный REST API GitHub
(https://api.github.com/repos/{repo}/releases/latest) и сравнивает теги.
apply_update()      — только в собранном .exe: скачивает новый бинарник,
                      атомарно подменяет текущий и перезапускается.

В v1.0.2 запрос шёл на веб-страницу github.com/{repo}/releases/latest, которая
отдаёт HTML вместо JSON — проверка всегда падала с network_error, а фронтенд
показывал «Обновлений нет» вместо реальной причины.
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

# Обязательные заголовки для GitHub REST API: без User-Agent запрос может
# быть отклонён, Accept фиксирует формат ответа.
API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "MatreshkaHelper-Updater",
}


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
    """Проверяет наличие новой версии через официальный GitHub REST API.

    Возвращает {"update_available", "current_version", "latest_version",
    "download_url", "release_notes", "reason"}. reason: "up_to_date", "no_releases",
    "asset_missing", "http_error_<код>", "network_error: ...", "bad_response",
    "repo_not_set".
    """
    if not GITHUB_REPO:
        return {
            "update_available": False,
            "current_version": APP_VERSION,
            "reason": "repo_not_set",
        }

    repo = GITHUB_REPO.strip()
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            response = await client.get(url, headers=API_HEADERS)
    except Exception as exc:  # noqa: BLE001 — любая сетевая ошибка не критична
        return {
            "update_available": False,
            "current_version": APP_VERSION,
            "reason": f"network_error: {exc}",
        }

    if response.status_code == 404:
        # Репозиторий доступен, но ни одного релиза ещё не опубликовано.
        return {
            "update_available": False,
            "current_version": APP_VERSION,
            "reason": "no_releases",
        }
    if response.status_code != 200:
        return {
            "update_available": False,
            "current_version": APP_VERSION,
            "reason": f"http_error_{response.status_code}",
        }

    try:
        data = response.json()
    except ValueError:
        return {
            "update_available": False,
            "current_version": APP_VERSION,
            "reason": "bad_response",
        }

    if not isinstance(data, dict):
        return {
            "update_available": False,
            "current_version": APP_VERSION,
            "reason": "bad_response",
        }

    tag = str(data.get("tag_name", "") or "").strip()
    latest_version = tag.lstrip("vV").strip() or tag

    download_url = ""
    assets = data.get("assets")
    if isinstance(assets, list):
        for asset in assets:
            if isinstance(asset, dict) and str(asset.get("name", "")) == EXE_NAME:
                download_url = str(asset.get("browser_download_url", "") or "")
                break

    base_result: Dict[str, Any] = {
        "current_version": APP_VERSION,
        "latest_version": latest_version,
        "download_url": download_url,
        "release_notes": str(data.get("body", "") or ""),
    }

    if not _is_newer(latest_version, APP_VERSION):
        # Текущая версия совпадает с релизом или новее — обновлений нет.
        base_result["update_available"] = False
        base_result["reason"] = "up_to_date"
        return base_result

    if not download_url:
        # Релиз новее, но бинарник к нему ещё не прикреплён — ставить нечего.
        base_result["update_available"] = False
        base_result["reason"] = "asset_missing"
        return base_result

    base_result["update_available"] = True
    base_result["reason"] = "ok"
    return base_result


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
    # User-Agent обязателен: GitHub CDN может отклонять запросы без него;
    # follow_redirects=True — редирект с github.com на objects.githubusercontent.com.
    try:
        with httpx.Client(timeout=300.0, follow_redirects=True,
                          headers={"User-Agent": "MatreshkaHelper-Updater"}) as client:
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

    # 3. Перезапуск нового процесса и выход старого.
    #
    # v1.1.0: фикс падения _overlapped.pyd при перезапуске .exe после
    # автообновления — окружение нового процесса очищается от переменных
    # _MEI*/_PYI*, запуск detached (отдельная группа процессов, не умрёт
    # вместе с нами).
    # v1.1.1: флаг PYINSTALLER_RESET_ENVIRONMENT заставляет бутлоадер
    # распаковаться в свежую временную папку.
    # v1.1.2: убрана обёртка `cmd /c timeout ... && start "" "..."` — Python
    # экранировал внутренние двойные кавычки в \" и Windows выдавал ошибку
    # «Windows не удается найти "\\"». Новый .exe теперь запускается напрямую
    # списком аргументов без оболочки cmd; задержку 1.5 с даёт time.sleep() в
    # Python — этого хватает, чтобы FastAPI успел отдать HTTP-ответ клиенту и
    # старый процесс успел освободить порт 8000.
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI"))}
    clean_env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"

    def restart() -> None:
        # Пауза в Python: FastAPI успевает отправить ответ фронтенду, старый
        # процесс освобождает порт и временную папку перед стартом нового.
        time.sleep(1.5)
        try:
            # v1.2.0: --no-browser — новый .exe не должен открывать браузер
            # при перезапуске после автообновления (run_desktop.py его учитывает).
            subprocess.Popen(
                [str(current_exe), "--no-browser"],
                cwd=str(current_exe.parent),
                env=clean_env,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                close_fds=True,
            )
        finally:
            os._exit(0)

    threading.Thread(target=restart, daemon=True).start()
    return {"status": "restarting"}