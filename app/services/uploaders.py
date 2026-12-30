"""Модульные провайдеры фото- и видеохостингов.

Фотохостинги наследуются от BaseUploader и реализуют асинхронный метод
upload(file_path, api_key) -> прямая URL-ссылка.
Видеохостинг YandexDiskVideoUploader загружает видео через REST API
Яндекс.Диска (cloud-api.yandex.net) потоково, без чтения всего файла
в память. Все сетевые и API-ошибки нормализуются в ValueError с понятным
текстом для пользователя.
"""

from __future__ import annotations

import asyncio
import re
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

# Таймаут запросов к API фотохостингов и обычных методов Яндекс.Диска.
REQUEST_TIMEOUT = 30.0

# Таймаут для потоковой загрузки крупных видеофайлов на Яндекс.Диск.
YANDEX_UPLOAD_TIMEOUT = httpx.Timeout(connect=30.0, read=600.0, write=600.0, pool=30.0)

YANDEX_DISK_API_BASE = "https://cloud-api.yandex.net/v1/disk"
YANDEX_TOKEN_IN_URL_RE = re.compile(r"access_token=([^&\s#]+)")

_YANDEX_HTTP_ERROR_MESSAGES: Dict[int, str] = {
    401: "Яндекс.Диск: токен недействителен или истёк — получите новый на Полигоне Яндекс.Диска",
    403: "Яндекс.Диск: нет доступа к Диску (проверьте права токена)",
    429: "Яндекс.Диск: слишком много запросов, попробуйте чуть позже",
    507: "Яндекс.Диск: закончилось свободное место на Диске",
}


