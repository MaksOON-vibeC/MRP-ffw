"""Точка входа Matreshka Helper для запуска и сборки в единый .exe (Milestone 4.2).

Логика:
1. Если порт уже занят — приложение уже запущено, просто открываем браузер и выходим.
2. Иначе запускаем Uvicorn в фоновом daemon-потоке, через 1.2 секунды открываем
   браузер и создаём иконку в системном трее Windows (pystray).
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser


def is_port_busy(host: str, port: int) -> bool:
    """Проверяет, занят ли локальный порт (приложение уже запущено)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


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

    # Дубликаты не создаём: если сервер уже слушает порт — просто открываем браузер.
    if is_port_busy("127.0.0.1", port):
        print(f"[run_desktop] Порт {port} уже занят — приложение уже запущено, открываю браузер.")
        open_browser(port)
        sys.exit(0)

    import uvicorn

    from app.main import app

    # Uvicorn блокирует поток — запускаем его в daemon-потоке.
    server_thread = threading.Thread(
        target=uvicorn.run,
        args=(app,),
        kwargs={"host": "0.0.0.0", "port": port, "log_level": "warning"},
        daemon=True,
    )
    server_thread.start()

    # Браузер открываем с задержкой, пока сервер поднимается.
    def open_after_delay() -> None:
        time.sleep(1.2)
        open_browser(port)

    threading.Thread(target=open_after_delay, daemon=True).start()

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