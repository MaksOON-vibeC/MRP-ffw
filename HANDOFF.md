# HANDOFF: Текущий статус проекта

- **Версия:** v1.2.2 | Ветка: `main` | Репозиторий: `MaksOON-vibeC/MRP-ffw`
- **Дата:** 2026-12-21

## Стек и инструменты
- Python 3.12 — `.venv\Scripts\python.exe` (все зависимости только в `.venv`)
- FastAPI + Uvicorn; фронтенд — Vanilla HTML/CSS/JS (без фреймворков)
- PyInstaller `--onefile --windowed`; pystray (иконка в трее Windows)
- Inno Setup 7: `"C:\Program Files\Inno Setup 7\ISCC.exe"`
- GitHub CLI: `"C:\Program Files\GitHub CLI\gh.exe"`

## Актуальное состояние функционала
- Приём скриншотов с телефона на ПК по LAN через QR-код (автоопределение IP, пинг раз в 10 с, авто-сворачивание шторки).
- Фотохостинги: Freeimage (дефолт), ImgBB, Imgur; пакетная загрузка, прямые ссылки, `meta.json` на сессию.
- Профиль игрока + кастомные теги; шаблоны «Кодов подачи»: CRUD, экспорт/импорт JSON, drag-and-drop скринов в слоты.
- Автообновление через GitHub Releases API; перезапуск .exe с флагом `--no-browser`; при занятом порту старый инстанс убивается по проверке `/api/version` + имени процесса, поднимается новый.
- Автоочистка `uploads/` по TTL с переключателем «Не удалять» (`auto_delete_disabled` в настройках, Pydantic-модель `POST /api/settings`).

## Новое в v1.2.0
- Флаг `--no-browser` в `run_desktop.py`; updater перезапускает .exe без открытия браузера.
- Настройка «Не удалять»: чекбокс в шторке, блокировка степпера TTL, отключение автоочистки.
- Визуальный предпросмотр BB-кода: парсер `renderBBCodePreview` ([b]/[i]/[u]/[s]/[color]/[size]/[font]/[center]/[url]/[img]/[quote]/[spoiler]/[list]) с экранированием и безопасными URL; режимы «BB-код»/«Предпросмотр» в отчёте и живое превью шаблона.
- Поиск по шаблонам (`#template-search`), панель действий над списком; auto-grow `#tpl-content` без прыжка скролла; анимация заезда шторки под шапку с приклеенной пилюлей.

## Новое в v1.2.2
- Сортировка шаблонов: стрелки ↑/↓ и HTML5 Drag-and-Drop (свой тип dataTransfer, не конфликтует со скринами); порядок сохраняется через `PUT /api/templates/reorder` и синхронизируется с выпадающим списком отчёта; при активном поиске сортировка заблокирована.
- Список шаблонов — карточка-окно (`#141418`, радиус 10px, max-height 230px), строки `#18181C` с подсветкой `#E11D48` при перетаскивании.
- Новый стартовый набор из 5 шаблонов Matreshka RP (норма СС, повышение, жалобы, снятие выговора) в BB-оформлении; существующий `data/templates.json` не перезаписывается.

## Шпаргалка сборки
```bat
:: Полный релиз (сборка + git push + GitHub Release):
cmd /c release.bat "Краткое описание изменений"
:: Ручная сборка .exe:
.venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --name MatreshkaHelper --add-data "app/static;app/static" run_desktop.py
:: Установщик:
"C:\Program Files\Inno Setup 7\ISCC.exe" installer.iss
```

## Правила (см. AGENT_RULES.md)
- Перед патчем прочитать `PROJECT_MAP.md` и этот файл; пути к файлам — только через `app/paths.py`.
- Версию синхронизировать: `APP_VERSION` в `app/version.py` + `MyAppVersion` в `installer.iss`.
- Проверка синтаксиса: `.venv\Scripts\python.exe -m py_compile <файл>`, `node --check <файл>`.
- Не оставлять TODO/FIXME/заглушки; запуск из исходников — `python run_desktop.py`.