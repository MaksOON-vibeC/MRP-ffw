"""Точка входа FastAPI: раздача статики и API роуты Matreshka Forum Helper."""

from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import re
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import load_settings, save_settings
from app.paths import DATA_DIR, STATIC_DIR, UPLOADS_DIR
from app.version import APP_VERSION, GITHUB_REPO
from app.services.cleaner import cleaner_loop
from app.services.network import build_mobile_url, generate_qr_base64, get_local_ip
from app.services.templates import (
    load_profile,
    load_templates,
    reorder_templates,
    save_profile,
    save_templates,
)
from app.services.uploaders import (
    UPLOADERS,
    extract_yandex_token,
    get_uploader,
    yandex_disk_uploader,
)
from app.services.updater import apply_update, check_for_updates

# Разрешённые расширения изображений и видео для загрузки.
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".3gp"}
ALLOWED_MEDIA_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_VIDEO_EXTENSIONS
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 МБ на чанк при потоковой записи на диск

SESSION_NAME_RE = re.compile(r"^session_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}$")
META_FILENAME = "meta.json"

# Оперативное состояние мобильного клиента (в памяти, без записи на диск).
mobile_state = {"last_seen": 0.0, "auto_collapsed_triggered": False}


def is_video_filename(filename: str) -> bool:
    """Возвращает True, если расширение файла относится к видео."""
    return Path(filename).suffix.lower() in ALLOWED_VIDEO_EXTENSIONS


# ---------------------------------------------------------------------------
# Сессии
# ---------------------------------------------------------------------------

def _today_prefix() -> str:
    return datetime.now().strftime("session_%Y-%m-%d_")


def get_current_session() -> str:
    """Возвращает имя текущей сессии: последняя папка, созданная сегодня.

    Если папки за сегодня нет — создаёт новую `uploads/session_YYYY-MM-DD_HH-MM-SS`.
    """
    try:
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        today = _today_prefix()
        candidates = [
            p for p in UPLOADS_DIR.iterdir()
            if p.is_dir() and SESSION_NAME_RE.match(p.name) and p.name.startswith(today)
        ]
        if candidates:
            # Самая свежая по времени создания (mtime).
            candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            return candidates[0].name

        new_name = datetime.now().strftime("session_%Y-%m-%d_%H-%M-%S")
        (UPLOADS_DIR / new_name).mkdir(parents=True, exist_ok=False)
        print(f"[main] Создана новая сессия: {new_name}")
        return new_name
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Ошибка файловой системы: {exc}")


def create_new_session() -> str:
    """Принудительно создаёт новую папку сессии (кнопка «Новая сессия»)."""
    try:
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        base = datetime.now().strftime("session_%Y-%m-%d_%H-%M-%S")
        name = base
        counter = 1
        while (UPLOADS_DIR / name).exists():
            name = f"{base}_{counter}"
            counter += 1
        (UPLOADS_DIR / name).mkdir(parents=True, exist_ok=False)
        print(f"[main] Создана новая сессия вручную: {name}")
        return name
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Ошибка файловой системы: {exc}")


def _session_dir(session: str) -> Path:
    """Безопасный путь к папке сессии (защита от path traversal)."""
    if not SESSION_NAME_RE.match(session):
        raise HTTPException(status_code=400, detail="Некорректное имя сессии")
    return UPLOADS_DIR / session


def _session_media_files(session_dir: Path) -> Dict[str, Tuple[float, int]]:
    """Словарь {имя_файла: (mtime, size)} для всех фото и видео папки сессии."""
    media: Dict[str, Tuple[float, int]] = {}
    try:
        for entry in session_dir.iterdir():
            if not entry.is_file() or entry.name == META_FILENAME:
                continue
            if entry.suffix.lower() not in ALLOWED_MEDIA_EXTENSIONS:
                continue
            try:
                st = entry.stat()
                media[entry.name] = (st.st_mtime, st.st_size)
            except OSError:
                continue
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Ошибка чтения папки сессии: {exc}")
    return media


# ---------------------------------------------------------------------------
# Метаданные сессии (meta.json): порядок файлов и ссылки на хостинг
# ---------------------------------------------------------------------------