class BaseUploader(ABC):
    """Базовый класс провайдера фотохостинга."""

    name: str = "base"
    display_name: str = "Base"

    @abstractmethod
    async def upload(self, file_path: Path, api_key: str) -> str:
        """Загружает файл и возвращает прямую URL-ссылку.

        Бросает ValueError с понятным сообщением об ошибке API/сети.
        """

    async def _post_json(self, url: str, **kwargs) -> Dict:
        """Отправляет POST-запрос и парсит JSON-ответ с единой обработкой ошибок."""
        try:
            async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
                response = await client.post(url, **kwargs)
        except httpx.TimeoutException as exc:
            raise ValueError(
                f"{self.display_name}: таймаут запроса ({REQUEST_TIMEOUT:.0f} секунд)"
            ) from exc
        except httpx.RequestError as exc:
            raise ValueError(f"{self.display_name}: сетевая ошибка — {exc}") from exc

        if response.status_code >= 400:
            raise ValueError(
                f"{self.display_name}: хостинг вернул HTTP {response.status_code}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise ValueError(f"{self.display_name}: некорректный JSON-ответ хостинга") from exc
        if not isinstance(data, dict):
            raise ValueError(f"{self.display_name}: неожиданный формат ответа хостинга")
        return data

    @staticmethod
    def _file_tuple(file_path: Path) -> tuple:
        """Читает файл в память для отправки через files=..."""
        try:
            content = file_path.read_bytes()
        except OSError as exc:
            raise ValueError(f"Не удалось прочитать файл {file_path.name}: {exc}") from exc
        return (file_path.name, content)

    @staticmethod
    def _extract_url(data: Dict, *path_keys: str) -> str:
        """Достаёт URL из вложенной структуры ответа вида data["image"]["url"]."""
        node = data
        for key in path_keys:
            if not isinstance(node, dict):
                break
            node = node.get(key)
        url = node if isinstance(node, str) else None
        if not url:
            raise ValueError(
                "Ссылка не найдена в ответе хостинга — проверьте API ключ или попробуйте другой провайдер"
            )
        return url


class FreeimageUploader(BaseUploader):
    """Freeimage.host — публичный API, работает без личного ключа."""

    name = "freeimage"
    display_name = "Freeimage.host"

    async def upload(self, file_path: Path, api_key: str) -> str:
        data = await self._post_json(
            "https://freeimage.host/api/1/upload",
            data={"key": api_key, "action": "upload", "format": "json"},
            files={"source": self._file_tuple(file_path)},
        )
        return self._extract_url(data, "image", "url")


class ImgbbUploader(BaseUploader):
    """ImgBB — требуется API ключ пользователя."""

    name = "imgbb"
    display_name = "ImgBB"

    async def upload(self, file_path: Path, api_key: str) -> str:
        if not api_key.strip():
            raise ValueError("Не указан API ключ ImgBB")
        data = await self._post_json(
            "https://api.imgbb.com/1/upload",
            params={"key": api_key.strip()},
            files={"image": self._file_tuple(file_path)},
        )
        return self._extract_url(data, "data", "url")


class ImgurUploader(BaseUploader):
    """Imgur — требуется Client-ID приложения."""

    name = "imgur"
    display_name = "Imgur"

    async def upload(self, file_path: Path, api_key: str) -> str:
        if not api_key.strip():
            raise ValueError("Не указан Client-ID Imgur")
        data = await self._post_json(
            "https://api.imgur.com/3/image",
            headers={"Authorization": f"Client-ID {api_key.strip()}"},
            files={"image": self._file_tuple(file_path)},
        )
        return self._extract_url(data, "data", "link")


# ---------------------------------------------------------------------------
# Видеохостинг: Яндекс.Диск (REST API cloud-api.yandex.net)
# ---------------------------------------------------------------------------

def extract_yandex_token(raw: str) -> str:
    """Извлекает чистый OAuth-токен Яндекс.Диска из токена, URL или строки с префиксом «OAuth »."""
    text = str(raw or "").strip().strip('"').strip("'")
    if not text:
        return ""
    match = YANDEX_TOKEN_IN_URL_RE.search(text)
    if match:
        return match.group(1).strip()
    if re.match(r"^oauth\s+", text, flags=re.IGNORECASE):
        text = re.sub(r"^oauth\s+", "", text, count=1, flags=re.IGNORECASE).strip()
    return text


class YandexDiskVideoUploader:
    """Загрузчик видеофайлов на Яндекс.Диск через REST API v1 (cloud-api.yandex.net)."""

    name: str = "yandex_disk"
    display_name: str = "Яндекс.Диск"

    @staticmethod
    def _raise_http_error(status_code: int) -> None:
        """Превращает HTTP-код ошибки API Яндекс.Диска в понятный ValueError."""
        message = _YANDEX_HTTP_ERROR_MESSAGES.get(status_code)
        if message:
            raise ValueError(message)
        raise ValueError(f"Яндекс.Диск: сервер вернул HTTP {status_code}")

    async def _request(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        token: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> httpx.Response:
        """Отправляет запрос к API Яндекс.Диска с заголовком Authorization и единой обработкой ошибок."""
        try:
            response = await client.request(
                method,
                url,
                params=params,
                headers={"Authorization": f"OAuth {token}"},
            )
        except httpx.TimeoutException as exc:
            raise ValueError(
                f"{self.display_name}: таймаут запроса ({REQUEST_TIMEOUT:.0f} секунд)"
            ) from exc
        except httpx.RequestError as exc:
            raise ValueError(f"{self.display_name}: сетевая ошибка — {exc}") from exc

        if response.status_code >= 400:
            self._raise_http_error(response.status_code)
        return response

    async def check_token(self, raw_token: str) -> Dict[str, Any]:
        """Проверяет OAuth-токен Яндекс.Диска и возвращает имя владельца и свободное место."""
        token = extract_yandex_token(raw_token)
        if not token:
            raise ValueError("Укажите OAuth-токен Яндекс.Диска или вставьте ссылку с access_token=...")

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await self._request(client, "GET", YANDEX_DISK_API_BASE, token)

        try:
            data = response.json()
        except ValueError as exc:
            raise ValueError("Яндекс.Диск: некорректный JSON-ответ сервера") from exc
        if not isinstance(data, dict):
            raise ValueError("Яндекс.Диск: неожиданный формат ответа сервера")

        user = data.get("user") if isinstance(data.get("user"), dict) else {}
        name = str(user.get("display_name") or user.get("login") or "").strip() or "Яндекс.Диск"
        total_space = data.get("total_space")
        used_space = data.get("used_space")
        free_gb = 0.0
        if isinstance(total_space, (int, float)) and isinstance(used_space, (int, float)):
            free_gb = round(max(0, total_space - used_space) / (1024 ** 3), 2)

        return {
            "ok": True,
            "name": name,
            "free_gb": free_gb,
            "clean_token": token,
        }

    @staticmethod
    def _sanitize_folder(folder_name: str) -> str:
        """Очищает имя папки на Диске от пробелов, слэшей и опасных символов."""
        cleaned = re.sub(r'[/\\:*?"<>|]', "_", str(folder_name or "").strip())
        cleaned = cleaned.strip()[:64]
        return cleaned or "MatreshkaHelper"

    async def _ensure_folder(
        self,
        client: httpx.AsyncClient,
        token: str,
        folder: str,
    ) -> None:
        """Создаёт папку на Яндекс.Диске; 201 (создана) и 409 (уже существует) — успех."""
        try:
            response = await client.put(
                f"{YANDEX_DISK_API_BASE}/resources",
                params={"path": f"disk:/{folder}"},
                headers={"Authorization": f"OAuth {token}"},
            )
        except httpx.TimeoutException as exc:
            raise ValueError(f"{self.display_name}: таймаут запроса ({REQUEST_TIMEOUT:.0f} секунд)") from exc
        except httpx.RequestError as exc:
            raise ValueError(f"{self.display_name}: сетевая ошибка — {exc}") from exc

        if response.status_code in (201, 409):
            return
        if response.status_code >= 400:
            self._raise_http_error(response.status_code)

    @staticmethod
    def _iter_chunks(file_path: Path, chunk_size: int = 1024 * 1024):
        """Генератор чанков файла по 1 МБ — файл не загружается в память целиком."""
        with file_path.open("rb") as fh:
            while True:
                chunk = fh.read(chunk_size)
                if not chunk:
                    break
                yield chunk

    @staticmethod
    def _upload_file_sync(upload_href: str, file_path: Path) -> None:
        """Потоково отправляет видеофайл на upload href Яндекс.Диска (asyncio.to_thread).

        Заголовок Authorization НЕ передаётся: href уже содержит подписанный
        токен загрузки, а лишний заголовок сервер отклоняет.
        """
        try:
            file_size = file_path.stat().st_size
        except OSError as exc:
            raise ValueError(f"Не удалось прочитать видеофайл {file_path.name}: {exc}") from exc

        try:
            with httpx.Client(timeout=YANDEX_UPLOAD_TIMEOUT) as client:
                response = client.put(
                    upload_href,
                    content=YandexDiskVideoUploader._iter_chunks(file_path),
                    headers={"Content-Length": str(file_size)},
                )
        except OSError as exc:
            raise ValueError(f"Не удалось прочитать видеофайл {file_path.name}: {exc}") from exc
        except httpx.TimeoutException as exc:
            raise ValueError("Яндекс.Диск: таймаут загрузки файла (слишком большой файл или медленная сеть)") from exc
        except httpx.RequestError as exc:
            raise ValueError(f"Яндекс.Диск: сетевая ошибка при отправке файла — {exc}") from exc

        if response.status_code in (200, 201, 202):
            return
        if response.status_code == 507:
            raise ValueError("Яндекс.Диск: закончилось свободное место на Диске")
        if response.status_code >= 400:
            raise ValueError(f"Яндекс.Диск: сервер загрузки вернул HTTP {response.status_code}")

    async def upload(
        self,
        file_path: Path,
        raw_token: str,
        folder_name: str = "MatreshkaHelper",
    ) -> str:
        """Загружает видеофайл на Яндекс.Диск и возвращает публичную ссылку (https://disk.yandex.ru/i/...)."""
        token = extract_yandex_token(raw_token)
        if not token:
            raise ValueError("Не указан OAuth-токен Яндекс.Диска — настройте в шторке настроек")
        if not file_path.exists() or not file_path.is_file():
            raise ValueError(f"Видеофайл не найден: {file_path.name}")

        folder = self._sanitize_folder(folder_name)
        # Уникальное имя на Диске: новые файлы с тем же именем никогда не
        # перезатирают старые доказательства на форуме.
        remote_name = f"{file_path.stem[:80]}_{int(time.time())}{file_path.suffix.lower()}"
        disk_path = f"disk:/{folder}/{remote_name}"

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            await self._ensure_folder(client, token, folder)

            # Запрашиваем подписанный URL загрузки.
            upload_resp = await self._request(
                client,
                "GET",
                f"{YANDEX_DISK_API_BASE}/resources/upload",
                token,
                params={"path": disk_path, "overwrite": "true"},
            )
            try:
                upload_data = upload_resp.json()
            except ValueError as exc:
                raise ValueError("Яндекс.Диск: некорректный JSON-ответ при запросе ссылки загрузки") from exc
            href = upload_data.get("href") if isinstance(upload_data, dict) else None
            if not isinstance(href, str) or not href.strip():
                raise ValueError("Яндекс.Диск: сервер не вернул адрес загрузки файла")

            # Отправляем сам видеофайл в отдельном потоке, чтобы не блокировать FastAPI.
            await asyncio.to_thread(self._upload_file_sync, href.strip(), file_path)

            # Публикуем файл, чтобы получить публичную ссылку со встроенным плеером.
            await self._request(
                client,
                "PUT",
                f"{YANDEX_DISK_API_BASE}/resources/publish",
                token,
                params={"path": disk_path},
            )

            # public_url может появиться не сразу после publish — до 3 попыток.
            public_url = ""
            for attempt in range(3):
                info_resp = await self._request(
                    client,
                    "GET",
                    f"{YANDEX_DISK_API_BASE}/resources",
                    token,
                    params={"path": disk_path, "fields": "public_url"},
                )
                try:
                    info_data = info_resp.json()
                except ValueError as exc:
                    raise ValueError("Яндекс.Диск: некорректный JSON-ответ при получении публичной ссылки") from exc
                candidate = info_data.get("public_url") if isinstance(info_data, dict) else None
                if isinstance(candidate, str) and candidate.strip():
                    public_url = candidate.strip()
                    break
                if attempt < 2:
                    await asyncio.sleep(0.5)

        if not public_url:
            raise ValueError("Яндекс.Диск: не удалось получить публичную ссылку после публикации")
        return public_url


# Реестр доступных провайдеров фотохостинга.
UPLOADERS: Dict[str, BaseUploader] = {
    "freeimage": FreeimageUploader(),
    "imgbb": ImgbbUploader(),
    "imgur": ImgurUploader(),
}

# Провайдер видеохостинга.
yandex_disk_uploader = YandexDiskVideoUploader()


def get_uploader(name: str) -> BaseUploader:
    """Возвращает провайдер фотохостинга по имени; неизвестное имя — ValueError."""
    uploader = UPLOADERS.get(name)
    if uploader is None:
        raise ValueError(f"Неизвестный провайдер фотохостинга: {name}")
    return uploader