"""录制悬浮窗：屏幕顶部的置顶小胶囊，提示正在录制 / 回放缓冲，并提供停止或保存按钮。

- 置顶、不抢焦点（WS_EX_NOACTIVATE），可拖动并记忆位置；
- 尝试用 SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) 让悬浮窗本身不被录进视频；
- 独立 GDI 双缓冲绘制，不依赖任何 UI 框架。
"""
from __future__ import annotations

import ctypes
import logging
import os
from ctypes import wintypes as wt

from . import win32 as w

log = logging.getLogger(__name__)

OVERLAY_CLASS = "QingLuOverlayWindow"
LOGICAL_W = 236
LOGICAL_H = 44
LOGICAL_RADIUS = 22

WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
WM_MOUSEACTIVATE = 0x0021
MA_NOACTIVATE = 3
LWA_ALPHA = 0x00000002
WDA_EXCLUDEFROMCAPTURE = 0x00000011
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOMOVE = 0x0002
IDC_SIZEALL = 32646
# 黑白极简悬浮窗：纯黑胶囊 + 纯白文字/图形
RGB_BG = w.rgb("#000000")
RGB_BTN = w.rgb("#2C2C2C")
RGB_BTN_HOVER = w.rgb("#3A3A3A")
RGB_BTN_PRESS = w.rgb("#484848")
RGB_TEXT = w.rgb("#FFFFFF")
RGB_DOT = w.rgb("#FFFFFF")
RGB_DOT_OFF = w.rgb("#484848")

_u = w.user32
_g = w.gdi32


def _declare():
    """为 win32.py 中尚未声明的函数补充原型（重复调用安全）。"""
    _u.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.DWORD, wt.BYTE, wt.DWORD]
    _u.SetLayeredWindowAttributes.restype = wt.BOOL
    _u.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
    _u.SetWindowDisplayAffinity.restype = wt.BOOL
    _u.SetWindowRgn.argtypes = [wt.HWND, wt.HANDLE, wt.BOOL]
    _u.SetWindowRgn.restype = ctypes.c_int
    _g.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
    _g.CreateRoundRectRgn.restype = wt.HANDLE


