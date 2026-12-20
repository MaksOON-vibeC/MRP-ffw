"""Сетевые утилиты: определение локального IPv4 и генерация QR-кода."""

from __future__ import annotations

import base64
import io
import socket
from typing import List, Optional

import qrcode


def _is_home_or_office(ip: str) -> bool:
    """Реальный адрес домашней/офисной сети: 192.168.*.* или 10.*.*.*.

    Виртуальные подсети (VPN/Docker 172.16–172.31, loopback 127.*, link-local
    169.254.*) отсеиваются автоматически, т.к. в белый список не входят.
    """
    return ip.startswith("192.168.") or ip.startswith("10.")


def _all_ipv4_addresses() -> List[str]:
    """Список всех IPv4-адресов, привязанных к имени ПК."""
    addresses: List[str] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        for info in infos:
            ip = info[4][0]
            if ip not in addresses:
                addresses.append(ip)
    except (OSError, socket.gaierror):
        pass
    return addresses


def get_local_ip() -> str:
    """Определяет реальный локальный IPv4 адрес ПК в LAN/Wi-Fi сети.

    1. Сначала перебирает все интерфейсы и выбирает адрес домашней/офисной
       сети (192.168.* / 10.*), игнорируя VPN/Docker/loopback-адаптеры.
    2. Если такого адреса нет — старый фолбэк: UDP-сокет к 8.8.8.8 без
       отправки данных (система сама выбирает интерфейс по маршруту).
    3. При любой ошибке — 127.0.0.1.
    """
    for ip in _all_ipv4_addresses():
        if _is_home_or_office(ip):
            return ip

    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(1.0)
        # connect по UDP ничего не отправляет, но "привязывает" маршрут.
        sock.connect(("8.8.8.8", 53))
        ip: Optional[str] = sock.getsockname()[0]
        if not ip or ip.startswith("127."):
            return "127.0.0.1"
        return ip
    except OSError:
        return "127.0.0.1"
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass


def generate_qr_base64(url: str) -> str:
    """Генерирует QR-код для произвольной строки в формате data:image/png;base64,..."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="#0F0F12", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def build_mobile_url(port: int, host_ip: str = "") -> str:
    """Формирует URL мобильной страницы загрузки: http://<LOCAL_IP>:<PORT>/mobile.

    Если задан host_ip (ручной переопределение в настройках),
    используется он; иначе IP определяется автоматически.
    """
    ip = host_ip.strip() if host_ip else get_local_ip()
    return f"http://{ip}:{port}/mobile"