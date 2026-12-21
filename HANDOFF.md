# HANDOFF: Текущий статус проекта

- **Версия:** v1.2.5 | Ветка: `main` | Репозиторий: `MaksOON-vibeC/MRP-ffw`
- **Дата:** 2026-12-21

## Стек и инструменты
- Python 3.12 — `.venv\Scripts\python.exe`; FastAPI + Uvicorn; фронтенд — Vanilla HTML/CSS/JS.
- PyInstaller `--onefile --windowed` + pystray; Inno Setup 7 (`"C:\Program Files\Inno Setup 7\ISCC.exe"`); GitHub CLI (`"C:\Program Files\GitHub CLI\gh.exe"`).

## Актуальное состояние функционала
- Приём скриншотов с телефона на ПК по LAN через QR-код (автоопределение IP, пинг раз в 10 с, авто-сворачивание шторки).
- Фотохостинги: Freeimage (дефолт), ImgBB, Imgur; пакетная загрузка, прямые ссылки, `meta.json` на сессию.
- Профиль игрока + кастомные теги; шаблоны «Кодов подачи»: CRUD, экспорт/импорт JSON, drag-and-drop скринов в слоты.
- Автообновление через GitHub Releases API; перезапуск .exe с флагом `--no-browser`; при занятом порту старый инстанс убивается по проверке `/api/version` + имени процесса, поднимается новый.
- Автоочистка `uploads/` по TTL с переключателем «Не удалять» (`auto_delete_disabled` в настройках, Pydantic-модель `POST /api/settings`).

## Новое в v1.2.5
- Toggle-форматирование: повторный клик по `[b]/[i]/[u]/[s]/[center]/[quote]` (и Ctrl+B/I/U) снимает теги снаружи или внутри выделения; цвет применяется умно — старый `[color=...]` заменяется, без вложенности.
- Палитра XenForo 7×4 (27 цветов) + кнопка сброса `⌫` + поле HEX Color с кнопкой OK и Enter; при открытии палитры HEX выделенного `[color=...]` подставляется; `?v=1.2.5` у статики.

## Новое в v1.2.4
- BB-тулбар `#bb-toolbar` над полем шаблона: обёртки форматирования, размеры 10–22, список/ссылка/картинка/спойлер/[hr]; Ctrl+B/I/U; после правок — событие `input` (живое превью + auto-grow).
- Меню «{ } Теги ▾»: системные и кастомные теги профиля с подсказками при наведении (`title`).
- `[hr]` рендерится в `<hr class="bb-hr">`; псевдонимы `{my_fraction}`/`{my_rank}` в сборке отчёта и превью.

## Новое в v1.2.3
- Подсветка редактируемого шаблона (`.editing`) и индикаторы перетаскивания top/bottom.
- Мягкая миграция: нетронутый дефолтный набор из v1.0 заменяется актуальным; кастомные шаблоны не трогаются.

## Новое в v1.2.2
- Сортировка шаблонов: стрелки ↑/↓ и HTML5 DnD (`application/x-mrp-template`); порядок через `PUT /api/templates/reorder`; при активном поиске заблокирована.
- Карточка-окно списка шаблонов и стартовый набор из 5 пресетов Matreshka RP; пользовательский `data/templates.json` не перезаписывается.

## Новое в v1.2.0
- Флаг `--no-browser`; настройка «Не удалять» (блокировка автоочистки).
- Визуальный предпросмотр BB-кода: парсер `renderBBCodePreview` с экранированием и безопасными URL; режимы «BB-код»/«Предпросмотр»; поиск по шаблонам; auto-grow `#tpl-content`.

## Шпаргалка сборки
```bat
cmd /c release.bat "Краткое описание изменений"   :: полный релиз: сборка + git push + GitHub Release
```
PyInstaller: `.venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --name MatreshkaHelper --add-data "app/static;app/static" run_desktop.py`; ISCC: `"C:\Program Files\Inno Setup 7\ISCC.exe" installer.iss`

## Правила (см. AGENT_RULES.md)
- Перед патчем прочитать `PROJECT_MAP.md` и этот файл; пути — только через `app/paths.py`; версию синхронизировать в `version.py` + `installer.iss`; проверка: `py_compile` / `node --check`; без TODO/FIXME; запуск из исходников — `python run_desktop.py`.