def _read_meta(session_dir: Path) -> Dict[str, Any]:
    """Читает meta.json; при отсутствии/битом файле возвращает пустую структуру."""
    path = session_dir / META_FILENAME
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"order": [], "links": {}}
    if not isinstance(raw, dict):
        return {"order": [], "links": {}}

    order = [str(x) for x in raw.get("order", []) if isinstance(x, str)]
    links_raw = raw.get("links")
    links: Dict[str, Any] = {}
    if isinstance(links_raw, dict):
        links = dict(links_raw)
    return {"order": order, "links": links}


def _write_meta(session_dir: Path, meta: Dict[str, Any]) -> None:
    """Атомарно записывает meta.json папки сессии."""
    path = session_dir / META_FILENAME
    tmp = path.with_suffix(".json.tmp")
    try:
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Не удалось сохранить meta.json: {exc}")


# ---------------------------------------------------------------------------
# Lifespan: стартовые директории и фоновый cleaner
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RuntimeError(f"Не удалось создать каталоги data/ и uploads/: {exc}")

    # Гарантируем наличие настроек и текущей сессии.
    load_settings()
    get_current_session()

    cleaner_task = asyncio.create_task(cleaner_loop())
    try:
        yield
    finally:
        cleaner_task.cancel()
        try:
            await cleaner_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Matreshka Forum Helper", version=APP_VERSION, lifespan=lifespan)

# Каталоги должны существовать до монтирования StaticFiles.
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

# Монтирование статики и загрузок.
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")


# ---------------------------------------------------------------------------
# Страницы
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
async def desktop_page() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "desktop.html"))


@app.get("/mobile", include_in_schema=False)
async def mobile_page() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "mobile.html"))


# ---------------------------------------------------------------------------
# API: информация и настройки
# ---------------------------------------------------------------------------

def _build_info_payload() -> Dict[str, Any]:
    settings = load_settings()
    port = int(settings.get("port", 8000))
    host_ip = str(settings.get("host_ip", "") or "")
    session = get_current_session()
    url = build_mobile_url(port, host_ip)
    return {
        "url": url,
        "qr_base64": generate_qr_base64(url),
        "session": session,
        "settings": settings,
    }


@app.get("/api/info")
async def api_info() -> JSONResponse:
    try:
        return JSONResponse(_build_info_payload())
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Ошибка сбора информации: {exc}")


class SettingsUpdate(BaseModel):
    """Тело запроса POST /api/settings.

    auto_delete_disabled — полностью отключает фоновую автоочистку uploads/
    (см. app/services/cleaner.py); по умолчанию False.
    yandex_disk — настройки загрузки видео на Яндекс.Диск (access_token, folder_name).
    """

    cleanup_ttl_hours: float
    host_ip: Optional[str] = None
    active_uploader: str = ""
    api_keys: Optional[Dict[str, str]] = None
    auto_delete_disabled: bool = False
    yandex_disk: Optional[Dict[str, Any]] = None


@app.post("/api/settings")
async def api_update_settings(payload: SettingsUpdate) -> JSONResponse:
    """Обновляет настройки: TTL, host_ip, активный фотохостинг, API ключи, Яндекс.Диск и автоудаление."""
    hours = payload.cleanup_ttl_hours
    if not (1 <= hours <= 8760):
        raise HTTPException(status_code=400, detail="TTL должен быть в диапазоне от 1 до 8760 часов")

    # IP определяется автоматически; host_ip обновляется только если
    # поле явно передано (иначе сохранённое значение не затирается).
    host_ip: Optional[str] = payload.host_ip.strip() if payload.host_ip is not None else None
    if host_ip:
        # Простая проверка формата IPv4.
        parts = host_ip.split(".")
        valid = (
            len(parts) == 4
            and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)
        )
        if not valid:
            raise HTTPException(status_code=400, detail="host_ip должен быть корректным IPv4-адресом")

    active_uploader = (payload.active_uploader or "").strip()
    if active_uploader and active_uploader not in UPLOADERS:
        raise HTTPException(
            status_code=400,
            detail=f"Неизвестный провайдер фотохостинга: {active_uploader}",
        )

    settings = load_settings()
    settings["cleanup_ttl_hours"] = hours
    if host_ip is not None:
        settings["host_ip"] = host_ip
    if active_uploader:
        settings["active_uploader"] = active_uploader

    # Мягкое слияние API ключей: пользовательские значения не затираются целиком.
    if payload.api_keys is not None:
        merged_keys = dict(settings.get("api_keys") or {})
        for key, value in payload.api_keys.items():
            if isinstance(key, str) and isinstance(value, str):
                merged_keys[key] = value.strip()
        settings["api_keys"] = merged_keys

    # Настройки видеохостинга Яндекс.Диск.
    if payload.yandex_disk is not None:
        current_yd = dict(settings.get("yandex_disk") or {})
        if "access_token" in payload.yandex_disk:
            current_yd["access_token"] = extract_yandex_token(str(payload.yandex_disk.get("access_token") or ""))
        if "folder_name" in payload.yandex_disk:
            folder_name = str(payload.yandex_disk.get("folder_name") or "").strip()[:64]
            current_yd["folder_name"] = folder_name or "MatreshkaHelper"
        settings["yandex_disk"] = current_yd

    # v1.2.0: флаг «Не удалять» — отключает фоновую автоочистку uploads/.
    settings["auto_delete_disabled"] = bool(payload.auto_delete_disabled)

    try:
        save_settings(settings)
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return JSONResponse({"ok": True, "settings": settings})


