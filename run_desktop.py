"""Точка входа Matreshka Helper для запуска и сборки в единый .exe (Milestone 4.2).

Логика:
1. Если порт уже занят — приложение уже запущено, просто открываем браузер и выходим.
2. Иначе запускаем Uvicorn в фоновом daemon-потоке и открываем браузер только
   после того, как порт реально начал принимать соединения (опрос до 15 секунд).
3. Создаём иконку в системном трее Windows (pystray).

В режиме PyInstaller --windowed у процесса нет консоли: sys.stdout/sys.stderr
равны None, и логгер Uvicorn падает с ошибкой 'NoneType' object has no attribute
'isatty'. Поэтому до импорта uvicorn/app.main потоки вывода перенаправляются
в лог-файл APP_DIR/crash.log, а Uvicorn запускается с log_config=None.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser


def _ensure_console_streams() -> None:
    """В windowed-режиме PyInstaller stdout/stderr равны None — перенаправляем их в лог.

    Вызывается до импорта uvicorn и app.main, иначе логгер Uvicorn падает на
    'NoneType' object has no attribute 'isatty'.
    """
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        from app.paths import APP_DIR

        log_path = APP_DIR / "crash.log"
        log_file = open(log_path, "a", encoding="utf-8")  # noqa: SIM115 — файл живёт весь процесс
        if sys.stdout is None:
            sys.stdout = log_file
        if sys.stderr is None:
            sys.stderr = log_file
    except Exception:  # noqa: BLE001 — заглушка не должна ломать запуск
        pass


_ensure_console_streams()


def is_port_busy(host: str, port: int) -> bool:
    """Проверяет, занят ли локальный порт (приложение уже запущено)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def get_running_version(port: int):
    """Спрашивает /api/version у инстанса на порту. Возвращает строку версии или None.

    v1.2.0: нужно отличать «на порту уже наш свежий инстанс» от «порт держит
    зависший старый процесс после автообновления» — иначе новый .exe молча
    выходил и пользователь видел интерфейс старого/мёртвого сервера.
    """
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/version", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str(data.get("version", "") or "")
    except Exception:  # noqa: BLE001 — любой сбой опроса трактуем как «нет ответа»
        return None


def find_pid_listening_on_port(port: int):
    """Возвращает PID процесса, слушающего TCP-порт, или None (через netstat)."""
    try:
        result = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, text=True, timeout=10,
        )
    except OSError:
        return None
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[3] == "LISTENING" and parts[1].endswith(f":{port}"):
            try:
                return int(parts[4])
            except ValueError:
                continue
    return None


def process_image_name(pid: int) -> str:
    """Имя образа процесса по PID (через tasklist), пустая строка если не найден."""
    try:
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=10,
        )
    except OSError:
        return ""
    for line in result.stdout.splitlines():
        if str(pid) in line:
            # CSV: "ImageName.exe","PID",...
            name = line.strip('"').split('","')[0]
            return name.strip('"')
    return ""


def kill_pid_tree(pid: int) -> bool:
    """Убивает процесс и всё его дерево (для PyInstaller onefile: родитель+дочерний)."""
    try:
        result = subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True, text=True, timeout=15,
        )
        return result.returncode == 0
    except OSError:
        return False


def wait_port_free(port: int, timeout: float = 10.0) -> bool:
    """Ждёт освобождения порта после убийства старого процесса."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not is_port_busy("127.0.0.1", port):
            return True
        time.sleep(0.3)
    return False


def cleanup_old_exe() -> None:
    """Тихо удаляет MatreshkaHelper.exe.old, оставшийся от прошлой автообновления."""
    try:
        from app.paths import APP_DIR

        old = APP_DIR / "MatreshkaHelper.exe.old"
        if old.exists():
            old.unlink()
    except Exception:  # noqa: BLE001 — очистка не должна мешать запуску
        pass


def open_browser(port: int) -> None:
    webbrowser.open(f"http://127.0.0.1:{port}")


def make_tray_icon_image():
    """Программно генерирует иконку трея 64×64: скруглённый квадрат #E11D48 с белой «M»."""
    from PIL import Image, ImageDraw, ImageFont

    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((2, 2, size - 3, size - 3), radius=14, fill=(225, 29, 72, 255))

    try:
        font = ImageFont.truetype("arial.ttf", 40)
    except OSError:
        font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), "M", font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    draw.text(
        ((size - text_w) / 2 - bbox[0], (size - text_h) / 2 - bbox[1]),
        "M",
        fill=(255, 255, 255, 255),
        font=font,
    )
    return img


