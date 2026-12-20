"""Модульные провайдеры фотохостингов (Milestone 2).

Каждый провайдер наследуется от BaseUploader и реализует асинхронный
метод upload(file_path, api_key) -> прямая URL-ссылка. Все сетевые
ошибки нормализуются в ValueError с понятным текстом для пользователя.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict

import httpx

# Таймаут запросов к API фотохостингов.
REQUEST_TIMEOUT = 30.0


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
                f"Ссылка не найдена в ответе хостинга — проверьте API ключ или попробуйте другой провайдер"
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


# Реестр доступных провайдеров.
UPLOADERS: Dict[str, BaseUploader] = {
    "freeimage": FreeimageUploader(),
    "imgbb": ImgbbUploader(),
    "imgur": ImgurUploader(),
}


def get_uploader(name: str) -> BaseUploader:
    """Возвращает провайдер по имени; неизвестное имя — ValueError."""
    uploader = UPLOADERS.get(name)
    if uploader is None:
        raise ValueError(f"Неизвестный провайдер фотохостинга: {name}")
    return uploader