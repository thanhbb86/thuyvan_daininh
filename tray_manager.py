"""
Module: tray_manager.py
Quan ly bieu tuong khay he thong Windows (System Tray) va thong bao tu tat sau 10 giay.
Tuong thich 100% voi pywebview (khong phu thuoc Tkinter root).
"""

from __future__ import annotations

import threading
from typing import Callable, Optional

from PIL import Image, ImageDraw

from app_paths import get_install_dir, get_resource_dir

try:
    import pystray
    from pystray import MenuItem as item

    HAS_PYSTRAY = True
except ImportError:
    HAS_PYSTRAY = False


def get_tray_icon_image() -> Image.Image:
    """Lay icon thuong hieu Dai Ninh tu app_logo.png hoac app_icon.ico."""
    for base in (get_resource_dir(), get_install_dir()):
        for name in ("app_logo.png", "app_icon.ico"):
            fpath = base / name
            if fpath.is_file():
                try:
                    with Image.open(fpath) as im:
                        return im.convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
                except Exception:
                    pass
    return create_tray_icon_image()


def create_tray_icon_image() -> Image.Image:
    """Fallback: Tao icon hinh giot nuoc xanh IObit cho khay he thong."""
    size = (64, 64)
    image = Image.new("RGBA", size, color=(0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, 60, 60), fill="#229954", outline="#42DE7A", width=3)
    draw.polygon([(32, 14), (18, 38), (46, 38)], fill="#ffffff")
    draw.ellipse((18, 28, 46, 52), fill="#ffffff")
    return image


class SystemTrayManager:
    def __init__(
        self,
        on_show_window: Optional[Callable[[], None]] = None,
        on_sync_now: Optional[Callable[[], None]] = None,
        on_quit: Optional[Callable[[], None]] = None,
    ):
        self.on_show_window = on_show_window
        self.on_sync_now = on_sync_now
        self.on_quit = on_quit
        self.icon = None
        self._is_running = False
        self._dismiss_timer: Optional[threading.Timer] = None
        self._lock = threading.Lock()

    def start(self) -> None:
        if not HAS_PYSTRAY or self._is_running:
            return
        self._is_running = True

        icon_image = get_tray_icon_image()
        menu = pystray.Menu(
            item("Mở giao diện ứng dụng", self._action_show, default=True),
            pystray.Menu.SEPARATOR,
            item("Đồng bộ ngay bây giờ", self._action_sync_now),
            pystray.Menu.SEPARATOR,
            item("Thoát hoàn toàn", self._action_quit),
        )

        self.icon = pystray.Icon(
            "ThuyVanDaiNinhSync",
            icon_image,
            "Thủy Văn Đại Ninh",
            menu,
        )

        threading.Thread(target=self._run_icon, daemon=True, name="SystemTrayThread").start()

    def _run_icon(self) -> None:
        try:
            if self.icon:
                self.icon.run()
        except Exception:
            pass
        finally:
            self._is_running = False

    def notify(self, title: str, message: str, timeout: int = 10) -> None:
        """Hien thi balloon notification tren khay he thong Windows va tu tat sau timeout giay."""
        if not self.icon or not self._is_running:
            return

        with self._lock:
            if self._dismiss_timer and self._dismiss_timer.is_alive():
                try:
                    self._dismiss_timer.cancel()
                except Exception:
                    pass
                self._dismiss_timer = None

            try:
                self.icon.notify(message, title)
                if timeout and timeout > 0:
                    def _auto_dismiss():
                        try:
                            if self.icon:
                                self.icon.remove_notification()
                        except Exception:
                            pass

                    self._dismiss_timer = threading.Timer(timeout, _auto_dismiss)
                    self._dismiss_timer.daemon = True
                    self._dismiss_timer.start()
            except Exception:
                pass

    def remove_notification(self) -> None:
        """Tat thong bao khay he thong ngay lap tuc."""
        with self._lock:
            if self._dismiss_timer and self._dismiss_timer.is_alive():
                try:
                    self._dismiss_timer.cancel()
                except Exception:
                    pass
                self._dismiss_timer = None

            if self.icon:
                try:
                    self.icon.remove_notification()
                except Exception:
                    pass

    def _action_show(self, icon=None, menu_item=None) -> None:
        if self.on_show_window:
            threading.Thread(target=self.on_show_window, daemon=True).start()

    def _action_sync_now(self, icon=None, menu_item=None) -> None:
        if self.on_sync_now:
            threading.Thread(target=self.on_sync_now, daemon=True).start()

    def _action_quit(self, icon=None, menu_item=None) -> None:
        self.stop()
        if self.on_quit:
            threading.Thread(target=self.on_quit, daemon=True).start()

    def stop(self) -> None:
        self.remove_notification()
        if self.icon:
            try:
                self.icon.stop()
            except Exception:
                pass
            self.icon = None
        self._is_running = False
