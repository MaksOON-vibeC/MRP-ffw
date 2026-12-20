"""Единый резолвер путей для запуска из исходников и PyInstaller --onefile (Milestone 4.2).

BUNDLE_DIR — каталог со встроенными ресурсами (статика):
    • в .exe — временная папка распаковки `sys._MEIPASS`;
    • при запуске из Python — корень проекта.

APP_DIR — каталог для пользовательских данных (data/, uploads/):
    • в .exe — папка рядом с исполняемым файлом;
    • при запуске из Python — корень проекта.
"""

from __future__ import annotations

import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    # Ресурсы PyInstaller кладут в _MEIPASS; фолбэк — папка .exe для нестандартной сборки.
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    # Пользовательские данные живут рядом с .exe и переживают перезапуск приложения.
    APP_DIR = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
    BUNDLE_DIR = PROJECT_ROOT
    APP_DIR = PROJECT_ROOT

# Пользовательские директории.
DATA_DIR = APP_DIR / "data"
UPLOADS_DIR = APP_DIR / "uploads"

# Встроенная статика (desktop.html, mobile.html, style.css, app.js).
STATIC_DIR = BUNDLE_DIR / "app" / "static"