class RecordingOverlay:
    def __init__(self, scale: float, on_action=None, on_moved=None, position: tuple[int, int] | None = None, save_label: str = "保存"):
        _declare()
        self.scale = max(0.7, float(scale))
        self.on_action = on_action
        self.on_moved = on_moved
        self._save_label = save_label
        self._text = "录制中 00:00"
        self._mode = "record"  # record | replay | busy | saved | error
        self._button: str | None = None  # "stop" | "save" | None
        self._blink_on = True
        self._hover_btn = False
        self._pressed_btn = False
        self._dragging = False
        self._drag_grab: tuple[int, int] = (0, 0)
        self._tracking = False
        self._visible = False
        self._timers: set[int] = set()
        self._font_main = None
        self._font_btn = None
        self._cursor_hand = None
        self._cursor_move = None
        self._w = int(round(LOGICAL_W * self.scale))
        self._h = int(round(LOGICAL_H * self.scale))
        self.hwnd = 0
        self._proc_cb = w.WNDPROC(self._wndproc)
        self._register_class()
        self._create_window(position)

    # ---------- 创建与销毁 ----------
    def _register_class(self) -> None:
        hinst = w.kernel32.GetModuleHandleW(None)
        wc = w.WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(w.WNDCLASSEXW)
        wc.style = w.CS_HREDRAW | w.CS_VREDRAW
        wc.lpfnWndProc = self._proc_cb
        wc.hInstance = hinst
        wc.hIcon = 0
        wc.hIconSm = 0
        wc.hCursor = _u.LoadCursorW(None, ctypes.c_void_p(w.IDC_ARROW))
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = OVERLAY_CLASS
        _u.RegisterClassExW(ctypes.byref(wc))

    def _create_window(self, position: tuple[int, int] | None) -> None:
        hinst = w.kernel32.GetModuleHandleW(None)
        x, y = self._initial_position(position)
        self.hwnd = _u.CreateWindowExW(
            w.WS_EX_TOPMOST | w.WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED,
            OVERLAY_CLASS,
            "轻录悬浮窗",
            w.WS_POPUP,
            x,
            y,
            self._w,
            self._h,
            None,
            None,
            hinst,
            None,
        )
        if not self.hwnd:
            log.warning("创建悬浮窗失败：%s", ctypes.get_last_error())
            return
        _u.SetLayeredWindowAttributes(self.hwnd, 0, 238, LWA_ALPHA)
        self._apply_region()
        # 尝试把悬浮窗排除在屏幕捕获之外（Win10 2004+），失败也不影响使用
        if not os.environ.get("QINGLU_OVERLAY_CAPTURABLE"):
            try:
                ok = _u.SetWindowDisplayAffinity(self.hwnd, WDA_EXCLUDEFROMCAPTURE)
                log.info("悬浮窗排除捕获：%s", bool(ok))
            except Exception:  # noqa: BLE001
                pass
        self._font_main = _g.CreateFontW(-int(round(13 * self.scale)), 0, 0, 0, w.FW_SEMIBOLD, 0, 0, 0, 1, 0, 0, w.CLEARTYPE_QUALITY, 0, "Microsoft YaHei UI")
        self._font_btn = _g.CreateFontW(-int(round(12 * self.scale)), 0, 0, 0, w.FW_SEMIBOLD, 0, 0, 0, 1, 0, 0, w.CLEARTYPE_QUALITY, 0, "Microsoft YaHei UI")
        self._cursor_hand = _u.LoadCursorW(None, ctypes.c_void_p(w.IDC_HAND))
        self._cursor_move = _u.LoadCursorW(None, ctypes.c_void_p(IDC_SIZEALL))

    def _apply_region(self) -> None:
        rgn = _g.CreateRoundRectRgn(0, 0, self._w + 1, self._h + 1, int(round(LOGICAL_RADIUS * self.scale)), int(round(LOGICAL_RADIUS * self.scale)))
        if rgn:
            _u.SetWindowRgn(self.hwnd, rgn, True)

    def _initial_position(self, position: tuple[int, int] | None) -> tuple[int, int]:
        work_l, work_t, work_w, work_h = w.or_work_area()
        if position is not None and position[0] >= -10000 and position[1] >= -10000:
            x, y = position
            # 夹取到工作区内，避免显示器变化后悬浮窗跑到屏幕外
            if work_w > 0 and work_h > 0:
                x = max(work_l, min(x, work_l + work_w - self._w))
                y = max(work_t, min(y, work_t + work_h - self._h))
            return int(x), int(y)
        if work_w <= 0 or work_h <= 0:
            work_l, work_t, work_w, work_h = 0, 0, 1920, 1080
        x = work_l + (work_w - self._w) // 2
        y = work_t + int(round(12 * self.scale))
        return int(x), int(y)

    def destroy(self) -> None:
        if self.hwnd:
            _u.DestroyWindow(self.hwnd)
            self.hwnd = 0
        for font in (self._font_main, self._font_btn):
            if font:
                _g.DeleteObject(font)
        self._font_main = self._font_btn = None

    # ---------- 对外接口 ----------
    def set_save_label(self, label: str) -> None:
        if label != self._save_label:
            self._save_label = label
            self._invalidate()

    def set_content(self, text: str, mode: str, button: str | None) -> None:
        if (text, mode, button) == (self._text, self._mode, self._button):
            return
        self._text, self._mode, self._button = text, mode, button
        if not self._visible:
            return
        if not self._hover_btn:
            self._pressed_btn = False
        self._invalidate()

    def show(self) -> None:
        if not self.hwnd or self._visible:
            return
        self._visible = True
        _u.SetWindowPos(self.hwnd, w.HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | w.SWP_NOACTIVATE | w.SWP_SHOWWINDOW)
        _u.InvalidateRect(self.hwnd, None, False)
        for tid in (1, 2):
            _u.SetTimer(self.hwnd, tid, 500 if tid == 1 else 500, None)

    def hide(self) -> None:
        if not self.hwnd:
            return
        self._visible = False
        self._dragging = False
        for tid in (1, 2):
            _u.KillTimer(self.hwnd, tid)
        _u.ShowWindow(self.hwnd, w.SW_HIDE)

    def position(self) -> tuple[int, int]:
        rc = w.RECT()
        if self.hwnd and _u.GetWindowRect(self.hwnd, ctypes.byref(rc)):
            return int(rc.left), int(rc.top)
        return -1, -1

    @property
    def visible(self) -> bool:
        return self._visible

    # ---------- 消息处理 ----------
    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            return self._dispatch(hwnd, msg, wparam, lparam)
        except Exception:  # noqa: BLE001
            log.exception("悬浮窗消息 0x%04X 处理失败", msg)
            return _u.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _button_rect(self) -> tuple[float, float, float, float] | None:
        """按钮矩形（逻辑坐标）。"""
        if self._button == "stop":
            return (LOGICAL_W - 40, 9, 30, 26)
        if self._button == "save":
            return (LOGICAL_W - 64, 9, 54, 26)
        return None

    def _hit_button(self, cxp: int, cyp: int) -> bool:
        rect = self._button_rect()
        if rect is None:
            return False
        l, t, ww, hh = rect
        s = self.scale
        return l * s <= cxp < (l + ww) * s and t * s <= cyp < (t + hh) * s

    def _dispatch(self, hwnd, msg, wparam, lparam):
        if msg == w.WM_PAINT:
            self._on_paint(hwnd)
            return 0
        if msg == w.WM_ERASEBKGND:
            return 1
        if msg == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE
        if msg == w.WM_TIMER:
            if wparam == 1:
                self._blink_on = not self._blink_on
                if self._mode in ("record", "replay"):
                    self._invalidate()
            return 0
        if msg == w.WM_MOUSEMOVE:
            x, y = w.signed_xy(lparam)
            if self._dragging:
                pt = wt.POINT()
                _u.GetCursorPos(ctypes.byref(pt))
                _u.SetWindowPos(self.hwnd, w.HWND_TOPMOST, pt.x - self._drag_grab[0], pt.y - self._drag_grab[1], 0, 0, SWP_NOSIZE | w.SWP_NOACTIVATE)
                return 0
            if not self._tracking:
                tme = w.TRACKMOUSEEVENT()
                tme.cbSize = ctypes.sizeof(w.TRACKMOUSEEVENT)
                tme.dwFlags = w.TME_LEAVE
                tme.hwndTrack = self.hwnd
                _u.TrackMouseEvent(ctypes.byref(tme))
                self._tracking = True
            hover = self._hit_button(x, y)
            if hover != self._hover_btn:
                self._hover_btn = hover
                self._invalidate()
            return 0
        if msg == w.WM_MOUSELEAVE:
            self._tracking = False
            if self._hover_btn:
                self._hover_btn = False
                self._invalidate()
            return 0
        if msg == w.WM_LBUTTONDOWN:
            x, y = w.signed_xy(lparam)
            if self._hit_button(x, y):
                self._pressed_btn = True
                _u.SetCapture(hwnd)
            else:
                self._dragging = True
                pt = wt.POINT()
                _u.GetCursorPos(ctypes.byref(pt))
                rc = w.RECT()
                _u.GetWindowRect(hwnd, ctypes.byref(rc))
                self._drag_grab = (pt.x - rc.left, pt.y - rc.top)
                _u.SetCapture(hwnd)
            return 0
        if msg == w.WM_LBUTTONUP:
            x, y = w.signed_xy(lparam)
            was_pressed = self._pressed_btn
            was_dragging = self._dragging
            self._pressed_btn = False
            self._dragging = False
            if _u.GetCapture() == hwnd:
                _u.ReleaseCapture()
            if was_pressed and self._button and self._hit_button(x, y) and self.on_action:
                self.on_action(self._button)
            elif was_dragging and self.on_moved:
                self.on_moved(*self.position())
            self._invalidate()
            return 0
        if msg == w.WM_CAPTURECHANGED:
            self._pressed_btn = False
            self._dragging = False
            return 0
        if msg == w.WM_SETCURSOR:
            if w.loword(lparam) == w.HTCLIENT:
                if self._hover_btn:
                    _u.SetCursor(self._cursor_hand or self._cursor_move)
                    return 1
                _u.SetCursor(self._cursor_move or _u.LoadCursorW(None, ctypes.c_void_p(w.IDC_ARROW)))
                return 1
            return _u.DefWindowProcW(hwnd, msg, wparam, lparam)
        if msg == w.WM_DESTROY or msg == w.WM_NCDESTROY:
            return 0
        return _u.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _invalidate(self) -> None:
        if self.hwnd:
            _u.InvalidateRect(self.hwnd, None, False)

    # ---------- 绘制 ----------
    def _px(self, x: float, y: float, ww: float, hh: float) -> tuple[int, int, int, int]:
        s = self.scale
        return int(round(x * s)), int(round(y * s)), int(round(ww * s)), int(round(hh * s))

    def _fill_round(self, hdc, rect: tuple[float, float, float, float], radius: float, color: int) -> None:
        l, t, ww, hh = self._px(*rect)
        brush = _g.CreateSolidBrush(color)
        pen = _g.CreatePen(w.PS_SOLID, 1, color)
        old_brush = _g.SelectObject(hdc, brush)
        old_pen = _g.SelectObject(hdc, pen)
        _g.RoundRect(hdc, l, t, l + ww, t + hh, int(round(radius * 2 * self.scale)), int(round(radius * 2 * self.scale)))
        _g.SelectObject(hdc, old_brush)
        _g.SelectObject(hdc, old_pen)
        _g.DeleteObject(brush)
        _g.DeleteObject(pen)

    def _circle(self, hdc, cx: float, cy: float, r: float, color: int) -> None:
        s = self.scale
        x0, y0 = int(round((cx - r) * s)), int(round((cy - r) * s))
        x1, y1 = int(round((cx + r) * s)), int(round((cy + r) * s))
        brush = _g.CreateSolidBrush(color)
        pen = _g.CreatePen(w.PS_SOLID, 1, color)
        old_brush = _g.SelectObject(hdc, brush)
        old_pen = _g.SelectObject(hdc, pen)
        _g.Ellipse(hdc, x0, y0, x1, y1)
        _g.SelectObject(hdc, old_brush)
        _g.SelectObject(hdc, old_pen)
        _g.DeleteObject(brush)
        _g.DeleteObject(pen)

    def _draw_text(self, hdc, text: str, rect: tuple[float, float, float, float], font, color: int, align: int) -> None:
        l, t, ww, hh = self._px(*rect)
        old_font = _g.SelectObject(hdc, font)
        _g.SetBkMode(hdc, w.TRANSPARENT)
        _g.SetTextColor(hdc, color)
        rc = w.RECT(l, t, l + ww, t + hh)
        _u.DrawTextW(hdc, text, len(text), ctypes.byref(rc), align | w.DT_SINGLELINE | w.DT_VCENTER | w.DT_NOPREFIX | w.DT_END_ELLIPSIS)
        _g.SelectObject(hdc, old_font)

    def _on_paint(self, hwnd) -> None:
        ps = w.PAINTSTRUCT()
        hdc = _u.BeginPaint(hwnd, ctypes.byref(ps))
        try:
            rc = w.RECT()
            _u.GetClientRect(hwnd, ctypes.byref(rc))
            ww, hh = max(1, rc.right - rc.left), max(1, rc.bottom - rc.top)
            mem = _g.CreateCompatibleDC(hdc)
            bmp = _g.CreateCompatibleBitmap(hdc, ww, hh)
            old = _g.SelectObject(mem, bmp)
            try:
                self._paint(mem, ww, hh)
                _g.BitBlt(hdc, 0, 0, ww, hh, mem, 0, 0, w.SRCCOPY)
            finally:
                _g.SelectObject(mem, old)
                _g.DeleteObject(bmp)
                _g.DeleteDC(mem)
        finally:
            _u.EndPaint(hwnd, ctypes.byref(ps))

    def _paint(self, hdc, ww: int, hh: int) -> None:
        full = w.RECT(0, 0, ww, hh)
        brush = _g.CreateSolidBrush(RGB_BG)
        _u.FillRect(hdc, ctypes.byref(full), brush)
        _g.DeleteObject(brush)

        # 状态指示点：纯白；录制/忙碌时闪烁（熄灭为深灰）
        if self._mode in ("record", "busy"):
            dot = RGB_DOT if self._blink_on else RGB_DOT_OFF
        else:
            dot = RGB_DOT
        self._circle(hdc, 21, LOGICAL_H / 2, 5.2, dot)

        btn = self._button_rect()
        text_right = (btn[0] - 6) if btn else (LOGICAL_W - 12)
        self._draw_text(hdc, self._text, (36, 0, text_right - 36, LOGICAL_H), self._font_main, RGB_TEXT, w.DT_LEFT)

        if btn is not None and self._button:
            hovered = self._hover_btn
            pressed = hovered and self._pressed_btn
            bg = RGB_BTN_HOVER if (hovered and not pressed) else RGB_BTN
            if pressed:
                bg = RGB_BTN_PRESS
            self._fill_round(hdc, btn, 8, bg)
            if self._button == "stop":
                cx, cy = btn[0] + btn[2] / 2, btn[1] + btn[3] / 2
                self._fill_round(hdc, (cx - 5, cy - 5, 10, 10), 2.2, RGB_TEXT)
            else:
                self._draw_text(hdc, self._save_label, btn, self._font_btn, RGB_TEXT, w.DT_CENTER)