@app.post("/api/yandex-disk/check")
async def api_yandex_disk_check(payload: Optional[Dict[str, Any]] = None) -> JSONResponse:
    """Проверяет OAuth-токен Яндекс.Диска и возвращает имя владельца и свободное место."""
    raw_token = ""
    if isinstance(payload, dict) and isinstance(payload.get("access_token"), str):
        raw_token = payload["access_token"].strip()
    if not raw_token:
        settings = load_settings()
        raw_token = str((settings.get("yandex_disk") or {}).get("access_token", "") or "")

    try:
        result = await yandex_disk_uploader.check_token(raw_token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return JSONResponse(result)


@app.post("/api/session/new")
async def api_new_session() -> JSONResponse:
    """Создаёт новую папку сессии и возвращает обновлённую информацию."""
    create_new_session()
    try:
        return JSONResponse(_build_info_payload())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Ошибка сбора информации: {exc}")


# ---------------------------------------------------------------------------
# API: загрузка файлов с телефона
# ---------------------------------------------------------------------------

def _safe_filename(original: str) -> str:
    """Очищает имя файла от путей и нежелательных символов."""
    name = os.path.basename(original.strip())
    if not name or name in (".", ".."):
        return ""
    # Оставляем буквы, цифры, дефис, подчёркивание и точку.
    cleaned = re.sub(r"[^\w.\-]", "_", name, flags=re.UNICODE)
    return cleaned.lstrip(".")


def _resolve_extension(ext: str, content_type: str) -> str:
    """Подбирает допустимое расширение файла, если телефон прислал файл без него."""
    if ext in ALLOWED_MEDIA_EXTENSIONS:
        return ext
    ct = content_type.split(";")[0].strip().lower()
    fallback_map = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
        "video/mp4": ".mp4",
        "video/quicktime": ".mov",
        "video/webm": ".webm",
        "video/x-matroska": ".mkv",
        "video/x-msvideo": ".avi",
        "video/3gpp": ".3gp",
    }
    if ct in fallback_map:
        return fallback_map[ct]
    guessed = mimetypes.guess_extension(ct) or ""
    if guessed.lower() in ALLOWED_MEDIA_EXTENSIONS:
        return guessed.lower()
    if ct.startswith("video/"):
        return ".mp4"
    if ct.startswith("image/"):
        return ".jpg"
    return ""


@app.post("/api/mobile/ping")
async def api_mobile_ping() -> JSONResponse:
    """Пинг мобильного клиента: обновляет время последней активности.

    Если с прошлого пинга прошло более 60 секунд (новое подключение),
    разрешаем повторное авто-сворачивание шторки на ПК.
    """
    now = time.time()
    if now - mobile_state["last_seen"] > 60.0:
        mobile_state["auto_collapsed_triggered"] = False
    mobile_state["last_seen"] = now
    return JSONResponse({"status": "ok"})


@app.get("/api/mobile/status")
async def api_mobile_status() -> JSONResponse:
    """Статус мобильного клиента для ПК-интерфейса.

    is_online — телефон пинговал сервер менее 20 секунд назад.
    should_auto_collapse — однократный сигнал свернуть шторку после подключения.
    """
    is_online = (time.time() - mobile_state["last_seen"]) < 20.0
    should_auto_collapse = False
    if is_online and not mobile_state["auto_collapsed_triggered"]:
        should_auto_collapse = True
        mobile_state["auto_collapsed_triggered"] = True
    return JSONResponse({"is_online": is_online, "should_auto_collapse": should_auto_collapse})


