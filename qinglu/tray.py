"""系统托盘图标（Shell_NotifyIconW）。"""
from __future__ import annotations

import logging

from .win32 import (
    NIF_ICON,
    NIF_INFO,
    NIF_MESSAGE,
    NIF_TIP,
    NIIF_INFO,
    NIM_ADD,
    NIM_DELETE,
    NIM_MODIFY,
    NOTIFYICONDATAW,
    SM_CXSMICON,
    shell32,
    user32,
)

log = logging.getLogger(__name__)


class TrayIcon:
    def __init__(self, hwnd: int, callback_message: int, uid: int, icon_idle: str, icon_rec: str, tooltip: str):
        self.hwnd = hwnd
        self.uid = uid
        self.callback_message = callback_message
        size = user32.GetSystemMetrics(SM_CXSMICON) or 16
        from .win32 import IMAGE_ICON, LR_LOADFROMFILE

        self._icon_idle = int(user32.LoadImageW(None, icon_idle, IMAGE_ICON, size, size, LR_LOADFROMFILE) or 0)
        self._icon_rec = int(user32.LoadImageW(None, icon_rec, IMAGE_ICON, size, size, LR_LOADFROMFILE) or 0)
        if not self._icon_idle:
            self._icon_idle = self._icon_rec
        if not self._icon_rec:
            self._icon_rec = self._icon_idle
        self._recording = False
        self._added = False

        data = NOTIFYICONDATAW()
        data.cbSize = self._size()
        data.hWnd = hwnd
        data.uID = uid
        data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        data.uCallbackMessage = callback_message
        data.hIcon = self._icon_idle
        data.szTip = tooltip[:127]
        self._data = data
        if shell32.Shell_NotifyIconW(NIM_ADD, self._data):
            self._added = True
        else:
            log.warning("Shell_NotifyIcon(NIM_ADD) 失败：%s", ctypes_last_error())

    @staticmethod
    def _size() -> int:
        import ctypes

        return ctypes.sizeof(NOTIFYICONDATAW)

    def _send(self, flags: int, icon: int, tooltip: str, info_title: str = "", info_text: str = "", info: bool = False) -> bool:
        if not self._added:
            return False
        data = NOTIFYICONDATAW()
        data.cbSize = self._size()
        data.hWnd = self.hwnd
        data.uID = self.uid
        data.uFlags = flags
        data.hIcon = icon
        data.szTip = tooltip[:127]
        if info:
            data.szInfoTitle = info_title[:63]
            data.szInfo = info_text[:255]
            data.dwInfoFlags = NIIF_INFO
        ok = bool(shell32.Shell_NotifyIconW(NIM_MODIFY, data))
        if ok:
            self._data = data
        return ok

    def set_state(self, recording: bool, tooltip: str) -> None:
        changed = recording != self._recording
        self._recording = recording
        icon = self._icon_rec if recording else self._icon_idle
        # 图标未变时仅更新提示文字，避免托盘闪烁
        self._send(NIF_TIP if not changed else (NIF_ICON | NIF_TIP), icon, tooltip)

    def update_tooltip(self, tooltip: str) -> None:
        self._send(NIF_TIP, self._current_icon(), tooltip)

    def _current_icon(self) -> int:
        return self._icon_rec if self._recording else self._icon_idle

    def balloon(self, title: str, text: str, tooltip: str | None = None) -> None:
        self._send(
            NIF_INFO | NIF_ICON | NIF_TIP,
            self._current_icon(),
            tooltip if tooltip is not None else self._data.szTip,
            info_title=title,
            info_text=text,
            info=True,
        )

    def remove(self) -> None:
        if self._added:
            shell32.Shell_NotifyIconW(NIM_DELETE, self._data)
            self._added = False


def ctypes_last_error() -> int:
    import ctypes

    return ctypes.get_last_error()
