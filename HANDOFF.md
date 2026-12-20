# HANDOFF: Текущий статус проекта

- **Версия:** v1.1.3 (следующий релиз: v1.2.0) | Ветка: `main` | Репозиторий: `MaksOON-vibeC/MRP-ffw`
- **Дата:** 2026-12-21

## Стек и инструменты
- Python 3.12 — `.venv\Scripts\python.exe` (все зависимости только в `.venv`)
- FastAPI + Uvicorn; фронтенд — Vanilla HTML/CSS/JS (без фреймворков)
- PyInstaller `--onefile --windowed`; pystray (иконка в трее Windows)
- Inno Setup 7: `"C:\Program Files\Inno Setup 7\ISCC.exe"`
- GitHub CLI: `"C:\Program Files\GitHub CLI\gh.exe"`

## Актуальное состояние функционала
- Приём скриншотов с телефона на ПК по LAN через QR-код (автоопределение IP, пинг раз в 10 с, авто-сворачивание шторки).
- Фотохостинги: Freeimage (дефолт, публичный ключ), ImgBB, Imgur; пакетная загрузка, прямые ссылки, `meta.json` на сессию.
- Профиль игрока (ник, сервер, фракция, ранг, ВК) + кастомные теги с нормализацией ключей.
- Шаблоны «Кодов подачи»: 4 пресета, CRUD, экспорт/импорт JSON; конструктор BB-кода со слотами `{text:}`/`{img:}`, drag-and-drop скриншотов.
- Редактор шаблонов: шпаргалка тегов, автодополнение `{...}` строго у каретки (стрелки, Tab/Enter).
- Автообновление через GitHub Releases API (`app/services/updater.py`; роуты `/api/version`, `/api/update/check`, `/api/update/install`); перезапуск .exe напрямую без `cmd`-обёртки.
- Автоочистка `uploads/` по TTL; установщик per-user без UAC (Inno Setup).

## Шпаргалка сборки
```bat
:: Полный релиз (сборка + git push + GitHub Release):
cmd /c release.bat "Краткое описание изменений"

:: Ручная сборка .exe:
.venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --name MatreshkaHelper --add-data "app/static;app/static" run_desktop.py
:: -> dist\MatreshkaHelper.exe

:: Установщик:
"C:\Program Files\Inno Setup 7\ISCC.exe" installer.iss
:: -> dist\MatreshkaHelper_Setup.exe
```

## Правила (см. AGENT_RULES.md)
- Перед патчем прочитать `PROJECT_MAP.md` и этот файл; пути к файлам — только через `app/paths.py`.
- Версию синхронизировать: `APP_VERSION` в `app/version.py` + `MyAppVersion` в `installer.iss`.
- Проверка синтаксиса: `.venv\Scripts\python.exe -m py_compile <файл>`, `node --check <файл>`.
- Не оставлять TODO/FIXME/заглушки; запуск из исходников — `python run_desktop.py`.