@app.post("/api/upload")
async def api_upload(files: List[UploadFile]) -> JSONResponse:
    """Потоковый приём фото и видео с телефона в текущую папку сессии."""
    # Загрузка с телефона — тоже признак активности мобильного клиента.
    mobile_state["last_seen"] = time.time()
    if not files:
        raise HTTPException(status_code=400, detail="Не передано ни одного файла")

    session = get_current_session()
    session_dir = _session_dir(session)
    saved: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []

    for upload in files:
        original_name = _safe_filename(upload.filename or "")
        if not original_name:
            errors.append({"filename": upload.filename or "(без имени)", "error": "Некорректное имя файла"})
            try:
                await upload.close()
            except Exception:  # noqa: BLE001
                pass
            continue

        raw_ext = Path(original_name).suffix.lower()
        content_type = (upload.content_type or "").lower()
        ext = _resolve_extension(raw_ext, content_type)
        if not ext:
            errors.append({"filename": original_name, "error": "Разрешены только фото и видео"})
            try:
                await upload.close()
            except Exception:  # noqa: BLE001
                pass
            continue

        stem = Path(original_name).stem or "media"
        target = session_dir / f"{stem}{ext}"
        counter = 1
        base_ts = int(time.time())
        while target.exists():
            # Коллизия имён — добавляем timestamp и счётчик.
            suffix = f"_{base_ts}" if counter == 1 else f"_{base_ts}_{counter}"
            target = session_dir / f"{stem}{suffix}{ext}"
            counter += 1

        total_size = 0
        try:
            with target.open("wb") as out:
                while True:
                    chunk = await upload.read(UPLOAD_CHUNK_SIZE)
                    if not chunk:
                        break
                    out.write(chunk)
                    total_size += len(chunk)
            if total_size == 0:
                target.unlink(missing_ok=True)
                errors.append({"filename": original_name, "error": "Пустой файл"})
                continue
        except OSError as exc:
            target.unlink(missing_ok=True)
            errors.append({"filename": original_name, "error": f"Ошибка записи на диск: {exc}"})
            continue
        finally:
            try:
                await upload.close()
            except Exception:  # noqa: BLE001
                pass

        saved.append({
            "filename": target.name,
            "url": f"/uploads/{session}/{target.name}",
            "timestamp": int(target.stat().st_mtime),
            "size": total_size,
            "media_type": "video" if is_video_filename(target.name) else "image",
        })

    # Новые файлы добавляются в конец списка порядка в meta.json.
    if saved:
        meta = _read_meta(session_dir)
        for item in saved:
            if item["filename"] not in meta["order"]:
                meta["order"].append(item["filename"])
        _write_meta(session_dir, meta)

    return JSONResponse({"saved": saved, "errors": errors, "session": session})


# ---------------------------------------------------------------------------
# API: список файлов, сортировка, удаление
# ---------------------------------------------------------------------------

def _list_session_files(session: str) -> List[Dict[str, Any]]:
    """Файлы сессии строго в порядке meta.json["order"], синхронно с диском."""
    session_dir = _session_dir(session)
    meta = _read_meta(session_dir)
    disk_files = _session_media_files(session_dir)

    ordered_names: List[str] = []
    seen: set = set()
    for name in meta["order"]:
        if name in disk_files and name not in seen:
            ordered_names.append(name)
            seen.add(name)
    # Файлы, отсутствующие в порядке (добавленные вручную) — в конец по mtime.
    for name in sorted(disk_files, key=lambda n: disk_files[n][0]):
        if name not in seen:
            ordered_names.append(name)
            seen.add(name)

    files: List[Dict[str, Any]] = []
    for name in ordered_names:
        mtime, size = disk_files[name]
        link = meta["links"].get(name)
        remote_url = None
        provider = None
        if isinstance(link, dict):
            remote_url = link.get("url") if isinstance(link.get("url"), str) else None
            provider = link.get("provider") if isinstance(link.get("provider"), str) else None
        files.append({
            "filename": name,
            "url": f"/uploads/{session}/{name}",
            "timestamp": int(mtime),
            "size": size,
            "media_type": "video" if is_video_filename(name) else "image",
            "remote_url": remote_url,
            "provider": provider,
        })
    return files