def main() -> None:
    # Чистим остаток предыдущего автообновления (тихо, без влияния на запуск).
    cleanup_old_exe()

    from app.config import load_settings

    settings = load_settings()
    try:
        port = int(settings.get("port", 8000))
    except (TypeError, ValueError):
        port = 8000

    # Дубликаты не создаём: если сервер уже слушает порт — открываем браузер.
    # v1.2.0: но если на порту висит СТАРЫЙ инстанс (например, зависший процесс
    # после автообновления) — убиваем его и поднимаемся самим, иначе новый .exe
    # молча выходил и пользователь видел интерфейс старого/мёртвого сервера.
    if is_port_busy("127.0.0.1", port):
        from app.services.updater import _parse_version
        from app.version import APP_VERSION

        running_version = get_running_version(port)
        same_or_newer = False
        if running_version:
            try:
                same_or_newer = (
                    _parse_version(running_version) >= _parse_version(APP_VERSION)
                )
            except (ValueError, TypeError):
                same_or_newer = False
        if same_or_newer:
            print(f"[run_desktop] Порт {port} уже занят инстансом v{running_version or APP_VERSION} — открываю браузер.")
            open_browser(port)
            sys.exit(0)

        pid = find_pid_listening_on_port(port)
        image = process_image_name(pid) if pid else ""
        if not pid or "MatreshkaHelper" not in image:
            # Порт держит не наше приложение — не трогаем чужой процесс.
            print(f"[run_desktop] Порт {port} занят сторонним процессом ({image or 'неизвестен'}) — открываю браузер.")
            open_browser(port)
            sys.exit(0)

        print(
            f"[run_desktop] Порт {port} держит старый инстанс (PID {pid}, "
            f"версия: {running_version or 'нет ответа'}) — перезапускаю текущей версией."
        )
        if not kill_pid_tree(pid):
            print("[run_desktop] Не удалось завершить старый процесс — открываю браузер.")
            open_browser(port)
            sys.exit(0)
        wait_port_free(port, timeout=10.0)

    import uvicorn

    from app.main import app

    # Uvicorn блокирует поток — запускаем его в daemon-потоке.
    server_thread = threading.Thread(
        target=uvicorn.run,
        args=(app,),
        # log_config=None — не инициализировать консольные форматтеры логгера
        # (в windowed-режиме без консоли это лишний источник падения).
        kwargs={"host": "0.0.0.0", "port": port, "log_level": "warning", "log_config": None},
        daemon=True,
    )
    server_thread.start()

    # Браузер открываем только когда порт реально начал принимать соединения
    # (опрос до 15 секунд с шагом 0.3 секунды вместо слепой задержки).
    def open_when_ready() -> None:
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            if is_port_busy("127.0.0.1", port):
                open_browser(port)
                return
            time.sleep(0.3)
        print(f"[run_desktop] Сервер не поднялся на порту {port} за 15 секунд — браузер не открыт.")

    # v1.2.0: флаг --no-browser запрещает автостарт браузера. Его передаёт
    # updater.py при перезапуске нового .exe после автообновления, чтобы
    # обновление не открывало лишнюю вкладку у пользователя.
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_when_ready, daemon=True).start()

    # Иконка в системном трее (Windows). Меню: открыть браузер / выход.
    try:
        import pystray
    except ImportError:
        print("[run_desktop] pystray не установлен — запускаю без иконки в трее.")
        threading.Event().wait()
        return

    def tray_open(*_args) -> None:
        open_browser(port)

    def tray_exit(icon=None, *_args) -> None:
        icon.stop()
        os._exit(0)

    icon = pystray.Icon(
        "MatreshkaHelper",
        make_tray_icon_image(),
        "Matreshka Helper",
        menu=pystray.Menu(
            pystray.MenuItem("Открыть Matreshka Helper", tray_open),
            pystray.MenuItem("Выход", tray_exit),
        ),
    )
    # icon.run() блокирует главный поток и удерживает процесс живым.
    icon.run()


if __name__ == "__main__":
    main()