@app.get("/api/files")
async def api_files() -> JSONResponse:
    """Список фото и видео текущей сессии в порядке из meta.json."""
    session = get_current_session()
    return JSONResponse({"session": session, "files": _list_session_files(session)})


@app.post("/api/files/reorder")
async def api_reorder(payload: Dict[str, Any]) -> JSONResponse:
    """Перезаписывает порядок файлов сессии в meta.json."""
    if "order" not in payload or not isinstance(payload["order"], list):
        raise HTTPException(status_code=400, detail="Поле order должно быть массивом имён файлов")

    session = get_current_session()
    session_dir = _session_dir(session)
    disk_files = _session_media_files(session_dir)

    new_order: List[str] = []
    seen: set = set()
    for raw_name in payload["order"]:
        name = os.path.basename(str(raw_name).strip())
        if name in disk_files and name not in seen:
            new_order.append(name)
            seen.add(name)
    # Файлы, не указанные в запросе, сохраняются в конце.
    for name in sorted(disk_files, key=lambda n: disk_files[n][0]):
        if name not in seen:
            new_order.append(name)
            seen.add(name)

    meta = _read_meta(session_dir)
    meta["order"] = new_order
    _write_meta(session_dir, meta)
    return JSONResponse({"ok": True, "order": new_order})


@app.delete("/api/files/{filename}")
async def api_delete_file(filename: str) -> JSONResponse:
    """Удаляет конкретный файл из текущей сессии и его метаданные."""
    safe_name = os.path.basename(filename.strip())
    if not safe_name or safe_name in (".", ".."):
        raise HTTPException(status_code=400, detail="Некорректное имя файла")

    session = get_current_session()
    session_dir = _session_dir(session)
    target = session_dir / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="Файл не найден")
    if not target.is_file():
        raise HTTPException(status_code=400, detail="Это не файл")

    try:
        target.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Не удалось удалить файл: {exc}")

    # Чистим метаданные удалённого файла.
    meta = _read_meta(session_dir)
    meta["order"] = [n for n in meta["order"] if n != safe_name]
    meta["links"].pop(safe_name, None)
    _write_meta(session_dir, meta)
    return JSONResponse({"ok": True, "deleted": safe_name})


# ---------------------------------------------------------------------------
# API: пакетная загрузка на фото- и видеохостинг
# ---------------------------------------------------------------------------

@app.post("/api/upload-remote")
async def api_upload_remote(payload: Optional[Dict[str, Any]] = None) -> JSONResponse:
    """Последовательно загружает файлы сессии на хостинг.

    Фотографии отправляются через активный фотохостинг (Freeimage/ImgBB/Imgur),
    видеофайлы — на Яндекс.Диск. Если filenames не передан — берутся все файлы
    без remote_url.
    """
    settings = load_settings()
    provider_name = str(settings.get("active_uploader", "freeimage"))
    api_key = str((settings.get("api_keys") or {}).get(provider_name, "") or "")
    yd_cfg = settings.get("yandex_disk") or {}
    yd_token = str(yd_cfg.get("access_token", "") or "")
    yd_folder = str(yd_cfg.get("folder_name", "MatreshkaHelper") or "MatreshkaHelper")

    session = get_current_session()
    session_dir = _session_dir(session)
    meta = _read_meta(session_dir)
    disk_files = _session_media_files(session_dir)

    requested = payload.get("filenames") if isinstance(payload, dict) else None
    targets: List[str] = []
    if isinstance(requested, list):
        for raw_name in requested:
            name = os.path.basename(str(raw_name).strip())
            if name in disk_files and name not in targets:
                targets.append(name)
    else:
        # Все файлы, у которых ещё нет прямой ссылки.
        for name in sorted(disk_files, key=lambda n: disk_files[n][0]):
            link = meta["links"].get(name)
            has_url = isinstance(link, dict) and isinstance(link.get("url"), str)
            if not has_url:
                targets.append(name)

    image_uploader = None
    if any(not is_video_filename(name) for name in targets):
        try:
            image_uploader = get_uploader(provider_name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    uploaded = 0
    used_providers: List[str] = []
    errors: List[Dict[str, str]] = []

    for name in targets:
        try:
            if is_video_filename(name):
                url = await yandex_disk_uploader.upload(
                    session_dir / name,
                    yd_token,
                    folder_name=yd_folder,
                )
                used_provider = yandex_disk_uploader.name
            else:
                url = await image_uploader.upload(session_dir / name, api_key)
                used_provider = image_uploader.name
        except ValueError as exc:
            errors.append({"filename": name, "error": str(exc)})
            continue
        except Exception as exc:  # noqa: BLE001
            errors.append({"filename": name, "error": f"Непредвиденная ошибка: {exc}"})
            continue

        meta["links"][name] = {"url": url, "provider": used_provider}
        if used_provider not in used_providers:
            used_providers.append(used_provider)
        uploaded += 1
        # Сохраняем прогресс после каждого успешного файла.
        try:
            _write_meta(session_dir, meta)
        except HTTPException:
            pass

    return JSONResponse({
        "uploaded": uploaded,
        "errors": errors,
        "provider": used_providers[0] if len(used_providers) == 1 else ", ".join(used_providers) or provider_name,
        "providers": used_providers,
        "session": session,
    })


# ---------------------------------------------------------------------------
# API: профиль игрока и шаблоны «Кодов подачи» (Milestone 3)
# ---------------------------------------------------------------------------

@app.get("/api/profile")
async def api_get_profile() -> JSONResponse:
    """Возвращает профиль игрока из data/profile.json."""
    try:
        return JSONResponse(load_profile())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Ошибка чтения профиля: {exc}")


@app.post("/api/profile")
async def api_save_profile(payload: Dict[str, Any]) -> JSONResponse:
    """Сохраняет профиль игрока (my_nick, server, fraction, rank, vk_link, custom_tags).

    Старые profile.json без полей rank/custom_tags мягко дополняются дефолтами
    при чтении. Ключи custom_tags нормализуются (нижний регистр, [a-z0-9_]),
    пустые ключи и зарезервированные системные имена игнорируются.
    """
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Некорректный формат профиля")
    try:
        save_profile(payload)
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return JSONResponse({"ok": True, "profile": load_profile()})


@app.get("/api/templates")
async def api_get_templates() -> JSONResponse:
    """Возвращает список всех шаблонов из data/templates.json."""
    try:
        return JSONResponse({"templates": load_templates()})
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Ошибка чтения шаблонов: {exc}")


@app.post("/api/templates")
async def api_save_template(payload: Dict[str, Any]) -> JSONResponse:
    """Создаёт новый или обновляет существующий шаблон.

    Если id пустой — генерирует уникальный `tpl_<timestamp>`.
    """
    title = str(payload.get("title", "")).strip()
    body = payload.get("body")
    if not title:
        raise HTTPException(status_code=400, detail="Поле title обязательно")
    if not isinstance(body, str) or not body.strip():
        raise HTTPException(status_code=400, detail="Поле body должно быть непустой строкой")

    tpl_id = str(payload.get("id", "") or "").strip()
    templates = load_templates()

    if not tpl_id:
        tpl_id = f"tpl_{int(time.time())}"
        # Защита от коллизии при мгновенном создании нескольких шаблонов.
        while any(t["id"] == tpl_id for t in templates):
            tpl_id += "_x"

    new_template = {"id": tpl_id, "title": title, "body": body}
    replaced = False
    for index, existing in enumerate(templates):
        if existing["id"] == tpl_id:
            templates[index] = new_template
            replaced = True
            break
    if not replaced:
        templates.append(new_template)

    try:
        save_templates(templates)
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return JSONResponse({"ok": True, "template": new_template})


@app.put("/api/templates/reorder")
async def api_reorder_templates(payload: Dict[str, Any]) -> JSONResponse:
    """Пересортировка шаблонов (v1.2.2): сохраняет порядок id из запроса.

    Тело: {"ids": ["id1", "id2", ...]}. Шаблоны вне списка остаются в конце.
    """
    raw_ids = payload.get("ids")
    if not isinstance(raw_ids, list) or not raw_ids:
        raise HTTPException(status_code=400, detail="Поле ids должно быть непустым массивом строк")
    ids: List[str] = []
    for item in raw_ids:
        if not isinstance(item, str) or not item.strip():
            raise HTTPException(status_code=400, detail="ids должен содержать только непустые строки")
        ids.append(item.strip())
    try:
        ordered = reorder_templates(ids)
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return JSONResponse({"ok": True, "templates": ordered})


# ---------------------------------------------------------------------------
# API: обмен шаблонами в формате JSON (Milestone 4.2)
# ---------------------------------------------------------------------------

@app.get("/api/templates/export")
async def api_export_templates() -> Response:
    """Выгружает все шаблоны скачиваемым JSON-файлом для обмена между игроками."""
    try:
        templates = load_templates()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Ошибка чтения шаблонов: {exc}")

    payload = json.dumps(templates, ensure_ascii=False, indent=2).encode("utf-8")
    return Response(
        content=payload,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="matreshka_templates.json"'},
    )


@app.post("/api/templates/import")
async def api_import_templates(file: UploadFile = File(...)) -> JSONResponse:
    """Импортирует шаблоны из загруженного .json-файла.

    Валидация: JSON-массив объектов с непустыми строковыми title и body.
    Существующие id не затираются — для дублей и пустых id генерируются
    новые уникальные `tpl_<timestamp>_<index>`.
    """
    raw = await file.read()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Файл не является корректным JSON")
    finally:
        await file.close()

    if not isinstance(data, list):
        raise HTTPException(status_code=400, detail="JSON должен содержать массив шаблонов")

    templates = load_templates()
    existing_ids = {t["id"] for t in templates}
    base_ts = int(time.time())
    imported = 0

    for index, item in enumerate(data):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        body = item.get("body")
        if not title or not isinstance(body, str) or not body.strip():
            continue

        tpl_id = str(item.get("id", "") or "").strip()
        if not tpl_id or tpl_id in existing_ids:
            # Не затираем пользовательские шаблоны — генерируем новый уникальный id.
            tpl_id = f"tpl_{base_ts}_{index}"
            while tpl_id in existing_ids:
                tpl_id += "_x"
        existing_ids.add(tpl_id)
        templates.append({"id": tpl_id, "title": title, "body": body})
        imported += 1

    if imported == 0:
        raise HTTPException(status_code=400, detail="В файле не найдено ни одного корректного шаблона")

    try:
        save_templates(templates)
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return JSONResponse({"imported": imported})


# ---------------------------------------------------------------------------
# API: версия и автообновления через GitHub Releases (Milestone 5)
# ---------------------------------------------------------------------------

@app.get("/api/version")
async def api_version() -> JSONResponse:
    """Текущая версия приложения и признак настроенного GitHub-репозитория."""
    return JSONResponse({"version": APP_VERSION, "repo_configured": bool(GITHUB_REPO)})


@app.get("/api/update/check")
async def api_update_check() -> JSONResponse:
    """Проверяет наличие новой версии на GitHub Releases (безопасно при любой ошибке сети)."""
    try:
        return JSONResponse(await check_for_updates())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Ошибка проверки обновлений: {exc}")


@app.post("/api/update/install")
async def api_update_install(payload: Dict[str, Any]) -> JSONResponse:
    """Скачивает и устанавливает обновление по ссылке из GitHub Releases.

    Работает только в собранном .exe; при успехе возвращает {"status": "restarting"}.
    """
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Некорректный формат запроса")
    download_url = str(payload.get("download_url", "") or "").strip()
    if not download_url:
        raise HTTPException(status_code=400, detail="Поле download_url обязательно")

    result = apply_update(download_url)
    if result.get("status") == "error":
        raise HTTPException(status_code=500, detail=str(result.get("message", "Ошибка обновления")))
    return JSONResponse(result)


@app.delete("/api/templates/{tpl_id}")
async def api_delete_template(tpl_id: str) -> JSONResponse:
    """Удаляет шаблон по id."""
    safe_id = os.path.basename(tpl_id.strip())
    if not safe_id:
        raise HTTPException(status_code=400, detail="Некорректный id шаблона")

    templates = load_templates()
    remaining = [t for t in templates if t["id"] != safe_id]
    if len(remaining) == len(templates):
        raise HTTPException(status_code=404, detail="Шаблон не найден")

    try:
        save_templates(remaining)
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return JSONResponse({"ok": True, "deleted": safe_id})


if __name__ == "__main__":
    import uvicorn

    settings = load_settings()
    port = int(settings.get("port", 8000))
    print(f"[main] Сервер запущен: http://{get_local_ip()}:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)