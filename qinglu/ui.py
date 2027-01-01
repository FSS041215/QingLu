"""轻录主窗口：原生 Win32 自绘界面 + 托盘 + 全局快捷键 + 录制状态联动。

界面全部用 GDI 双缓冲绘制，仅时长/保存路径/文件名输入使用原生 EDIT 控件，
因此不需要 tkinter / Qt / Electron，常驻内存很小。
"""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import time
from ctypes import wintypes as wt
from datetime import datetime
from pathlib import Path

from .config import (
    AppConfig,
    ConfigStore,
    MAX_DURATION,
    MAX_REPLAY,
    MAX_VOLUME,
    MIN_REPLAY,
    MIN_VOLUME,
    QUALITY_ORDER,
    QUALITY_PRESETS,
    REPLAY_PRESETS,
    resource_path,
)
from .hotkeys import (
    HotkeyError,
    HotkeyManager,
    display_combo,
    format_combo,
    is_f_key,
    is_modifier_vk,
    normalize_combo,
    pressed_modifiers,
)
from .recorder import (
    Recorder,
    RecorderState,
    RecordingOptions,
    human_duration,
    human_size,
    output_dimensions,
)
from .bitmap import ZImage, dim_rect, draw_image, load_zimage
from .i18n import (
    LANG_SHORT,
    duration_label,
    get_language,
    next_language,
    quality_label,
    set_language,
    t,
)
from .naming import rename_output
from .overlay import RecordingOverlay
from .tray import TrayIcon
from .win32 import *  # noqa: F401,F403 - 集中导入 Win32 常量与函数原型

log = logging.getLogger(__name__)

CLASS_NAME = "QingLuMainWindow"
WINDOW_TITLE = "轻录 QingLu"

WM_APP_SHOW = WM_APP + 1
WM_APP_STATE = WM_APP + 2
WM_APP_TRAY = WM_APP + 3
TRAY_UID = 1
TIMER_TICK = 1

ID_HK_RECORD = 1
ID_HK_SHOW = 2
ID_HK_REPLAY = 3
# (动作, 热键 ID, 配置字段, 文案 key)
HK_ACTIONS = (
    ("record", ID_HK_RECORD, "record_hotkey", "hk_record"),
    ("replay", ID_HK_REPLAY, "replay_hotkey", "hk_replay"),
    ("show", ID_HK_SHOW, "show_hotkey", "hk_show"),
)
OPTION_KEYS = ("draw_mouse", "hide_on_start", "show_on_stop", "capture_system", "capture_mic", "show_overlay")

CMD_SHOW = 1001
CMD_TOGGLE_REC = 1002
CMD_OPEN_DIR = 1003
CMD_EXIT = 1004
CMD_REPLAY = 1005
CMD_SAVE_REPLAY = 1006

EDIT_DURATION = 101
EDIT_PATH = 102
EDIT_NAME = 103
EN_SETFOCUS = 0x0100
EN_KILLFOCUS = 0x0200
EN_CHANGE = 0x0300
WM_SETFONT = 0x0030
WM_PASTE = 0x0302
EM_SETSEL = 0x00B1
EM_SELECTALL = 0x00B1
EM_SETLIMITTEXT = 0x00C5

LOGICAL_W = 880
LOGICAL_H = 896

NULL_PEN = 8
NULL_BRUSH = 5


def _hex(text: str) -> int:
    return rgb(text)


C = {
    # 黑白极简配色：纯黑 / 纯白 + 中性灰阶层级，无彩色
    "bg": _hex("#F5F5F5"),
    "card": _hex("#FFFFFF"),
    "card_border": _hex("#E8E8E8"),
    "text": _hex("#1A1A1A"),
    "text2": _hex("#6E6E6E"),
    "text3": _hex("#868686"),
    "muted": _hex("#AEAEAE"),
    "accent": _hex("#000000"),
    "accent_hover": _hex("#1A1A1A"),
    "accent_press": _hex("#3A3A3A"),
    "accent_soft": _hex("#FFFFFF"),
    "accent_border": _hex("#000000"),
    "accent_text": _hex("#000000"),
    "dark": _hex("#1A1A1A"),
    "dark_hover": _hex("#2C2C2C"),
    "dark_press": _hex("#000000"),
    "green": _hex("#1A1A1A"),
    "soft_green": _hex("#E8E8E8"),
    "amber": _hex("#484848"),
    "soft_amber": _hex("#E5E5E5"),
    "soft_red": _hex("#E5E5E5"),
    "input_bg": _hex("#F5F5F5"),
    "input_border": _hex("#D2D2D2"),
    "input_hover": _hex("#AEAEAE"),
    "sec_bg": _hex("#F2F2F2"),
    "sec_hover": _hex("#E5E5E5"),
    "sec_press": _hex("#D2D2D2"),
    "sec_border": _hex("#D2D2D2"),
    "disabled_bg": _hex("#E5E5E5"),
    "disabled_text": _hex("#AEAEAE"),
    "check_border": _hex("#C7C7C7"),
    "tile_bg": _hex("#F7F7F7"),
    "tile_border": _hex("#E8E8E8"),
    "tile_hover": _hex("#F0F0F0"),
    "soft_line": _hex("#EDEDED"),
    "ink": _hex("#000000"),  # 黑白极简品牌标识用纯黑
    "blue": _hex("#1A1A1A"),
    "soft_blue": _hex("#E5E5E5"),
    "blue_text": _hex("#1A1A1A"),
}


def _replay_unit_label(secs: int) -> str:
    return duration_label(secs)


class MainWindow:
    def __init__(self, store: ConfigStore, recorder: Recorder):
        self.store = store
        self._cfg: AppConfig = store.get()
        set_language(self._cfg.language)
        self.recorder = recorder
        self.scale = self._compute_scale()
        self.z: dict = {}
        self.regions: list[tuple[str, tuple[int, int, int, int]]] = []

        self._fonts: dict[tuple[int, int], int] = {}
        self._edit_bg_brush = gdi32.CreateSolidBrush(C["input_bg"])
        self._edit_old: dict[int, int] = {}
        self._edit_proc = WNDPROC(self._edit_wndproc)
        self.edit_duration_hwnd = 0
        self.edit_path_hwnd = 0
        self.edit_name_hwnd = 0
        self._name_shown = False

        self.hover_id: str | None = None
        self.pressed_id: str | None = None
        self.capture_hk: str | None = None
        self.hk_live_error: str | None = None
        self.hk_notice: tuple[str, str] | None = None
        self.hotkey_errors: dict[str, str] = {}
        self._setting_edit = False
        self._dur_draft: int | None = self._cfg.duration_seconds
        self._tracking_mouse = False
        self._drag_vol: str | None = None

        self.flash: dict[str, str] | None = None
        self.latest: dict | None = None
        self._last_state = RecorderState.IDLE
        self._last_tick_sec = -1
        self._timer_on = False
        self._quitting = False
        self._hotkey_last: dict[int, float] = {}
        self.tray: TrayIcon | None = None
        # 即时回放通知：(kind, title, subtitle, 截止 monotonic 时间)
        self._replay_notice: tuple[str, str, str, float] | None = None
        self._replay_saved_seen: str | None = None
        self._save_error_seen: str | None = None
        self._overlay_flash_until = 0.0
        self.overlay: RecordingOverlay | None = None

        # 图标
        self._app_icon_path = str(resource_path("assets/app.ico"))
        self._rec_icon_path = str(resource_path("assets/rec.ico"))
        self._icon_big = load_icon(self._app_icon_path, user32.GetSystemMetrics(SM_CXICON), user32.GetSystemMetrics(SM_CYICON))
        self._icon_small = load_icon(self._app_icon_path, user32.GetSystemMetrics(SM_CXSMICON), user32.GetSystemMetrics(SM_CYSMICON))

        # 赞赏弹层
        self._donate_open = False
        self._donate_img: ZImage | None = None
        try:
            self._donate_img = load_zimage(resource_path("assets/donate.zrgb"))
        except Exception:
            log.exception("加载赞赏码图片失败")

        self.hwnd = 0
        self._register_class()
        self._create_window()
        ov_pos = (self._cfg.overlay_x, self._cfg.overlay_y) if (self._cfg.overlay_x >= 0 and self._cfg.overlay_y >= 0) else None
        self.overlay = RecordingOverlay(
            self.scale, on_action=self._on_overlay_action, on_moved=self._on_overlay_moved,
            position=ov_pos, save_label=t("overlay_save_btn"),
        )

        self.hotkeys = HotkeyManager(self.hwnd)
        self._create_edits()
        self._build_layout()
        self._position_edits()
        self._set_edit_enabled(True)

        self._scan_latest()
        self._refresh_name_edit()
        self._sync_name_edit()
        self._register_hotkeys()
        self.recorder.set_on_event(self._on_recorder_event)
        self._add_tray()

        user32.ShowWindow(self.hwnd, SW_SHOW)
        user32.UpdateWindow(self.hwnd)
        self._bring_to_front()

    # ------------------------------------------------------------------ 初始化
    def _compute_scale(self) -> float:
        dpi = 96
        try:
            dpi = int(user32.GetDpiForSystem()) or 96
        except Exception:
            pass
        scale = dpi / 96.0
        _, _, work_w, work_h = or_work_area()
        if work_h > 0 and LOGICAL_H * scale > work_h * 0.94:
            scale = work_h * 0.94 / LOGICAL_H
        if work_w > 0 and LOGICAL_W * scale > work_w * 0.94:
            scale = work_w * 0.94 / LOGICAL_W
        return max(0.7, min(scale, 3.0))

    def _register_class(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        self._wndproc_cb = WNDPROC(self._wnd_proc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = CS_HREDRAW | CS_VREDRAW | CS_DROPSHADOW
        wc.lpfnWndProc = self._wndproc_cb
        wc.hInstance = hinst
        wc.hIcon = self._icon_big or 0
        wc.hIconSm = self._icon_small or 0
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW))
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = CLASS_NAME
        atom = user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            err = ctypes.get_last_error()
            if err != 1410:  # ERROR_CLASS_ALREADY_EXISTS
                log.warning("RegisterClassExW 失败：%s", err)

    def _create_window(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        win_w = int(round(LOGICAL_W * self.scale))
        win_h = int(round(LOGICAL_H * self.scale))
        work_l, work_t, work_w, work_h = or_work_area()
        x = work_l + max(0, (work_w - win_w) // 2)
        y = work_t + max(0, (work_h - win_h) // 2)
        self.hwnd = user32.CreateWindowExW(
            WS_EX_APPWINDOW,
            CLASS_NAME,
            t("window_title"),
            WS_POPUP,
            x,
            y,
            win_w,
            win_h,
            None,
            None,
            hinst,
            None,
        )
        if not self.hwnd:
            raise RuntimeError(f"创建主窗口失败（Win32 错误码 {ctypes.get_last_error()}）")
        # Windows 11 圆角
        try:
            pref = ctypes.c_int(DWMWCP_ROUND)
            dwmapi.DwmSetWindowAttribute(self.hwnd, DWM_WINDOW_CORNER_PREFERENCE, ctypes.byref(pref), ctypes.sizeof(pref))
        except Exception:
            pass
        if self._icon_big:
            user32.SendMessageW(self.hwnd, WM_SETICON, ICON_BIG, self._icon_big)
        if self._icon_small:
            user32.SendMessageW(self.hwnd, WM_SETICON, ICON_SMALL, self._icon_small)

    def _create_edits(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        self.edit_duration_hwnd = user32.CreateWindowExW(
            0, "EDIT", "", WS_CHILD | WS_VISIBLE | ES_CENTER | ES_NUMBER | ES_AUTOHSCROLL, 0, 0, 10, 10, self.hwnd, EDIT_DURATION, hinst, None
        )
        self.edit_path_hwnd = user32.CreateWindowExW(
            0, "EDIT", "", WS_CHILD | WS_VISIBLE | ES_LEFT | ES_AUTOHSCROLL, 0, 0, 10, 10, self.hwnd, EDIT_PATH, hinst, None
        )
        # 文件名输入框：默认隐藏，仅在空闲且有最近录制文件时显示
        self.edit_name_hwnd = user32.CreateWindowExW(
            0, "EDIT", "", WS_CHILD | ES_LEFT | ES_AUTOHSCROLL, 0, 0, 10, 10, self.hwnd, EDIT_NAME, hinst, None
        )
        self._set_edit_text(self.edit_duration_hwnd, str(self._cfg.duration_seconds))
        self._set_edit_text(self.edit_path_hwnd, self._cfg.save_dir)
        font = self._font(15, FW_NORMAL)
        for hwnd in (self.edit_duration_hwnd, self.edit_path_hwnd, self.edit_name_hwnd):
            user32.SendMessageW(hwnd, WM_SETFONT, font, 1)
            if hwnd == self.edit_name_hwnd:
                user32.SendMessageW(hwnd, EM_SETLIMITTEXT, 160, 0)
            self._edit_old[hwnd] = user32.SetWindowLongPtrW(
                hwnd, GWLP_WNDPROC, ctypes.cast(self._edit_proc, ctypes.c_void_p).value
            )

    def _set_edit_text(self, hwnd: int, text: str) -> None:
        self._setting_edit = True
        try:
            set_text(hwnd, text)
        finally:
            self._setting_edit = False

    def _edit_wndproc(self, hwnd, msg, wparam, lparam):
        old = self._edit_old.get(hwnd, 0)
        try:
            if msg == WM_KEYDOWN:
                if wparam == VK_ESCAPE:
                    self._revert_edit(hwnd)
                    user32.SetFocus(self.hwnd)
                    return 0
                if wparam == VK_RETURN:
                    self._commit_edit(hwnd)
                    user32.SetFocus(self.hwnd)
                    return 0
                if wparam == 0x41 and (user32.GetKeyState(VK_CONTROL) & 0x8000):  # Ctrl+A
                    user32.SendMessageW(hwnd, EM_SETSEL, 0, -1)
                    return 0
                if wparam == VK_TAB:
                    if hwnd == self.edit_duration_hwnd:
                        other = self.edit_path_hwnd
                    elif hwnd == self.edit_path_hwnd:
                        other = self.edit_name_hwnd if self._name_shown else self.edit_duration_hwnd
                    else:
                        other = self.edit_duration_hwnd
                    self._commit_edit(hwnd)
                    user32.SetFocus(other)
                    return 0
            elif msg == WM_CHAR:
                if wparam in (VK_RETURN, VK_ESCAPE, VK_TAB):
                    return 0
                if hwnd == self.edit_duration_hwnd and not (48 <= wparam <= 57 or wparam == 8):
                    return 0
                if hwnd == self.edit_name_hwnd:
                    if (wparam < 32 and wparam != 8) or wparam == 127:
                        return 0
                    if wparam < 0x10000 and chr(wparam) in '<>:"/\\|?*':
                        return 0
            elif msg == WM_PASTE and hwnd == self.edit_duration_hwnd:
                return 0
        except Exception:
            log.exception("edit wndproc error")
        return user32.CallWindowProcW(old, hwnd, msg, wparam, lparam)

    # ------------------------------------------------------------------ 字体与测量
    def _font(self, px: int, weight: int = FW_NORMAL) -> int:
        key = (int(px), int(weight))
        handle = self._fonts.get(key)
        if handle is None:
            height = -max(8, int(round(px * self.scale)))
            handle = gdi32.CreateFontW(
                height, 0, 0, 0, weight, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, "Microsoft YaHei UI"
            )
            self._fonts[key] = handle
        return handle

    def _measure(self, text: str, px: float, weight: int = FW_NORMAL) -> float:
        hdc = user32.GetDC(None)
        try:
            old = gdi32.SelectObject(hdc, self._font(px, weight))
            size = wt.SIZE()
            gdi32.GetTextExtentPoint32W(hdc, text, len(text), ctypes.byref(size))
            gdi32.SelectObject(hdc, old)
            return size.cx / self.scale
        finally:
            user32.ReleaseDC(None, hdc)

    def px(self, x: float, y: float, w: float, h: float) -> tuple[int, int, int, int]:
        s = self.scale
        return (
            int(round(x * s)),
            int(round(y * s)),
            int(round((x + w) * s)),
            int(round((y + h) * s)),
        )

    def _logical_rect(self, phys: tuple[int, int, int, int]) -> tuple[float, float, float, float]:
        s = self.scale
        return (phys[0] / s, phys[1] / s, (phys[2] - phys[0]) / s, (phys[3] - phys[1]) / s)

    # ------------------------------------------------------------------ 布局
    def _build_layout(self) -> None:
        z: dict = {}
        regions: list[tuple[str, tuple[int, int, int, int]]] = []

        def add(rid: str, x: float, y: float, w: float, h: float) -> None:
            regions.append((rid, self.px(x, y, w, h)))

        # 标题栏
        z["logo"] = (24, 14, 28, 28)
        z["brand"] = (62, 8, 70, 28)
        z["brand_sub"] = (144, 16, 90, 20) if get_language() == "en" else (114, 16, 80, 20)
        z["title_min"] = (778, 10, 36, 34)
        z["title_close"] = (820, 10, 36, 34)
        z["lang"] = (596, 12, 76, 30)
        z["donate"] = (680, 12, 78, 30)
        add("lang", *z["lang"])
        add("donate", *z["donate"])
        add("title_min", *z["title_min"])
        add("title_close", *z["title_close"])

        # 状态卡片：状态文字 + 即时回放按钮 + 录制/保存回放按钮
        z["hero"] = (24, 60, 832, 112)
        z["hero_text"] = (72, 80, 372, 80)
        z["hero_title"] = (72, 80, 372, 36)
        z["hero_sub"] = (72, 120, 376, 44)
        z["btn_replay"] = (466, 80, 156, 58)
        z["btn"] = (640, 80, 192, 58)
        z["btn_caption"] = (616, 143, 240, 18)
        add("replay", *z["btn_replay"])
        add("record", *z["btn"])

        # 设置卡片
        sx, sy, sw = 24, 186, 832
        z["settings"] = (sx, sy, sw, 576)
        z["set_header"] = (sx + 24, sy + 18, 300, 20)
        z["set_lock_note"] = (sx + sw - 264, sy + 18, 240, 20)
        label_x = sx + 24
        label_w = 84
        ctrl_x = sx + 122
        right = sx + sw - 24

        # 行 A：录制时长
        yA = 228
        z["label_dur"] = (label_x, yA + 8, label_w, 20)
        presets = [(0, t("dur_unlimited"))] + [(s, duration_label(s)) for s in (30, 60, 180, 300, 600)]
        px_ = ctrl_x
        pills = []
        for secs, label in presets:
            pw = max(58.0, self._measure(label, 13, FW_SEMIBOLD) + 26.0)
            rect = (px_, yA + 2, pw, 32)
            pills.append((secs, rect, label))
            add(f"dur:{secs}", *rect)
            px_ += pw + 8
        z["pills"] = pills
        end_x = px_ - 8
        custom_label_x = end_x + 16
        z["dur_custom_label"] = (custom_label_x, yA + 8, 58, 20)
        field_x = custom_label_x + 58
        field = (field_x, yA + 1, 58, 34)
        z["dur_field"] = field
        z["dur_edit"] = (field_x + 10, yA + 6, 38, 24)
        z["dur_unit"] = (field_x + 58 + 6, yA + 8, 24, 20)
        z["dur_hint"] = (ctrl_x, yA + 40, right - ctrl_x, 18)

        # 行 B：画质
        yB = 286
        z["label_quality"] = (label_x, yB + 14, label_w, 20)
        tile_gap = 10
        tile_w = (right - ctrl_x - 3 * tile_gap) // 4
        tile_h = 68
        tiles = []
        native_w = user32.GetSystemMetrics(SM_CXSCREEN)
        native_h = user32.GetSystemMetrics(SM_CYSCREEN)
        for i, key in enumerate(QUALITY_ORDER):
            preset = QUALITY_PRESETS[key]
            x = ctrl_x + i * (tile_w + tile_gap)
            rect = (x, yB, tile_w, tile_h)
            out_w, out_h = output_dimensions(native_w, native_h, preset.max_width)
            spec = f"{out_w}×{out_h} · {preset.fps} fps"
            tiles.append((key, rect, quality_label(key), spec))
            add(f"q:{key}", *rect)
        z["tiles"] = tiles

        # 行 C：即时回放时长
        yC = 364
        z["label_replay"] = (label_x, yC + 8, label_w, 20)
        replay_pills = []
        px_ = ctrl_x
        for secs in REPLAY_PRESETS:
            label = _replay_unit_label(secs)
            pw = max(76.0, self._measure(label, 13, FW_SEMIBOLD) + 30.0)
            rect = (px_, yC + 2, pw, 32)
            replay_pills.append((secs, rect, label))
            add(f"rp:{secs}", *rect)
            px_ += pw + 8
        z["replay_pills"] = replay_pills
        z["replay_hint"] = (ctrl_x, yC + 40, right - ctrl_x, 18)

        # 行 D：保存位置
        yD = 424
        z["label_path"] = (label_x, yD + 11, label_w, 20)
        btn_open = (right - 68, yD + 1, 68, 34)
        btn_browse = (btn_open[0] - 8 - 66, yD + 1, 66, 34)
        path_field = (ctrl_x, yD + 1, btn_browse[0] - 8 - ctrl_x, 34)
        z["btn_browse"] = btn_browse
        z["btn_open_dir"] = btn_open
        z["path_field"] = path_field
        z["path_edit"] = (path_field[0] + 10, path_field[1] + 5, path_field[2] - 20, 24)
        z["path_hint"] = (ctrl_x, yD + 40, right - ctrl_x, 18)
        add("browse", *btn_browse)
        add("open_dir_btn", *btn_open)

        # 行 E：全局快捷键（两行：录制 / 保存回放 + 呼出窗口）
        yE1 = 488
        yE2 = 530
        z["label_hotkey"] = (label_x, yE1 + 11, label_w, 20)
        hk_rec = (ctrl_x + 64, yE1 + 1, 190, 34)
        hk_rep_label = (hk_rec[0] + hk_rec[2] + 16, yE1 + 11, 64, 20)
        hk_rep = (hk_rep_label[0] + 64 + 6, yE1 + 1, 190, 34)
        hk_show = (ctrl_x + 64, yE2 + 1, 190, 34)
        z["hk_labels"] = {
            "record": (ctrl_x, yE1 + 11, 64, 20),
            "replay": hk_rep_label,
            "show": (ctrl_x, yE2 + 11, 64, 20),
        }
        z["hk_fields"] = {"record": hk_rec, "replay": hk_rep, "show": hk_show}
        z["hk_hint"] = (ctrl_x, yE2 + 40, right - ctrl_x, 18)
        add("hk:record", *hk_rec)
        add("hk:replay", *hk_rep)
        add("hk:show", *hk_show)

        # 行 F：显示选项
        opt_defs = [
            ("draw_mouse", "opt_draw_mouse"),
            ("hide_on_start", "opt_hide_on_start"),
            ("show_on_stop", "opt_show_on_stop"),
        ]
        z["opts"] = self._build_opts(opt_defs, 596, sx + 24, add)
        # 行 G：音频与悬浮窗
        opt_defs2 = [
            ("capture_system", "opt_capture_system"),
            ("capture_mic", "opt_capture_mic"),
            ("show_overlay", "opt_show_overlay"),
        ]
        z["opts2"] = self._build_opts(opt_defs2, 638, sx + 24, add)

        # 行 H：录制音量滑块（两个音源各一条，录制中也可实时拖动）
        yV = 684
        z["label_volume"] = (label_x, yV + 8, label_w, 20)
        vol_cols = []
        gap_v = 14
        col_w = (right - ctrl_x - gap_v) / 2.0
        for i, (src, label_key) in enumerate((("sys", "vol_sys"), ("mic", "vol_mic"))):
            cx = ctrl_x + i * (col_w + gap_v)
            hit = (cx, yV, col_w, 36)
            mini_label = (cx, yV + 8, 84, 20)
            track = (cx + 88, yV + 16, col_w - 88 - 58, 8)
            pct_rect = (cx + col_w - 58, yV + 8, 58, 20)
            vol_cols.append((src, label_key, hit, mini_label, track, pct_rect))
            add(f"vol:{src}", *hit)
        z["vol_cols"] = vol_cols
        z["volume_hint"] = (ctrl_x, 720, right - ctrl_x, 18)
        z["audio_hint"] = (ctrl_x, 740, right - ctrl_x, 18)

        # 最近录制（空闲时可直接在卡片里给文件改名）
        yR = 776
        z["recent"] = (sx, yR, sw, 78)
        z["recent_label"] = (sx + 24, yR + 11, 84, 16)
        z["recent_meta_top"] = (sx + 108, yR + 11, right - (sx + 108), 16)
        yCtrl = yR + 29
        hCtrl = 34
        btn_reveal = (right - 100, yCtrl, 100, hCtrl)
        btn_play = (btn_reveal[0] - 8 - 68, yCtrl, 68, hCtrl)
        btn_name = (btn_play[0] - 10 - 92, yCtrl, 92, hCtrl)
        text_w = btn_play[0] - 16 - (sx + 24)
        z["recent_name"] = (sx + 24, yR + 27, text_w, 24)
        z["recent_meta"] = (sx + 24, yR + 52, text_w, 17)
        z["name_field"] = (sx + 24, yCtrl, btn_name[0] - 10 - (sx + 24), hCtrl)
        z["name_edit"] = (z["name_field"][0] + 10, yCtrl + 5, z["name_field"][2] - 20, hCtrl - 10)
        z["btn_name"] = btn_name
        z["btn_play"] = btn_play
        z["btn_reveal"] = btn_reveal
        add("play", *btn_play)
        add("reveal", *btn_reveal)
        add("name_field", *z["name_field"])
        add("name_ok", *btn_name)

        # 页脚
        z["footer"] = (24, 866, 832, 18)

        # 赞赏弹层（整窗遮罩 + 居中卡片）
        d_card = (238.0, 136.0, 404.0, 560.0)
        d_close_x = (592.0, 154.0, 32.0, 32.0)
        d_close_btn = (388.0, 616.0, 104.0, 36.0)
        z["donate_card"] = d_card
        z["donate_close_x"] = d_close_x
        z["donate_close_btn"] = d_close_btn
        z["donate_title"] = (238.0, 162.0, 404.0, 32.0)
        z["donate_subtitle"] = (262.0, 200.0, 356.0, 20.0)
        z["donate_tile"] = (294.0, 236.0, 292.0, 292.0)
        z["donate_qr"] = (300.0, 242.0, 280.0, 280.0)
        z["donate_caption"] = (238.0, 546.0, 404.0, 26.0)
        z["donate_hint"] = (262.0, 576.0, 356.0, 18.0)
        self._donate_regions = [
            ("donate_close", self.px(*d_close_x)),
            ("donate_close_btn", self.px(*d_close_btn)),
            ("donate_card", self.px(*d_card)),
        ]

        self.z = z
        self.regions = regions
        self._hero_phys = self.px(*z["hero"])
        self._tray_tip = ""

    def _build_opts(self, defs, y: float, start_x: float, add) -> list:
        opts = []
        cur_x = start_x
        for key, label in defs:
            text = t(label)
            tw = self._measure(text, 13, FW_NORMAL)
            box = (cur_x, y + 8, 18, 18)
            label_rect = (cur_x + 26, y + 7, tw + 4, 20)
            whole = (cur_x, y + 2, 26 + tw, 30)
            opts.append((key, box, whole, label_rect, text))
            add(f"opt:{key}", *whole)
            cur_x += 26 + tw + 26
        return opts

    def _position_edits(self) -> None:
        z = self.z
        for hwnd, key in ((self.edit_duration_hwnd, "dur_edit"), (self.edit_path_hwnd, "path_edit"), (self.edit_name_hwnd, "name_edit")):
            l, t, r, b = self.px(*z[key])
            user32.MoveWindow(hwnd, l, t, max(1, r - l), max(1, b - t), True)

    # ------------------------------------------------------------------ 绘制基础
    def _fill_round(self, hdc, rect: tuple[float, float, float, float], radius: float, fill: int, border: int | None = None, border_w: float = 1.0) -> None:
        l, t, r, b = self.px(*rect)
        brush = gdi32.CreateSolidBrush(fill)
        if border is not None:
            pen = gdi32.CreatePen(PS_SOLID, max(1, int(round(border_w * self.scale))), border)
        else:
            pen = gdi32.GetStockObject(NULL_PEN)
        old_b = gdi32.SelectObject(hdc, brush)
        old_p = gdi32.SelectObject(hdc, pen)
        rad = int(round(radius * self.scale * 2))
        gdi32.RoundRect(hdc, l, t, r, b, rad, rad)
        gdi32.SelectObject(hdc, old_b)
        gdi32.SelectObject(hdc, old_p)
        gdi32.DeleteObject(brush)
        if border is not None:
            gdi32.DeleteObject(pen)

    def _fill_rect(self, hdc, rect: tuple[float, float, float, float], color: int) -> None:
        l, t, r, b = self.px(*rect)
        rc = RECT(l, t, r, b)
        brush = gdi32.CreateSolidBrush(color)
        user32.FillRect(hdc, ctypes.byref(rc), brush)
        gdi32.DeleteObject(brush)

    def _circle(self, hdc, cx: float, cy: float, r: float, fill: int | None, border: int | None = None, border_w: float = 1.0) -> None:
        s = self.scale
        l, t = int(round((cx - r) * s)), int(round((cy - r) * s))
        rr, bb = int(round((cx + r) * s)), int(round((cy + r) * s))
        brush = gdi32.CreateSolidBrush(fill) if fill is not None else gdi32.GetStockObject(NULL_BRUSH)
        pen = gdi32.CreatePen(PS_SOLID, max(1, int(round(border_w * s))), border) if border is not None else gdi32.GetStockObject(NULL_PEN)
        old_b = gdi32.SelectObject(hdc, brush)
        old_p = gdi32.SelectObject(hdc, pen)
        gdi32.Ellipse(hdc, l, t, rr, bb)
        gdi32.SelectObject(hdc, old_b)
        gdi32.SelectObject(hdc, old_p)
        if fill is not None:
            gdi32.DeleteObject(brush)
        if border is not None:
            gdi32.DeleteObject(pen)

    def _polyline(self, hdc, pts: list[tuple[float, float]], color: int, width: float = 1.0) -> None:
        if len(pts) < 2:
            return
        s = self.scale
        arr = (wt.POINT * len(pts))()
        for i, (x, y) in enumerate(pts):
            arr[i].x = int(round(x * s))
            arr[i].y = int(round(y * s))
        pen = gdi32.CreatePen(PS_SOLID, max(1, int(round(width * s))), color)
        old = gdi32.SelectObject(hdc, pen)
        gdi32.Polyline(hdc, arr, len(pts))
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(pen)

    def _check(self, hdc, cx: float, cy: float, size: float, color: int, width: float = 2.0) -> None:
        self._polyline(
            hdc,
            [
                (cx - 0.46 * size, cy + 0.02 * size),
                (cx - 0.12 * size, cy + 0.36 * size),
                (cx + 0.50 * size, cy - 0.36 * size),
            ],
            color,
            width,
        )

    def _heart(self, hdc, cx: float, cy: float, size: float, color: int) -> None:
        """实心爱心（由心形参数方程采样成多边形，GDI 直接填充）。"""
        import math

        raw: list[tuple[float, float]] = []
        count = 56
        for i in range(count):
            t = 2.0 * math.pi * i / count
            x = 16.0 * math.sin(t) ** 3
            y = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
            raw.append((x, y))
        xs = [p[0] for p in raw]
        ys = [p[1] for p in raw]
        span = max(max(xs) - min(xs), max(ys) - min(ys))
        k = size / span
        mx = (max(xs) + min(xs)) / 2.0
        my = (max(ys) + min(ys)) / 2.0
        arr = (wt.POINT * count)()
        for i, (x, y) in enumerate(raw):
            arr[i].x = int(round((cx + (x - mx) * k) * self.scale))
            arr[i].y = int(round((cy + (y - my) * k) * self.scale))
        brush = gdi32.CreateSolidBrush(color)
        old_b = gdi32.SelectObject(hdc, brush)
        old_p = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_PEN))
        gdi32.Polygon(hdc, arr, count)
        gdi32.SelectObject(hdc, old_b)
        gdi32.SelectObject(hdc, old_p)
        gdi32.DeleteObject(brush)

    def _text_line(
        self,
        hdc,
        text: str,
        rect: tuple[float, float, float, float],
        px: float,
        weight: int,
        color: int,
        align: int = DT_LEFT,
        ellipsis: bool = True,
        path_ellipsis: bool = False,
    ) -> None:
        l, t, r, b = self.px(*rect)
        rc = RECT(l, t, r, b)
        old = gdi32.SelectObject(hdc, self._font(px, weight))
        gdi32.SetTextColor(hdc, color)
        gdi32.SetBkMode(hdc, TRANSPARENT)
        flags = DT_SINGLELINE | DT_VCENTER | DT_NOPREFIX | align
        if path_ellipsis:
            flags |= DT_PATH_ELLIPSIS
        elif ellipsis:
            flags |= DT_END_ELLIPSIS
        user32.DrawTextW(hdc, text, -1, ctypes.byref(rc), flags)
        gdi32.SelectObject(hdc, old)

    def _text_block(self, hdc, text: str, rect: tuple[float, float, float, float], px: float, weight: int, color: int) -> None:
        l, t, r, b = self.px(*rect)
        rc = RECT(l, t, r, b)
        old = gdi32.SelectObject(hdc, self._font(px, weight))
        gdi32.SetTextColor(hdc, color)
        gdi32.SetBkMode(hdc, TRANSPARENT)
        user32.DrawTextW(hdc, text, -1, ctypes.byref(rc), DT_LEFT | DT_WORDBREAK | DT_NOPREFIX | DT_EDITCONTROL)
        gdi32.SelectObject(hdc, old)

    def _card(self, hdc, rect: tuple[float, float, float, float], radius: float = 16.0) -> None:
        self._fill_round(hdc, rect, radius, C["card"], C["card_border"], 1.0)

    def _draw_secondary(self, hdc, rid: str, rect: tuple[float, float, float, float], label: str, enabled: bool, px: float = 13.0) -> None:
        hovered = enabled and self.hover_id == rid and self.capture_hk is None
        pressed = hovered and self.pressed_id == rid
        if not enabled:
            bg, border, fg = C["sec_bg"], C["sec_border"], C["muted"]
        elif pressed:
            bg, border, fg = C["sec_press"], C["sec_border"], C["text"]
        elif hovered:
            bg, border, fg = C["sec_hover"], C["input_hover"], C["text"]
        else:
            bg, border, fg = C["sec_bg"], C["sec_border"], C["text"]
        self._fill_round(hdc, rect, 9, bg, border, 1.0)
        self._text_line(hdc, label, rect, px, FW_SEMIBOLD, fg, DT_CENTER)

    # ------------------------------------------------------------------ 界面绘制
    def _paint(self, hdc, width: int, height: int) -> None:
        rc = RECT(0, 0, width, height)
        brush = gdi32.CreateSolidBrush(C["bg"])
        user32.FillRect(hdc, ctypes.byref(rc), brush)
        gdi32.DeleteObject(brush)
        snap = self.recorder.snapshot()
        self._paint_title(hdc)
        self._paint_hero(hdc, snap)
        self._paint_settings(hdc, snap)
        self._paint_recent(hdc)
        self._paint_footer(hdc)
        if self._donate_open:
            self._paint_donate(hdc, width, height)

    def _paint_title(self, hdc) -> None:
        z = self.z
        # Logo：与 app.ico 一致的黑白极简标识（纯黑底 + 白色圆环与圆点）
        self._fill_round(hdc, z["logo"], 9, C["ink"])
        cx, cy = 24 + 14, 14 + 14
        self._circle(hdc, cx, cy, 7.3, None, C["card"], 1.8)
        self._circle(hdc, cx, cy, 4.2, C["card"])
        self._text_line(hdc, t("brand"), z["brand"], 20, FW_BOLD, C["text"], DT_LEFT, ellipsis=False)
        self._text_line(hdc, t("brand_sub"), z["brand_sub"], 12, FW_NORMAL, C["text3"], DT_LEFT, ellipsis=False)

        # 语言切换按钮（简体 -> EN -> 繁體）
        lrect = z["lang"]
        l_hovered = self.hover_id == "lang" and self.capture_hk is None and not self._donate_open
        l_pressed = l_hovered and self.pressed_id == "lang"
        if l_pressed:
            l_bg, l_border, l_fg = C["accent_press"], C["accent_press"], C["card"]
        elif l_hovered:
            l_bg, l_border, l_fg = C["accent"], C["accent"], C["card"]
        else:
            l_bg, l_border, l_fg = C["card"], C["card_border"], C["text"]
        self._fill_round(hdc, lrect, 15, l_bg, l_border, 1.0)
        self._text_line(hdc, LANG_SHORT[get_language()], lrect, 12, FW_SEMIBOLD, l_fg, DT_CENTER, ellipsis=False)

        # 赞赏按钮（标题栏右侧，胶囊形）
        drect = z["donate"]
        d_hovered = self.hover_id == "donate" and self.capture_hk is None and not self._donate_open
        d_pressed = d_hovered and self.pressed_id == "donate"
        if d_pressed:
            d_bg, d_border, d_fg = C["accent_press"], C["accent_press"], C["card"]
        elif d_hovered:
            d_bg, d_border, d_fg = C["accent"], C["accent"], C["card"]
        else:
            d_bg, d_border, d_fg = C["card"], C["card_border"], C["text"]
        self._fill_round(hdc, drect, 15, d_bg, d_border, 1.0)
        d_label = t("donate_btn")
        d_tw = self._measure(d_label, 13, FW_SEMIBOLD)
        d_icon = 11.0
        d_gap = 5.0
        d_total = d_icon + d_gap + d_tw
        d_start = drect[0] + (drect[2] - d_total) / 2
        d_mid_y = drect[1] + drect[3] / 2
        self._heart(hdc, d_start + d_icon / 2, d_mid_y + 0.3, d_icon, d_fg)
        self._text_line(hdc, d_label, (d_start + d_icon + d_gap, drect[1], d_tw + 8, drect[3]), 13, FW_SEMIBOLD, d_fg, DT_LEFT, ellipsis=False)

        # 标题栏按钮
        for rid, rect, is_close in (("title_min", z["title_min"], False), ("title_close", z["title_close"], True)):
            hovered = self.hover_id == rid and self.capture_hk is None
            pressed = hovered and self.pressed_id == rid
            if hovered:
                bg = C["accent_hover"] if is_close else C["sec_hover"]
                self._fill_round(hdc, rect, 8, C["dark_press"] if (is_close and pressed) else bg)
            glyph = C["card"] if (hovered and is_close) else C["text2"]
            cx, cy = rect[0] + rect[2] / 2, rect[1] + rect[3] / 2
            if is_close:
                self._polyline(hdc, [(cx - 4.5, cy - 4.5), (cx + 4.5, cy + 4.5)], glyph, 1.7)
                self._polyline(hdc, [(cx + 4.5, cy - 4.5), (cx - 4.5, cy + 4.5)], glyph, 1.7)
            else:
                self._polyline(hdc, [(cx - 5, cy), (cx + 5, cy)], glyph, 1.7)

    def _status_model(self, snap) -> tuple[int, int, str, str, bool]:
        if snap.state == RecorderState.STARTING:
            if snap.mode == "replay":
                sub = t("status_start_replay_auto") if self._cfg.hide_on_start else t("status_start_replay")
                return C["blue"], C["soft_blue"], t("title_start_replay"), sub, False
            sub = t("status_start_record_auto") if self._cfg.hide_on_start else t("status_start_record")
            return C["amber"], C["soft_amber"], t("title_start_record"), sub, False
        if snap.state == RecorderState.RECORDING:
            if snap.mode == "replay":
                if snap.saving:
                    return C["amber"], C["soft_amber"], t("title_saving_replay"), t("status_saving_replay", label=self._replay_label(snap.replay_seconds)), False
                notice = self._replay_notice
                if notice and time.monotonic() < notice[3]:
                    kind, title, sub = notice[0], notice[1], notice[2]
                    if kind == "ok":
                        return C["green"], C["soft_green"], title, sub, False
                    return C["accent"], C["soft_red"], title, sub, True
                sub = t(
                    "status_replay_running",
                    label=self._replay_label(snap.replay_seconds),
                    key=display_combo(self._cfg.replay_hotkey),
                    save=t("btn_save_replay"),
                )
                return C["blue"], C["soft_blue"], t("title_replay_running", elapsed=human_duration(snap.elapsed)), sub, False
            quality = quality_label(self._cfg.quality)
            if snap.limit_seconds > 0:
                remaining = max(0.0, snap.limit_seconds - snap.elapsed)
                sub = t("status_record_remaining", remaining=human_duration(remaining), quality=quality)
            else:
                sub = t("status_record_unlimited", quality=quality)
            return C["accent"], C["soft_red"], t("title_recording", elapsed=human_duration(snap.elapsed)), sub, False
        if snap.state == RecorderState.STOPPING:
            if snap.mode == "replay":
                return C["amber"], C["soft_amber"], t("title_stopping_replay"), t("status_stopping_replay"), False
            return C["amber"], C["soft_amber"], t("title_stopping_record"), t("status_stopping_record"), False
        if self.flash:
            if self.flash.get("kind") == "ok":
                return C["green"], C["soft_green"], self.flash["title"], self.flash["subtitle"], False
            return C["accent"], C["soft_red"], self.flash["title"], self.flash["subtitle"], True
        if "record" in self.hotkey_errors:
            return C["amber"], C["soft_amber"], t("title_ready"), t("status_ready_no_hk"), False
        sub = t("status_ready", key=display_combo(self._cfg.record_hotkey))
        return C["green"], C["soft_green"], t("title_ready"), sub, False

    def _paint_hero(self, hdc, snap) -> None:
        z = self.z
        self._card(hdc, z["hero"])
        dot, halo, title, subtitle, is_error = self._status_model(snap)
        # 状态圆点 + 光晕
        cx, cy = 72 - 22, 60 + 36
        self._circle(hdc, cx, cy, 10, halo)
        self._circle(hdc, cx, cy, 5.5, dot)
        self._text_line(hdc, title, z["hero_title"], 25, FW_BOLD, C["text"], DT_LEFT, ellipsis=False)
        self._text_block(hdc, subtitle, z["hero_sub"], 13, FW_NORMAL, C["accent_text"] if is_error else C["text2"])

        idle = snap.state == RecorderState.IDLE
        replay_mode = snap.mode == "replay" and not idle
        # 次按钮：即时回放 / 结束回放
        if idle:
            self._action_button(hdc, "replay", z["btn_replay"], t("btn_instant_replay"), "replay", "soft", True)
        elif replay_mode:
            can_end = snap.state in (RecorderState.STARTING, RecorderState.RECORDING) and not snap.saving
            self._action_button(hdc, "replay", z["btn_replay"], t("btn_end_replay"), "stop", "soft", can_end)
        else:
            self._action_button(hdc, "replay", z["btn_replay"], t("btn_instant_replay"), "replay", "disabled", False)

        # 主按钮
        if idle:
            self._action_button(hdc, "record", z["btn"], t("btn_start_record"), "record", "accent", True)
        elif replay_mode:
            if snap.state == RecorderState.RECORDING and not snap.saving:
                self._action_button(hdc, "record", z["btn"], t("btn_save_replay"), "save", "accent", True)
            elif snap.state == RecorderState.STARTING:
                self._action_button(hdc, "record", z["btn"], t("btn_buffering"), None, "disabled", False)
            else:
                self._action_button(hdc, "record", z["btn"], t("btn_saving"), None, "disabled", False)
        elif snap.state == RecorderState.STARTING:
            self._action_button(hdc, "record", z["btn"], t("btn_cancel_start"), "stop", "dark", True)
        elif snap.state == RecorderState.RECORDING:
            self._action_button(hdc, "record", z["btn"], t("btn_stop_record"), "stop", "dark", True)
        else:
            self._action_button(hdc, "record", z["btn"], t("btn_saving"), None, "disabled", False)

        # 按钮下方快捷键提示
        if replay_mode:
            if snap.state == RecorderState.STARTING:
                cap, cap_color = t("cap_replay_buffering"), C["text3"]
            else:
                cap, cap_color = t("cap_save_replay", key=display_combo(self._cfg.replay_hotkey)), C["text3"]
        elif self.capture_hk == "record":
            cap, cap_color = t("cap_capture_record"), C["accent_text"]
        elif self.capture_hk == "replay":
            cap, cap_color = t("cap_capture_replay"), C["accent_text"]
        elif "record" in self.hotkey_errors:
            cap, cap_color = t("cap_hk_record_error"), C["accent_text"]
        elif "replay" in self.hotkey_errors:
            cap, cap_color = t("cap_hk_replay_error"), C["accent_text"]
        else:
            cap, cap_color = t("cap_hk_record", key=display_combo(self._cfg.record_hotkey)), C["text3"]
        self._text_line(hdc, cap, z["btn_caption"], 12, FW_NORMAL, cap_color, DT_CENTER)

    def _action_button(self, hdc, rid, rect, label, icon, style, enabled, px=16.0) -> None:
        hovered = enabled and self.hover_id == rid and self.pressed_id != rid and self.capture_hk is None
        pressed = enabled and self.hover_id == rid and self.pressed_id == rid and self.capture_hk is None
        if not enabled or style == "disabled":
            bg, fg = C["disabled_bg"], C["disabled_text"]
        elif style == "accent":
            bg = C["accent_press"] if pressed else (C["accent_hover"] if hovered else C["accent"])
            fg = C["card"]
        elif style == "dark":
            bg = C["dark_press"] if pressed else (C["dark_hover"] if hovered else C["dark"])
            fg = C["card"]
        else:
            bg = C["sec_press"] if pressed else (C["sec_hover"] if hovered else C["sec_bg"])
            fg = C["text"]
        self._fill_round(hdc, rect, 14, bg)
        bx, by, bw, bh = rect
        tw = self._measure(label, px, FW_SEMIBOLD)
        if icon:
            icon_w, gap = 12.0, 8.0
            total = icon_w + gap + tw
            start = bx + max(10.0, (bw - total) / 2)
            self._draw_icon(hdc, icon, start + icon_w / 2, by + bh / 2, fg)
            self._text_line(hdc, label, (start + icon_w + gap, by, tw + 8, bh), px, FW_SEMIBOLD, fg, DT_LEFT, ellipsis=False)
        else:
            self._text_line(hdc, label, (bx, by, bw, bh), px, FW_SEMIBOLD, fg, DT_CENTER, ellipsis=False)

    def _draw_icon(self, hdc, kind: str, cx: float, cy: float, color: int) -> None:
        if kind == "record":
            self._circle(hdc, cx, cy, 4.8, color)
        elif kind == "stop":
            self._fill_round(hdc, (cx - 5.5, cy - 5.5, 11, 11), 2.4, color)
        elif kind == "replay":
            self._polyline(hdc, [(cx - 4, cy - 6), (cx - 4, cy + 6), (cx + 6, cy), (cx - 4, cy - 6)], color, 1.7)
        elif kind == "save":
            self._polyline(hdc, [(cx, cy - 7), (cx, cy + 2)], color, 1.8)
            self._polyline(hdc, [(cx - 4.5, cy - 2), (cx, cy + 2.5), (cx + 4.5, cy - 2)], color, 1.8)
            self._polyline(hdc, [(cx - 7, cy + 6.5), (cx + 7, cy + 6.5)], color, 1.8)

    def _hk_hint(self) -> tuple[str, str]:
        if self.capture_hk:
            if self.hk_live_error:
                return "error", self.hk_live_error
            return "accent", t("hk_hint_capture")
        if self.hk_notice:
            return self.hk_notice
        for action, _, _, label in HK_ACTIONS:
            if action in self.hotkey_errors:
                return "error", t("hk_error_invalid", label=t(label), detail=self.hotkey_errors[action])
        return "muted", t("hk_hint_default")

    def _paint_pill(self, hdc, rid: str, rect, label: str, selected: bool, locked: bool) -> None:
        hovered = not locked and self.hover_id == rid and self.capture_hk is None
        pressed = hovered and self.pressed_id == rid
        if locked:
            bg, border, fg, weight = (C["sec_hover"], C["input_hover"], C["text2"], FW_SEMIBOLD) if selected else (C["tile_bg"], C["soft_line"], C["muted"], FW_NORMAL)
        elif selected:
            bg, border, fg, weight = C["accent_soft"], C["accent"], C["accent_text"], FW_SEMIBOLD
        elif pressed:
            bg, border, fg, weight = C["sec_press"], C["input_hover"], C["text"], FW_NORMAL
        elif hovered:
            bg, border, fg, weight = C["tile_hover"], C["input_hover"], C["text"], FW_NORMAL
        else:
            bg, border, fg, weight = C["input_bg"], C["soft_line"], C["text2"], FW_NORMAL
        self._fill_round(hdc, rect, 16, bg, border, 1.0)
        self._text_line(hdc, label, rect, 13, weight, fg, DT_CENTER)

    def _paint_volume_slider(self, hdc, src: str, label: str, hit, label_rect, track, pct_rect, val: int, channel_on: bool) -> None:
        rid = f"vol:{src}"
        hovered = self.hover_id == rid and self.capture_hk is None
        pressed = self.pressed_id == rid
        x, y, w, h = track
        fill_col = C["accent"] if channel_on else C["muted"]
        ratio = max(MIN_VOLUME, min(MAX_VOLUME, val)) / float(MAX_VOLUME)
        self._fill_round(hdc, track, h / 2.0, C["input_bg"], C["input_hover"] if hovered else C["input_border"], 1.0)
        if ratio > 0:
            fill_w = max(float(h), w * ratio)
            self._fill_round(hdc, (x, y, min(w, fill_w), h), h / 2.0, fill_col)
        cx, cy = x + w * ratio, y + h / 2.0
        self._circle(hdc, cx, cy, 7.5 if (hovered or pressed) else 7.0, C["accent"] if pressed else C["card"], fill_col, 2.0)
        self._text_line(hdc, label, label_rect, 13, FW_NORMAL, C["text"], ellipsis=False)
        self._text_line(hdc, f"{val}%", pct_rect, 13, FW_SEMIBOLD, C["text"], DT_RIGHT, ellipsis=False)

    def _paint_settings(self, hdc, snap) -> None:
        z = self.z
        locked = snap.state != RecorderState.IDLE
        self._card(hdc, z["settings"])
        self._text_line(hdc, t("sec_settings"), z["set_header"], 15, FW_SEMIBOLD, C["text"], DT_LEFT, ellipsis=False)
        if locked:
            note = t("lock_replay") if snap.mode == "replay" else t("lock_record")
            self._text_line(hdc, note, z["set_lock_note"], 12, FW_NORMAL, C["amber"], DT_RIGHT)

        # ---- 行 A：录制时长
        self._text_line(hdc, t("label_duration"), z["label_dur"], 14, FW_SEMIBOLD, C["muted"] if locked else C["text"])
        eff_dur = self._dur_draft if self._dur_draft is not None else self._cfg.duration_seconds
        for secs, rect, label in z["pills"]:
            self._paint_pill(hdc, f"dur:{secs}", rect, label, secs == eff_dur, locked)

        # 自定义时长输入框（父窗口画底，原生 EDIT 覆盖内区）
        focus = user32.GetFocus()
        dur_focus = focus == self.edit_duration_hwnd and not locked
        self._fill_round(hdc, z["dur_field"], 9, C["input_bg"], C["accent"] if dur_focus else C["input_border"], 1.6 if dur_focus else 1.0)
        self._text_line(hdc, t("dur_custom"), z["dur_custom_label"], 13, FW_NORMAL, C["muted"] if locked else C["text2"])
        self._text_line(hdc, t("dur_unit"), z["dur_unit"], 13, FW_NORMAL, C["muted"] if locked else C["text2"])
        self._text_line(hdc, t("dur_hint"), z["dur_hint"], 12, FW_NORMAL, C["text3"])

        # ---- 行 B：画质
        self._text_line(hdc, t("label_quality"), z["label_quality"], 14, FW_SEMIBOLD, C["muted"] if locked else C["text"])
        for key, rect, title, spec in z["tiles"]:
            rid = f"q:{key}"
            selected = key == self._cfg.quality
            hovered = not locked and self.hover_id == rid and self.capture_hk is None
            pressed = hovered and self.pressed_id == rid
            if locked:
                bg, border, bw = (C["sec_hover"], C["input_hover"], 1.4) if selected else (C["tile_bg"], C["soft_line"], 1.0)
            elif selected:
                bg, border, bw = C["accent_soft"], C["accent"], 1.6
            elif pressed:
                bg, border, bw = C["sec_press"], C["input_hover"], 1.0
            elif hovered:
                bg, border, bw = C["tile_hover"], C["input_hover"], 1.0
            else:
                bg, border, bw = C["tile_bg"], C["tile_border"], 1.0
            self._fill_round(hdc, rect, 12, bg, border, bw)
            x, y, tw, th = rect
            if locked:
                title_color, spec_color = C["text2"] if selected else C["text3"], C["text3"]
            else:
                title_color, spec_color = C["text"], C["text2"]
            self._text_line(hdc, title, (x + 14, y + 10, tw - 48, 22), 15, FW_SEMIBOLD, title_color, ellipsis=False)
            self._text_line(hdc, spec, (x + 14, y + 38, tw - 24, 18), 12, FW_NORMAL, spec_color, ellipsis=False)
            ccx, ccy, cr = x + tw - 21, y + 21, 7.0
            if selected:
                fill = C["muted"] if locked else C["accent"]
                self._circle(hdc, ccx, ccy, cr, fill)
                self._check(hdc, ccx, ccy, 7.2, C["card"], 1.9)
            else:
                self._circle(hdc, ccx, ccy, cr, bg, C["soft_line"] if locked else C["check_border"], 1.5)

        # ---- 行 C：即时回放时长
        self._text_line(hdc, t("label_replay"), z["label_replay"], 14, FW_SEMIBOLD, C["muted"] if locked else C["text"])
        for secs, rect, label in z["replay_pills"]:
            self._paint_pill(hdc, f"rp:{secs}", rect, label, secs == self._cfg.replay_seconds, locked)
        hint = t("replay_hint", label=self._replay_label(self._cfg.replay_seconds), save=t("btn_save_replay"))
        self._text_line(hdc, hint, z["replay_hint"], 12, FW_NORMAL, C["text3"])

        # ---- 行 D：保存位置
        self._text_line(hdc, t("label_path"), z["label_path"], 14, FW_SEMIBOLD, C["muted"] if locked else C["text"])
        focus = user32.GetFocus()
        path_focus = focus == self.edit_path_hwnd and not locked
        self._fill_round(hdc, z["path_field"], 9, C["input_bg"], C["accent"] if path_focus else C["input_border"], 1.6 if path_focus else 1.0)
        self._text_line(hdc, t("path_hint"), z["path_hint"], 12, FW_NORMAL, C["text3"])
        self._draw_secondary(hdc, "browse", z["btn_browse"], t("btn_browse"), not locked)
        self._draw_secondary(hdc, "open_dir_btn", z["btn_open_dir"], t("btn_open"), True)

        # ---- 行 E：全局快捷键（两行）
        hk_locked_color = C["muted"] if locked else C["text2"]
        self._text_line(hdc, t("label_hotkey"), z["label_hotkey"], 14, FW_SEMIBOLD, C["muted"] if locked else C["text"])
        for action, hid, attr, label in HK_ACTIONS:
            self._text_line(hdc, t(label), z["hk_labels"][action], 13, FW_NORMAL, hk_locked_color)
            rect = z["hk_fields"][action]
            capturing = self.capture_hk == action
            rid = f"hk:{action}"
            hovered = (not locked) and (not self.capture_hk) and self.hover_id == rid
            pressed = hovered and self.pressed_id == rid
            if capturing:
                bg, border, bw = C["accent_soft"], C["accent"], 1.6
            elif locked:
                bg, border, bw = C["input_bg"], C["soft_line"], 1.0
            elif pressed:
                bg, border, bw = C["sec_press"], C["input_hover"], 1.0
            elif hovered:
                bg, border, bw = C["sec_hover"], C["input_hover"], 1.0
            else:
                bg, border, bw = C["input_bg"], C["input_border"], 1.0
            self._fill_round(hdc, rect, 9, bg, border, bw)
            if capturing:
                text, color = t("hk_capturing"), C["accent_text"]
            else:
                combo = getattr(self._cfg, attr)
                text = display_combo(combo)
                if self._measure(text, 13, FW_SEMIBOLD) > rect[2] - 18:
                    text = normalize_combo(combo)
                color = C["muted"] if locked else (C["accent_text"] if action in self.hotkey_errors else C["text"])
            self._text_line(hdc, text, (rect[0] + 8, rect[1], rect[2] - 16, rect[3]), 13, FW_SEMIBOLD, color, DT_CENTER)

        kind, hint = self._hk_hint()
        hint_color = {"muted": C["text3"], "accent": C["accent"], "error": C["accent_text"], "ok": C["green"]}.get(kind, C["text3"])
        self._text_line(hdc, hint, z["hk_hint"], 12, FW_SEMIBOLD if kind in ("error", "ok") else FW_NORMAL, hint_color)

        # ---- 行 F / G：选项
        for group in (z["opts"], z["opts2"]):
            for key, box, whole, label_rect, label in group:
                rid = f"opt:{key}"
                checked = bool(getattr(self._cfg, key))
                hovered = not locked and self.hover_id == rid and self.capture_hk is None
                if locked:
                    box_bg = C["muted"] if checked else C["tile_bg"]
                    box_border = C["muted"] if checked else C["soft_line"]
                    label_color = C["text3"]
                else:
                    box_bg = C["accent"] if checked else C["input_bg"]
                    box_border = C["accent"] if checked else (C["accent"] if hovered else C["check_border"])
                    label_color = C["text"]
                self._fill_round(hdc, box, 5, box_bg, box_border, 1.3)
                if checked:
                    self._check(hdc, box[0] + 9, box[1] + 9, 8.6, C["card"], 2.0)
                self._text_line(hdc, label, label_rect, 13, FW_NORMAL, label_color, ellipsis=False)

        # ---- 行 H：录制音量（两路独立，录制中实时可调）
        self._text_line(hdc, t("label_volume"), z["label_volume"], 14, FW_SEMIBOLD, C["text"])
        for src, label_key, hit, label_rect, track, pct_rect in z["vol_cols"]:
            val = self._cfg.system_volume if src == "sys" else self._cfg.mic_volume
            channel_on = bool(self._cfg.capture_system if src == "sys" else self._cfg.capture_mic)
            self._paint_volume_slider(hdc, src, t(label_key), hit, label_rect, track, pct_rect, val, channel_on)
        self._text_line(hdc, t("volume_hint"), z["volume_hint"], 12, FW_NORMAL, C["text3"])
        self._text_line(hdc, t("audio_hint"), z["audio_hint"], 12, FW_NORMAL, C["text3"])

    def _paint_recent(self, hdc) -> None:
        z = self.z
        self._card(hdc, z["recent"])
        self._text_line(hdc, t("recent_label"), z["recent_label"], 12, FW_NORMAL, C["text3"], ellipsis=False)
        has_file = bool(self.latest and Path(self.latest["path"]).exists())
        meta = ""
        if has_file:
            mtime = datetime.fromtimestamp(self.latest["mtime"]).strftime("%Y-%m-%d %H:%M")
            meta = f"{mtime} · {human_size(self.latest['size'])}"
            if self.latest.get("elapsed"):
                meta += " · " + t("meta_duration", d=human_duration(self.latest["elapsed"]))
        if has_file and self._name_shown:
            # 可改名状态：文件名由原生 EDIT 显示，这里画输入框底与「保存名称」按钮
            self._text_line(hdc, meta, z["recent_meta_top"], 12, FW_NORMAL, C["text3"])
            focus = user32.GetFocus()
            active = focus == self.edit_name_hwnd
            self._fill_round(hdc, z["name_field"], 9, C["input_bg"], C["accent"] if active else C["input_border"], 1.6 if active else 1.0)
            self._draw_secondary(hdc, "name_ok", z["btn_name"], t("btn_save_name"), True)
        elif has_file:
            path = Path(self.latest["path"])
            self._text_line(hdc, path.name, z["recent_name"], 15, FW_SEMIBOLD, C["text"], DT_LEFT, path_ellipsis=True)
            self._text_line(hdc, meta, z["recent_meta"], 12, FW_NORMAL, C["text3"])
        else:
            self._text_line(hdc, t("recent_empty_title"), z["recent_name"], 15, FW_NORMAL, C["text3"], ellipsis=False)
            self._text_line(hdc, t("recent_empty_meta"), z["recent_meta"], 12, FW_NORMAL, C["text3"])
        self._draw_secondary(hdc, "play", z["btn_play"], t("btn_play"), has_file)
        self._draw_secondary(hdc, "reveal", z["btn_reveal"], t("btn_reveal"), has_file)

    def _paint_donate(self, hdc, width: int, height: int) -> None:
        z = self.z
        dim_rect(hdc, 0, 0, width, height, 104)
        card = z["donate_card"]
        self._fill_round(hdc, card, 22, C["card"], C["card_border"], 1.0)
        self._text_line(hdc, t("donate_title"), z["donate_title"], 22, FW_BOLD, C["text"], DT_CENTER, ellipsis=False)
        self._text_line(hdc, t("donate_subtitle"), z["donate_subtitle"], 13, FW_NORMAL, C["text2"], DT_CENTER, ellipsis=False)
        self._fill_round(hdc, z["donate_tile"], 18, C["card"], C["card_border"], 1.0)
        if self._donate_img is not None:
            qr = z["donate_qr"]
            l, top, r, b = self.px(*qr)
            draw_image(hdc, self._donate_img, l, top, r - l, b - top)
        else:
            self._text_line(hdc, t("donate_qr_missing"), z["donate_qr"], 13, FW_NORMAL, C["text3"], DT_CENTER)
        self._text_line(hdc, t("donate_caption"), z["donate_caption"], 15, FW_SEMIBOLD, C["text"], DT_CENTER, ellipsis=False)
        self._text_line(hdc, t("donate_hint"), z["donate_hint"], 12, FW_NORMAL, C["text3"], DT_CENTER, ellipsis=False)
        self._draw_secondary(hdc, "donate_close_btn", z["donate_close_btn"], t("donate_close"), True, 14.0)
        # 右上角关闭按钮
        xr = z["donate_close_x"]
        xh = self.hover_id == "donate_close"
        xp = xh and self.pressed_id == "donate_close"
        xcx, xcy = xr[0] + xr[2] / 2, xr[1] + xr[3] / 2
        if xh:
            self._circle(hdc, xcx, xcy, 15.0, C["accent_press"] if xp else C["accent"])
            xglyph = C["card"]
        else:
            xglyph = C["text3"]
        self._polyline(hdc, [(xcx - 4.5, xcy - 4.5), (xcx + 4.5, xcy + 4.5)], xglyph, 1.6)
        self._polyline(hdc, [(xcx + 4.5, xcy - 4.5), (xcx - 4.5, xcy + 4.5)], xglyph, 1.6)

    def _paint_footer(self, hdc) -> None:
        cfg = self._cfg
        text = t(
            "footer",
            show=display_combo(cfg.show_hotkey),
            rec=display_combo(cfg.record_hotkey),
            rep=display_combo(cfg.replay_hotkey),
        )
        self._text_line(hdc, text, self.z["footer"], 12, FW_NORMAL, C["text3"], DT_CENTER)

    # ------------------------------------------------------------------ 命中测试与可用性
    def _hit(self, x: int, y: int) -> str | None:
        if self._donate_open:
            for rid, (l, top, r, b) in self._donate_regions:
                if l <= x < r and top <= y < b:
                    return rid
            return "donate_backdrop"
        for rid, (l, top, r, b) in self.regions:
            if l <= x < r and top <= y < b:
                return rid
        return None

    def _is_enabled(self, rid: str | None) -> bool:
        if rid is None:
            return False
        if self._donate_open:
            return rid in ("donate_close", "donate_close_btn", "donate_backdrop")
        snap = self.recorder.snapshot()
        idle = snap.state == RecorderState.IDLE
        replay_mode = snap.mode == "replay" and not idle
        if self.capture_hk is not None and not rid.startswith("hk:"):
            return False
        if rid == "record":
            if idle:
                return True
            if snap.state == RecorderState.STOPPING:
                return False
            if replay_mode:
                return snap.state == RecorderState.RECORDING and not snap.saving
            return True
        if rid == "replay":
            if idle:
                return True
            return replay_mode and snap.state in (RecorderState.STARTING, RecorderState.RECORDING) and not snap.saving
        if rid in ("title_min", "title_close", "open_dir_btn", "lang"):
            return True
        if rid in ("donate", "lang"):
            return self.capture_hk is None
        if rid == "play" or rid == "reveal":
            return bool(self.latest and Path(self.latest["path"]).exists())
        if rid in ("name_ok", "name_field"):
            return idle and bool(self.latest and Path(self.latest["path"]).exists())
        if rid.startswith("vol:"):
            # 音量滑块在录制 / 回放缓冲中也保持可调
            return True
        if rid.startswith("dur:") or rid.startswith("q:") or rid.startswith("rp:") or rid.startswith("opt:") or rid == "browse" or rid.startswith("hk:"):
            return idle
        return False

    # ------------------------------------------------------------------ 消息处理
    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        try:
            return self._dispatch(hwnd, msg, wparam, lparam)
        except Exception:
            log.exception("WndProc 处理消息 0x%04X 时出错", msg)
            try:
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
            except Exception:
                return 0

    def _dispatch(self, hwnd, msg, wparam, lparam):
        if msg == WM_PAINT:
            return self._on_paint(hwnd)
        if msg == WM_ERASEBKGND:
            return 1
        if msg == WM_MOUSEMOVE:
            self._on_mouse_move(lparam)
            return 0
        if msg == WM_MOUSELEAVE:
            self._tracking_mouse = False
            if self.hover_id is not None:
                self.hover_id = None
                self._invalidate()
            return 0
        if msg == WM_LBUTTONDOWN:
            self._on_lbutton_down(lparam)
            return 0
        if msg == WM_LBUTTONUP:
            self._on_lbutton_up(lparam)
            return 0
        if msg == WM_MOUSEWHEEL:
            self._on_mouse_wheel(wparam, lparam)
            return 0
        if msg == WM_CAPTURECHANGED:
            self._drag_vol = None
            if self.pressed_id is not None:
                self.pressed_id = None
                self._invalidate()
            return 0
        if msg == WM_SETCURSOR:
            if loword(lparam) == HTCLIENT:
                rid = self._region_under_cursor()
                if rid and self._is_enabled(rid) and rid != "donate_backdrop" and not rid.startswith("vol:"):
                    user32.SetCursor(self._hand_cursor())
                    return 1
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        if msg == WM_NCHITTEST:
            return self._on_nchittest(lparam)
        if msg == WM_NCLBUTTONDBLCLK:
            return 0
        if msg in (WM_KEYDOWN, WM_SYSKEYDOWN):
            if self._donate_open:
                if wparam == VK_ESCAPE:
                    self._close_donate()
                return 0
            if self.capture_hk:
                self._on_capture_key(wparam)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        if msg == WM_SYSCHAR:
            if self.capture_hk:
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        if msg == WM_KILLFOCUS:
            if self.capture_hk and wparam != hwnd:
                self._cancel_hotkey_capture()
            return 0
        if msg == WM_COMMAND:
            self._on_command(wparam, lparam)
            return 0
        if msg == WM_TIMER:
            if wparam == TIMER_TICK:
                self._on_timer()
            return 0
        if msg == WM_HOTKEY:
            self._on_hotkey(wparam)
            return 0
        if msg == WM_CTLCOLOREDIT or msg == WM_CTLCOLORSTATIC:
            hdc = wparam
            gdi32.SetBkColor(hdc, C["input_bg"])
            gdi32.SetTextColor(hdc, C["text"] if msg == WM_CTLCOLOREDIT else C["disabled_text"])
            return int(self._edit_bg_brush)
        if msg == WM_APP_STATE:
            self._handle_recorder_event()
            return 0
        if msg == WM_APP_SHOW:
            self._show_window()
            return 0
        if msg == WM_APP_TRAY:
            self._on_tray_callback(lparam)
            return 0
        if msg == WM_CLOSE:
            if self._quitting:
                user32.DestroyWindow(hwnd)
            else:
                self._hide_to_tray_with_hint()
            return 0
        if msg == WM_DESTROY:
            self._on_destroy()
            return 0
        if msg == WM_NCDESTROY:
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _on_paint(self, hwnd) -> int:
        ps = PAINTSTRUCT()
        hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
        try:
            rc = RECT()
            user32.GetClientRect(hwnd, ctypes.byref(rc))
            w, h = max(1, rc.right - rc.left), max(1, rc.bottom - rc.top)
            mem = gdi32.CreateCompatibleDC(hdc)
            bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
            old = gdi32.SelectObject(mem, bmp)
            try:
                self._paint(mem, w, h)
                gdi32.BitBlt(hdc, 0, 0, w, h, mem, 0, 0, SRCCOPY)
            finally:
                gdi32.SelectObject(mem, old)
                gdi32.DeleteObject(bmp)
                gdi32.DeleteDC(mem)
        finally:
            user32.EndPaint(hwnd, ctypes.byref(ps))
        return 0

    def _hand_cursor(self) -> int:
        if not hasattr(self, "_cursor_hand"):
            self._cursor_hand = user32.LoadCursorW(None, ctypes.c_void_p(IDC_HAND))
        return self._cursor_hand

    def _region_under_cursor(self) -> str | None:
        pt = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(pt)):
            return None
        user32.ScreenToClient(self.hwnd, ctypes.byref(pt))
        return self._hit(pt.x, pt.y)

    def _on_nchittest(self, lparam: int) -> int:
        if self._donate_open:
            return HTCLIENT
        x, y = signed_xy(lparam)
        pt = wt.POINT(x, y)
        user32.ScreenToClient(self.hwnd, ctypes.byref(pt))
        for rid in ("title_min", "title_close"):
            l, t, r, b = self._region_phys(rid)
            if l <= pt.x < r and t <= pt.y < b:
                return HTCLIENT
        if pt.y < int(round(58 * self.scale)):
            return HTCAPTION
        return HTCLIENT

    def _region_phys(self, rid: str) -> tuple[int, int, int, int]:
        for name, rect in self.regions:
            if name == rid:
                return rect
        return (0, 0, 0, 0)

    def _invalidate(self) -> None:
        if self.hwnd:
            user32.InvalidateRect(self.hwnd, None, False)

    def _invalidate_hero(self) -> None:
        if self.hwnd:
            rc = RECT(*self._hero_phys)
            user32.InvalidateRect(self.hwnd, ctypes.byref(rc), False)

    def _on_mouse_move(self, lparam: int) -> None:
        if not self._tracking_mouse:
            tme = TRACKMOUSEEVENT()
            tme.cbSize = ctypes.sizeof(TRACKMOUSEEVENT)
            tme.dwFlags = TME_LEAVE
            tme.hwndTrack = self.hwnd
            user32.TrackMouseEvent(ctypes.byref(tme))
            self._tracking_mouse = True
        x, y = signed_xy(lparam)
        rid = self._hit(x, y)
        if self._drag_vol is not None:
            self._set_volume(self._drag_vol.split(":", 1)[1], self._volume_from_x(self._drag_vol.split(":", 1)[1], x))
            if self.hover_id != self._drag_vol:
                self.hover_id = self._drag_vol
                self._invalidate()
            return
        if rid != self.hover_id:
            self.hover_id = rid
            self._invalidate()

    def _on_lbutton_down(self, lparam: int) -> None:
        x, y = signed_xy(lparam)
        rid = self._hit(x, y)
        if self._donate_open:
            if rid in ("donate_close", "donate_close_btn"):
                self.hover_id = rid
                self.pressed_id = rid
                user32.SetCapture(self.hwnd)
            self._invalidate()
            return
        # 点击自绘区域时把焦点从输入框收回，触发提交
        focus = user32.GetFocus()
        if focus in (self.edit_duration_hwnd, self.edit_path_hwnd, self.edit_name_hwnd) and focus != self.hwnd:
            user32.SetFocus(self.hwnd)
        if self.capture_hk is not None and not (rid or "").startswith("hk:"):
            self._cancel_hotkey_capture()
        if rid and self._is_enabled(rid):
            self.pressed_id = rid
            user32.SetCapture(self.hwnd)
            if rid.startswith("vol:"):
                self._drag_vol = rid
                src = rid.split(":", 1)[1]
                self._set_volume(src, self._volume_from_x(src, x))
            self._invalidate()

    def _on_lbutton_up(self, lparam: int) -> None:
        if self._drag_vol is not None:
            drag_rid = self._drag_vol
            self._drag_vol = None
            self.pressed_id = None
            if user32.GetCapture() == self.hwnd:
                user32.ReleaseCapture()
            x, _ = signed_xy(lparam)
            src = drag_rid.split(":", 1)[1]
            self._set_volume(src, self._volume_from_x(src, x))
            self._invalidate()
            return
        pressed = self.pressed_id
        was_captured = user32.GetCapture() == self.hwnd
        self.pressed_id = None
        if was_captured:
            user32.ReleaseCapture()
        x, y = signed_xy(lparam)
        rid = self._hit(x, y)
        if self._donate_open:
            if pressed in ("donate_close", "donate_close_btn") and rid == pressed:
                self._close_donate()
                return
            if pressed is None and rid == "donate_backdrop":
                self._close_donate()
                return
            self._invalidate()
            return
        if pressed and rid == pressed and self._is_enabled(pressed):
            self._activate(pressed)
        self._invalidate()

    def _on_mouse_wheel(self, wparam: int, lparam: int) -> None:
        if self._donate_open or self.capture_hk is not None:
            return
        pt = wt.POINT(*signed_xy(lparam))
        if not user32.ScreenToClient(self.hwnd, ctypes.byref(pt)):
            return
        rid = self._hit(pt.x, pt.y)
        if not rid or not rid.startswith("vol:") or not self._is_enabled(rid):
            return
        src = rid.split(":", 1)[1]
        cur = self._cfg.system_volume if src == "sys" else self._cfg.mic_volume
        hi = (int(wparam) >> 16) & 0xFFFF
        delta = 5 if hi < 0x8000 else -5
        self._set_volume(src, max(MIN_VOLUME, min(MAX_VOLUME, cur + delta)))

    # ------------------------------------------------------------------ 键盘与快捷键捕获
    def _on_capture_key(self, vk: int) -> None:
        action = self.capture_hk
        if action is None:
            return
        if vk == VK_ESCAPE:
            self._cancel_hotkey_capture()
            return
        if is_modifier_vk(vk):
            return
        mods = pressed_modifiers()
        try:
            key_name_safe(vk)
        except HotkeyError as exc:
            self.hk_live_error = str(exc)
            self._invalidate()
            return
        if mods == 0 and not is_f_key(vk):
            self.hk_live_error = t("hk_live_modifier")
            self._invalidate()
            return
        combo = format_combo(mods, vk)
        self._apply_hotkey(action, combo)

    def _start_hotkey_capture(self, action: str) -> None:
        self.capture_hk = action
        self.hk_live_error = None
        self.hk_notice = None
        self.hover_id = None
        self.pressed_id = None
        self.hotkeys.unregister_all()
        user32.SetFocus(self.hwnd)
        self._invalidate()

    def _cancel_hotkey_capture(self) -> None:
        if self.capture_hk is None:
            return
        self.capture_hk = None
        self.hk_live_error = None
        self._register_hotkeys()
        self._update_tray_state()
        self._invalidate()

    def _apply_hotkey(self, action: str, combo: str) -> None:
        norm = normalize_combo(combo)
        for other, _, attr, _ in HK_ACTIONS:
            if other != action and norm == getattr(self._cfg, attr):
                self.hk_live_error = t("hk_error_duplicate")
                self._invalidate()
                return
        new_values = {attr: (combo if key == action else getattr(self._cfg, attr)) for key, _, attr, _ in HK_ACTIONS}
        registered: list[int] = []
        try:
            for key, hid, attr, _ in HK_ACTIONS:
                self.hotkeys.register(hid, new_values[attr])
                registered.append(hid)
        except HotkeyError as exc:
            for hid in registered:
                self.hotkeys.unregister(hid)
            self.capture_hk = None
            self.hk_live_error = None
            self.hk_notice = ("error", str(exc))
            self._register_hotkeys()
            self._invalidate()
            return
        attr = next(a for key, _, a, _ in HK_ACTIONS if key == action)
        try:
            self._cfg = self.store.update(**{attr: combo})
        except Exception as exc:  # noqa: BLE001
            log.exception("保存快捷键失败")
            self.hotkeys.unregister_all()
            self.capture_hk = None
            self.hk_live_error = None
            self.hk_notice = ("error", t("hk_error_save", detail=exc))
            self._register_hotkeys()
            self._invalidate()
            return
        self.capture_hk = None
        self.hk_live_error = None
        self.hk_notice = ("ok", t("hk_ok_updated", combo=display_combo(combo)))
        log.info("快捷键已更新：%s -> %s", action, norm)
        self._update_tray_state()
        self._invalidate()

    def _register_hotkeys(self) -> None:
        self.hotkey_errors = {}
        for action, hid, attr, _ in HK_ACTIONS:
            try:
                self.hotkeys.register(hid, getattr(self._cfg, attr))
            except HotkeyError as exc:
                self.hotkey_errors[action] = str(exc)
                log.warning("注册快捷键失败 %s：%s", action, exc)

    def _on_hotkey(self, hotkey_id: int) -> None:
        if self._quitting or self.capture_hk is not None:
            return
        now = time.monotonic()
        last = self._hotkey_last.get(hotkey_id, 0.0)
        if now - last < 0.08:
            return
        self._hotkey_last[hotkey_id] = now
        if hotkey_id == ID_HK_RECORD:
            log.info("全局快捷键触发：开始/停止录制")
            self._toggle_recording()
        elif hotkey_id == ID_HK_REPLAY:
            log.info("全局快捷键触发：保存/开启即时回放")
            self._on_replay_hotkey()
        elif hotkey_id == ID_HK_SHOW:
            log.info("全局快捷键触发：呼出/隐藏窗口")
            self._toggle_window()

    # ------------------------------------------------------------------ 输入框逻辑
    def _revert_edit(self, hwnd: int) -> None:
        if hwnd == self.edit_duration_hwnd:
            self._dur_draft = self._cfg.duration_seconds
            self._set_edit_text(hwnd, str(self._cfg.duration_seconds))
        elif hwnd == self.edit_path_hwnd:
            self._set_edit_text(hwnd, self._cfg.save_dir)
        elif hwnd == self.edit_name_hwnd:
            self._refresh_name_edit()
        self._invalidate()

    def _commit_edit(self, hwnd: int) -> bool:
        if hwnd == self.edit_duration_hwnd:
            return self._commit_duration()
        if hwnd == self.edit_path_hwnd:
            return self._commit_path()
        if hwnd == self.edit_name_hwnd:
            return self._commit_name()
        return True

    def _commit_all_edits(self) -> None:
        if self.recorder.snapshot().state != RecorderState.IDLE:
            return
        self._commit_duration()
        self._commit_path()
        if self.latest and self._name_shown:
            self._commit_name()

    def _refresh_name_edit(self) -> None:
        if not self.edit_name_hwnd:
            return
        name = Path(self.latest["path"]).name if self.latest else ""
        self._set_edit_text(self.edit_name_hwnd, name)

    def _name_input_active(self) -> bool:
        return bool(self.latest and Path(self.latest["path"]).exists() and self.recorder.snapshot().state == RecorderState.IDLE)

    def _sync_name_edit(self) -> None:
        """按「空闲且存在最近文件」显示/隐藏重命名输入框。"""
        if not self.edit_name_hwnd:
            return
        show = self._name_input_active()
        if show == self._name_shown:
            return
        self._name_shown = show
        if show:
            self._refresh_name_edit()
        # 赞赏弹层打开时输入框统一隐藏，关闭弹层时再恢复显示
        user32.ShowWindow(self.edit_name_hwnd, SW_SHOW if (show and not self._donate_open) else SW_HIDE)

    def _focus_name_edit(self) -> None:
        if not self._name_shown or not self.edit_name_hwnd or self._donate_open:
            return
        if not user32.IsWindowVisible(self.hwnd):
            return
        user32.SetFocus(self.edit_name_hwnd)
        user32.SendMessageW(self.edit_name_hwnd, EM_SETSEL, 0, -1)

    def _commit_name(self) -> bool:
        if not self.latest:
            return False
        src = Path(self.latest["path"])
        if not src.exists():
            self._scan_latest()
            self._refresh_name_edit()
            self._sync_name_edit()
            self._invalidate()
            return False
        text = get_text(self.edit_name_hwnd)
        try:
            dst = rename_output(src, text)
        except ValueError as exc:
            self._set_flash_error(t("flash_invalid_name"), str(exc))
            self._invalidate()
            return False
        except FileExistsError as exc:
            name = exc.args[0] if exc.args else str(exc)
            self._set_flash_error(t("flash_duplicate_name"), t("flash_duplicate_sub", name=name))
            self._invalidate()
            return False
        except OSError as exc:
            reason = getattr(exc, "strerror", None) or str(exc)
            self._set_flash_error(t("flash_rename_failed"), f"{text.strip()} ({reason})")
            self._invalidate()
            return False
        self._set_edit_text(self.edit_name_hwnd, dst.name)
        if dst == src:
            self._invalidate()
            return True
        self.latest["path"] = dst
        log.info("文件已重命名：%s -> %s", src.name, dst.name)
        self._set_flash("ok", t("flash_name_saved"), t("flash_name_saved_sub", name=dst.name, folder=self._cfg.save_dir))
        self._invalidate()
        return True

    def _commit_duration(self) -> bool:
        text = get_text(self.edit_duration_hwnd).strip()
        old = self._cfg.duration_seconds
        if not text.isdigit():
            self._dur_draft = old
            self._set_edit_text(self.edit_duration_hwnd, str(old))
            return False
        value = int(text)
        if value < 0 or value > MAX_DURATION:
            self._dur_draft = old
            self._set_edit_text(self.edit_duration_hwnd, str(old))
            self._set_flash_error(t("flash_duration_range"), t("flash_duration_hint"))
            return False
        self._dur_draft = value
        if value != old:
            try:
                self._cfg = self.store.update(duration_seconds=value)
            except Exception as exc:  # noqa: BLE001
                log.exception("保存录制时长失败")
                self._dur_draft = old
                self._set_edit_text(self.edit_duration_hwnd, str(old))
                self._set_flash_error(t("flash_settings_failed"), str(exc))
                return False
        self._set_edit_text(self.edit_duration_hwnd, str(self._cfg.duration_seconds))
        return True

    def _commit_path(self) -> bool:
        raw = get_text(self.edit_path_hwnd).strip().strip('"')
        if not raw:
            self._set_edit_text(self.edit_path_hwnd, self._cfg.save_dir)
            self._set_flash_error(t("flash_empty_path"), t("flash_empty_path_sub", browse=t("btn_browse")))
            return False
        path = os.path.normpath(os.path.expandvars(os.path.expanduser(raw)))
        if path == self._cfg.save_dir:
            self._set_edit_text(self.edit_path_hwnd, path)
            return True
        try:
            os.makedirs(path, exist_ok=True)
            if not os.path.isdir(path):
                raise OSError(t("not_folder"))
            self._cfg = self.store.update(save_dir=path)
        except Exception as exc:  # noqa: BLE001
            reason = getattr(exc, "strerror", None) or str(exc)
            self._set_edit_text(self.edit_path_hwnd, self._cfg.save_dir)
            self._set_flash_error(t("flash_bad_folder"), f"{path} ({reason})")
            return False
        self._set_edit_text(self.edit_path_hwnd, self._cfg.save_dir)
        if self.flash and self.flash.get("kind") == "error":
            self.flash = None
        self._scan_latest()
        self._refresh_name_edit()
        self._sync_name_edit()
        self._update_tray_state()
        self._invalidate()
        return True

    def _set_edit_enabled(self, enabled: bool) -> None:
        for hwnd in (self.edit_duration_hwnd, self.edit_path_hwnd, self.edit_name_hwnd):
            user32.EnableWindow(hwnd, 1 if enabled else 0)

    def _on_command(self, wparam: int, lparam: int) -> None:
        ctrl_id = loword(wparam)
        code = hiword(wparam)
        if lparam == 0:
            if ctrl_id == CMD_SHOW:
                self._show_window()
            elif ctrl_id == CMD_TOGGLE_REC:
                snap = self.recorder.snapshot()
                if snap.mode == "replay":
                    self._save_replay()
                else:
                    self._toggle_recording()
            elif ctrl_id == CMD_REPLAY:
                self._toggle_replay()
            elif ctrl_id == CMD_SAVE_REPLAY:
                self._save_replay()
            elif ctrl_id == CMD_OPEN_DIR:
                self._open_folder()
            elif ctrl_id == CMD_EXIT:
                self._quit()
            return
        if ctrl_id not in (EDIT_DURATION, EDIT_PATH, EDIT_NAME):
            return
        if ctrl_id == EDIT_DURATION:
            hwnd = self.edit_duration_hwnd
        elif ctrl_id == EDIT_PATH:
            hwnd = self.edit_path_hwnd
        else:
            hwnd = self.edit_name_hwnd
        if code == EN_CHANGE:
            if ctrl_id == EDIT_DURATION and not self._setting_edit:
                text = get_text(self.edit_duration_hwnd).strip()
                self._dur_draft = int(text) if text.isdigit() else None
                self._invalidate()
        elif code == EN_SETFOCUS:
            self.hover_id = None
            user32.SendMessageW(hwnd, EM_SETSEL, 0, -1)
            self._invalidate()
        elif code == EN_KILLFOCUS:
            self._commit_edit(hwnd)
            self._invalidate()

    # ------------------------------------------------------------------ 点击动作
    def _activate(self, rid: str) -> None:
        log.info("点击控件：%s", rid)
        if rid == "donate":
            self._open_donate()
            return
        if rid == "lang":
            self._switch_language()
            return
        if self._donate_open:
            if rid in ("donate_close", "donate_close_btn", "donate_backdrop"):
                self._close_donate()
            return
        snap = self.recorder.snapshot()
        if rid == "title_min" or rid == "title_close":
            self._hide_to_tray_with_hint()
            return
        if rid == "replay":
            if snap.mode == "replay" and snap.state != RecorderState.IDLE:
                self._toggle_replay()
            else:
                self._start_replay()
            return
        if rid == "record":
            if snap.mode == "replay" and snap.state != RecorderState.IDLE:
                self._save_replay()
            else:
                self._toggle_recording()
            return
        if snap.state != RecorderState.IDLE:
            return
        if rid == "name_ok":
            self._commit_name()
            return
        if rid == "name_field":
            if self._name_shown:
                user32.SetFocus(self.edit_name_hwnd)
                user32.SendMessageW(self.edit_name_hwnd, EM_SETSEL, 0, -1)
            return
        if rid.startswith("dur:"):
            self._commit_all_edits()
            secs = int(rid.split(":", 1)[1])
            self._apply_duration(secs)
            return
        if rid.startswith("rp:"):
            self._commit_all_edits()
            secs = int(rid.split(":", 1)[1])
            self._apply_replay_seconds(secs)
            return
        if rid.startswith("q:"):
            self._commit_all_edits()
            key = rid.split(":", 1)[1]
            if key in QUALITY_PRESETS and key != self._cfg.quality:
                try:
                    self._cfg = self.store.update(quality=key)
                except Exception as exc:  # noqa: BLE001
                    self._set_flash_error(t("flash_settings_failed"), str(exc))
                else:
                    if self.flash and self.flash.get("kind") == "error":
                        self.flash = None
                self._invalidate()
            return
        if rid.startswith("opt:"):
            self._commit_all_edits()
            key = rid.split(":", 1)[1]
            if key in OPTION_KEYS:
                try:
                    self._cfg = self.store.update(**{key: not getattr(self._cfg, key)})
                except Exception as exc:  # noqa: BLE001
                    self._set_flash_error(t("flash_settings_failed"), str(exc))
                else:
                    if self.flash and self.flash.get("kind") == "error":
                        self.flash = None
                    if key == "show_overlay":
                        self._sync_overlay()
                self._invalidate()
            return
        if rid.startswith("hk:"):
            self._commit_all_edits()
            action = rid.split(":", 1)[1]
            if self.capture_hk == action:
                user32.SetFocus(self.hwnd)
                return
            self._start_hotkey_capture(action)
            return
        if rid == "browse":
            self._commit_all_edits()
            selected = pick_folder(self.hwnd, self._cfg.save_dir)
            if selected:
                self._apply_save_dir(selected)
            else:
                self._invalidate()
            return
        if rid == "open_dir_btn":
            self._open_folder()
            return
        if rid == "play":
            self._play_latest()
            return
        if rid == "reveal":
            self._reveal_latest()
            return

    # ------------------------------------------------------------------ 语言切换
    def _switch_language(self) -> None:
        target = next_language()
        try:
            self._cfg = self.store.update(language=target)
        except Exception as exc:  # noqa: BLE001
            log.warning("保存语言设置失败：%s", exc)
            return
        set_language(self._cfg.language)
        user32.SetWindowTextW(self.hwnd, t("window_title"))
        self.hover_id = None
        self.pressed_id = None
        self.flash = None
        self._replay_notice = None
        self.hk_live_error = None
        self.hk_notice = None
        self.hotkey_errors = {k: "" for k in self.hotkey_errors}
        self._build_layout()
        self._position_edits()
        self._update_tray_state()
        self._sync_overlay()
        log.info("界面语言已切换：%s", self._cfg.language)
        self._invalidate()

    # ------------------------------------------------------------------ 赞赏弹层
    def _open_donate(self) -> None:
        if self._donate_open:
            return
        if self.capture_hk:
            self._cancel_hotkey_capture()
        user32.SetFocus(self.hwnd)
        self._commit_all_edits()
        self._donate_open = True
        self.hover_id = None
        self.pressed_id = None
        for hwnd in (self.edit_duration_hwnd, self.edit_path_hwnd, self.edit_name_hwnd):
            if hwnd:
                user32.ShowWindow(hwnd, SW_HIDE)
        user32.SetFocus(self.hwnd)
        log.info("打开赞赏弹层")
        self._invalidate()

    def _close_donate(self) -> None:
        if not self._donate_open:
            return
        self._donate_open = False
        self.hover_id = None
        self.pressed_id = None
        if user32.GetCapture() == self.hwnd:
            user32.ReleaseCapture()
        if self.edit_duration_hwnd:
            user32.ShowWindow(self.edit_duration_hwnd, SW_SHOW)
        if self.edit_path_hwnd:
            user32.ShowWindow(self.edit_path_hwnd, SW_SHOW)
        if self.edit_name_hwnd:
            user32.ShowWindow(self.edit_name_hwnd, SW_SHOW if self._name_shown else SW_HIDE)
        self._set_edit_enabled(self.recorder.snapshot().state == RecorderState.IDLE)
        log.info("关闭赞赏弹层")
        self._invalidate()

    def _apply_duration(self, secs: int) -> None:
        if not (0 <= secs <= MAX_DURATION):
            return
        try:
            self._cfg = self.store.update(duration_seconds=secs)
        except Exception as exc:  # noqa: BLE001
            self._set_flash_error(t("flash_settings_failed"), str(exc))
            self._invalidate()
            return
        self._dur_draft = secs
        self._set_edit_text(self.edit_duration_hwnd, str(secs))
        if self.flash and self.flash.get("kind") == "error":
            self.flash = None
        self._invalidate()

    def _volume_from_x(self, src: str, x: int) -> int:
        for item in self.z["vol_cols"]:
            if item[0] == src:
                _, _, _, _, track, _ = item
                tx, _, tw, _ = track
                pos = (x / self.scale - tx) / max(1.0, tw)
                return max(MIN_VOLUME, min(MAX_VOLUME, int(round(pos * MAX_VOLUME))))
        return MAX_VOLUME

    def _set_volume(self, src: str, val: int) -> None:
        val = max(MIN_VOLUME, min(MAX_VOLUME, int(val)))
        key = "system_volume" if src == "sys" else "mic_volume"
        if getattr(self._cfg, key) == val:
            return
        try:
            self._cfg = self.store.update(**{key: val})
        except Exception as exc:  # noqa: BLE001
            log.warning("保存录制音量失败：%s", exc)
            return
        # 立即作用于正在录制 / 回放缓冲中的采集线程
        self.recorder.set_audio_volumes(self._cfg.system_volume, self._cfg.mic_volume)
        self._invalidate()

    def _apply_replay_seconds(self, secs: int) -> None:
        if not (MIN_REPLAY <= secs <= MAX_REPLAY):
            return
        try:
            self._cfg = self.store.update(replay_seconds=secs)
        except Exception as exc:  # noqa: BLE001
            self._set_flash_error(t("flash_settings_failed"), str(exc))
            self._invalidate()
            return
        if self.flash and self.flash.get("kind") == "error":
            self.flash = None
        self._invalidate()

    def _apply_save_dir(self, selected: str) -> None:
        path = os.path.normpath(os.path.expandvars(os.path.expanduser(selected.strip().strip('"'))))
        try:
            os.makedirs(path, exist_ok=True)
            if not os.path.isdir(path):
                raise OSError(t("not_folder"))
            self._cfg = self.store.update(save_dir=path)
        except Exception as exc:  # noqa: BLE001
            reason = getattr(exc, "strerror", None) or str(exc)
            self._set_flash_error(t("flash_bad_folder"), f"{path} ({reason})")
            self._invalidate()
            return
        self._set_edit_text(self.edit_path_hwnd, self._cfg.save_dir)
        self.flash = None
        self._scan_latest()
        self._refresh_name_edit()
        self._sync_name_edit()
        self._update_tray_state()
        self._invalidate()

    def _open_folder(self) -> None:
        folder = Path(self._cfg.save_dir)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            self._set_flash_error(t("flash_open_folder_failed"), str(exc))
            self._invalidate()

    def _play_latest(self) -> None:
        if not self.latest:
            return
        path = Path(self.latest["path"])
        if not path.exists():
            self._set_flash_error(t("flash_file_missing"), t("flash_file_missing_sub", name=path.name))
            self._scan_latest()
            self._refresh_name_edit()
            self._sync_name_edit()
            self._invalidate()
            return
        try:
            os.startfile(str(path))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            self._set_flash_error(t("flash_play_failed"), str(exc))
            self._invalidate()

    def _reveal_latest(self) -> None:
        if not self.latest:
            return
        path = Path(self.latest["path"])
        if path.exists():
            try:
                subprocess.Popen(["explorer", "/select,", str(path)])
                return
            except OSError:
                pass
        self._open_folder()

    def _scan_latest(self) -> None:
        folder = Path(self._cfg.save_dir)
        best: dict | None = None
        try:
            if folder.is_dir():
                for item in folder.glob("*.mp4"):
                    try:
                        st = item.stat()
                    except OSError:
                        continue
                    if best is None or st.st_mtime > best["mtime"]:
                        best = {"path": item, "mtime": st.st_mtime, "size": st.st_size, "elapsed": None}
        except OSError:
            best = None
        self.latest = best

    # ------------------------------------------------------------------ 录制控制与状态
    def _set_flash(self, kind: str, title: str, subtitle: str) -> None:
        self.flash = {"kind": kind, "title": title, "subtitle": subtitle}

    def _set_flash_error(self, title: str, subtitle: str) -> None:
        self._set_flash("error", title, subtitle)

    def _replay_label(self, secs: float) -> str:
        return _replay_unit_label(int(secs))

    def _start_recording(self) -> None:
        snap0 = self.recorder.snapshot()
        if snap0.state != RecorderState.IDLE:
            if snap0.mode == "replay":
                # 回放缓冲中按录制键：结束回放后开始录制
                self._toggle_replay()
                return
            return
        user32.SetFocus(self.hwnd)
        self._commit_all_edits()
        options = RecordingOptions(
            save_dir=self._cfg.save_dir,
            quality=self._cfg.quality,
            duration_seconds=self._cfg.duration_seconds,
            draw_mouse=self._cfg.draw_mouse,
            system_audio=self._cfg.capture_system,
            mic_audio=self._cfg.capture_mic,
            system_volume=self._cfg.system_volume,
            mic_volume=self._cfg.mic_volume,
        )
        try:
            self.recorder.start(options)
        except Exception as exc:  # noqa: BLE001
            log.warning("无法开始录制：%s", exc)
            self._set_flash_error(t("flash_start_failed"), str(exc))
            self._invalidate()
            return
        audio_note = []
        if self._cfg.capture_system:
            audio_note.append("系统声音")
        if self._cfg.capture_mic:
            audio_note.append("麦克风")
        log.info("开始录制：%s%s", self.recorder.snapshot().output_path, ("（音频：" + "、".join(audio_note) + "）") if audio_note else "")
        self.flash = None
        self._replay_notice = None
        self._replay_saved_seen = None
        self._save_error_seen = None
        self._overlay_flash_until = 0.0
        self._dur_draft = self._cfg.duration_seconds
        self._last_tick_sec = -1
        self._ensure_tick_timer()
        if self._cfg.hide_on_start:
            self._hide_window()
        self._sync_overlay()
        self._invalidate()

    def _toggle_recording(self) -> None:
        snap = self.recorder.snapshot()
        if snap.state == RecorderState.IDLE:
            self._start_recording()
        elif snap.mode == "replay":
            self._toggle_replay()
        elif snap.state in (RecorderState.STARTING, RecorderState.RECORDING):
            self.recorder.stop()
            self._invalidate()

    def _start_replay(self) -> None:
        if self.recorder.snapshot().state != RecorderState.IDLE:
            return
        user32.SetFocus(self.hwnd)
        self._commit_all_edits()
        options = RecordingOptions(
            save_dir=self._cfg.save_dir,
            quality=self._cfg.quality,
            draw_mouse=self._cfg.draw_mouse,
            system_audio=self._cfg.capture_system,
            mic_audio=self._cfg.capture_mic,
            system_volume=self._cfg.system_volume,
            mic_volume=self._cfg.mic_volume,
            replay_seconds=self._cfg.replay_seconds,
        )
        try:
            self.recorder.start(options)
        except Exception as exc:  # noqa: BLE001
            log.warning("无法开启即时回放：%s", exc)
            self._set_flash_error(t("flash_start_replay_failed"), str(exc))
            self._invalidate()
            return
        log.info("开启即时回放：缓冲最近 %s 秒", self._cfg.replay_seconds)
        self.flash = None
        self._replay_notice = None
        self._replay_saved_seen = None
        self._save_error_seen = None
        self._overlay_flash_until = 0.0
        self._last_tick_sec = -1
        self._ensure_tick_timer()
        if self._cfg.hide_on_start:
            self._hide_window()
        self._sync_overlay()
        self._invalidate()

    def _toggle_replay(self) -> None:
        snap = self.recorder.snapshot()
        if snap.state == RecorderState.IDLE:
            self._start_replay()
        elif snap.mode == "replay" and snap.state in (RecorderState.STARTING, RecorderState.RECORDING):
            if snap.saving:
                return
            log.info("结束即时回放")
            self.recorder.stop()
            self._invalidate()

    def _save_replay(self) -> None:
        snap = self.recorder.snapshot()
        if snap.mode != "replay" or snap.state == RecorderState.IDLE:
            return
        if snap.state == RecorderState.STARTING or snap.saving:
            return
        try:
            started = self.recorder.save_replay()
        except Exception as exc:  # noqa: BLE001
            log.warning("无法保存回放：%s", exc)
            self._replay_notice = ("error", t("flash_save_replay_failed"), str(exc), time.monotonic() + 4.0)
            self._invalidate_hero()
            return
        if started:
            log.info("保存最近回放：最近 %s 秒", snap.replay_seconds)
            self._invalidate_hero()
            self._sync_overlay()

    def _on_replay_hotkey(self) -> None:
        snap = self.recorder.snapshot()
        if snap.state == RecorderState.IDLE:
            self._start_replay()
            if self.recorder.snapshot().state != RecorderState.IDLE and self.tray:
                self.tray.balloon(
                    t("balloon_replay_started"),
                    t("balloon_replay_started_sub", label=self._replay_label(self._cfg.replay_seconds), key=display_combo(self._cfg.replay_hotkey)),
                    self._tray_tooltip(),
                )
        elif snap.mode == "replay":
            self._save_replay()

    def _on_overlay_action(self, button: str) -> None:
        if button == "stop":
            log.info("悬浮窗操作：停止录制")
            self._toggle_recording()
        elif button == "save":
            log.info("悬浮窗操作：保存回放")
            self._save_replay()

    def _on_overlay_moved(self, x: int, y: int) -> None:
        try:
            self._cfg = self.store.update(overlay_x=int(x), overlay_y=int(y))
            log.info("悬浮窗位置已保存：%s, %s", x, y)
        except Exception as exc:  # noqa: BLE001
            log.warning("保存悬浮窗位置失败：%s", exc)

    def _hide_overlay(self) -> None:
        if self.overlay is not None:
            self.overlay.hide()

    def _sync_overlay(self, snap=None) -> None:
        overlay = self.overlay
        if overlay is None:
            return
        overlay.set_save_label(t("overlay_save_btn"))
        snap = snap or self.recorder.snapshot()
        if not self._cfg.show_overlay or snap.state == RecorderState.IDLE:
            overlay.hide()
            return
        if snap.state == RecorderState.STARTING:
            text = t("overlay_start_replay") if snap.mode == "replay" else t("overlay_start_record")
            overlay.set_content(text, "busy", None)
        elif snap.state == RecorderState.RECORDING:
            if snap.mode == "replay":
                if snap.saving:
                    overlay.set_content(t("overlay_saving_replay"), "busy", None)
                elif time.monotonic() < self._overlay_flash_until:
                    overlay.set_content(t("overlay_saved"), "saved", None)
                else:
                    overlay.set_content(t("overlay_replay", label=self._replay_label(snap.replay_seconds)), "replay", "save")
            else:
                if snap.limit_seconds > 0:
                    remain = max(0.0, snap.limit_seconds - snap.elapsed)
                    overlay.set_content(t("overlay_recording_remain", elapsed=human_duration(snap.elapsed), remain=human_duration(remain)), "record", "stop")
                else:
                    overlay.set_content(t("overlay_recording", elapsed=human_duration(snap.elapsed)), "record", "stop")
        elif snap.state == RecorderState.STOPPING:
            text = t("overlay_stopping_replay") if snap.mode == "replay" else t("overlay_saving_video")
            overlay.set_content(text, "busy", None)
        overlay.show()

    def _on_recorder_event(self) -> None:
        # 由录制线程调用：只投递消息，由界面线程处理
        hwnd = getattr(self, "hwnd", 0)
        if hwnd:
            user32.PostMessageW(hwnd, WM_APP_STATE, 0, 0)

    def _handle_recorder_event(self) -> None:
        if self._quitting:
            return
        snap = self.recorder.snapshot()
        prev = self._last_state
        self._last_state = snap.state
        self._set_edit_enabled(snap.state == RecorderState.IDLE)

        # ---- 即时回放的保存结果（缓冲仍在进行中也会发生）
        if snap.mode == "replay":
            if snap.saved_kind == "replay" and snap.saved_path and snap.saved_path != self._replay_saved_seen:
                self._replay_saved_seen = snap.saved_path
                path = Path(snap.saved_path)
                size = snap.saved_size
                try:
                    if path.exists():
                        size = path.stat().st_size
                except OSError:
                    pass
                log.info("回放已保存：%s（%.1f 秒，%s）", path, snap.saved_elapsed, human_size(size))
                self.latest = {"path": path, "mtime": time.time(), "size": size, "elapsed": snap.saved_elapsed}
                self._refresh_name_edit()
                self.flash = None
                self._overlay_flash_until = time.monotonic() + 2.2
                label = self._replay_label(snap.replay_seconds)
                sub = t("flash_replay_saved_sub", name=path.name, label=label, size=human_size(size))
                self._replay_notice = ("ok", t("flash_replay_saved"), sub, time.monotonic() + 4.5)
                if not user32.IsWindowVisible(self.hwnd) and self.tray:
                    self.tray.balloon(t("balloon_replay_saved"), sub, self._tray_tooltip(snap))
            if snap.save_error and snap.save_error != self._save_error_seen:
                self._save_error_seen = snap.save_error
                log.warning("保存回放失败：%s", snap.save_error)
                self._replay_notice = ("error", t("flash_saving_replay_failed"), snap.save_error, time.monotonic() + 5.0)
                if self.tray:
                    self.tray.balloon(t("flash_saving_replay_failed"), snap.save_error, self._tray_tooltip(snap))

        if snap.state in (RecorderState.STARTING, RecorderState.RECORDING, RecorderState.STOPPING):
            self._ensure_tick_timer()
            if snap.state == RecorderState.STARTING and prev != RecorderState.STARTING:
                self.flash = None
            self._update_tray_state(snap)
            self._sync_overlay(snap)
            self._sync_name_edit()
            self._invalidate()
            return

        # ---- 回到 IDLE
        self._kill_tick_timer()
        if snap.mode == "replay":
            self._sync_overlay(snap)
            if snap.error:
                log.warning("即时回放中断：%s", snap.error)
                self._set_flash_error(t("flash_replay_interrupted"), snap.error)
                self._show_window()
            elif snap.cancelled:
                log.info("已取消开启即时回放")
                self.flash = self.flash if (self.flash and self.flash.get("kind") == "ok") else None
            else:
                log.info("即时回放已结束")
                self.flash = None
                if self._cfg.show_on_stop:
                    self._show_window()
            self._sync_name_edit()
            self._update_tray_state(snap)
            self._invalidate()
            return

        # ---- 一次普通录制结束（成功 / 失败 / 取消）
        self._sync_overlay(snap)
        focus_name = False
        if snap.cancelled:
            log.info("已取消本次录制")
            self.flash = self.flash if (self.flash and self.flash.get("kind") == "ok") else None
        elif snap.error:
            log.warning("录制失败：%s", snap.error)
            self._set_flash_error(t("flash_record_failed"), snap.error)
            self._show_window()
        elif snap.saved_path:
            path = Path(snap.saved_path)
            size = snap.saved_size
            try:
                if path.exists():
                    size = path.stat().st_size
            except OSError:
                pass
            log.info("录制已保存：%s（%.1f 秒，%s）", path, snap.saved_elapsed, human_size(size))
            self.latest = {"path": path, "mtime": time.time(), "size": size, "elapsed": snap.saved_elapsed}
            self._refresh_name_edit()
            sub = t("flash_saved_sub", name=path.name, d=human_duration(snap.saved_elapsed), size=human_size(size))
            self._set_flash("ok", t("flash_saved"), sub)
            was_visible = bool(user32.IsWindowVisible(self.hwnd))
            if self._cfg.show_on_stop:
                self._show_window()
                focus_name = True
            elif not was_visible and self.tray:
                self.tray.balloon(t("balloon_record_saved"), sub, self._tray_tooltip(snap))
        self._sync_name_edit()
        self._update_tray_state(snap)
        self._invalidate()
        if focus_name:
            # 保存完成后直接聚焦文件名输入框并全选：想改名直接输入后回车即可
            self._focus_name_edit()

    def _ensure_tick_timer(self) -> None:
        if not self._timer_on:
            user32.SetTimer(self.hwnd, TIMER_TICK, 200, None)
            self._timer_on = True

    def _kill_tick_timer(self) -> None:
        if self._timer_on:
            user32.KillTimer(self.hwnd, TIMER_TICK)
            self._timer_on = False

    def _on_timer(self) -> None:
        snap = self.recorder.snapshot()
        if snap.state == RecorderState.RECORDING:
            self._sync_overlay(snap)
            sec = int(snap.elapsed)
            if sec != self._last_tick_sec:
                self._last_tick_sec = sec
                if self.tray:
                    self.tray.update_tooltip(self._tray_tooltip(snap))
                self._invalidate_hero()
            if snap.mode != "replay" and snap.limit_seconds > 0 and snap.elapsed >= snap.limit_seconds:
                self.recorder.stop()
        elif snap.state in (RecorderState.STARTING, RecorderState.STOPPING):
            self._invalidate_hero()

    # ------------------------------------------------------------------ 托盘与窗口显示
    def _tray_tooltip(self, snap=None) -> str:
        snap = snap or self.recorder.snapshot()
        app = t("app_name")
        if snap.state == RecorderState.STARTING:
            if snap.mode == "replay":
                return t("tray_start_replay", app=app)
            return t("tray_start_record", app=app)
        if snap.state == RecorderState.RECORDING:
            if snap.mode == "replay":
                if snap.saving:
                    return t("tray_saving_replay", app=app)
                return t("tray_replay_running", app=app, key=display_combo(self._cfg.replay_hotkey))
            text = t("tray_recording", app=app, elapsed=human_duration(snap.elapsed))
            if snap.limit_seconds > 0:
                text += t("tray_recording_remain", remaining=human_duration(max(0.0, snap.limit_seconds - snap.elapsed)))
            return text
        if snap.state == RecorderState.STOPPING:
            if snap.mode == "replay":
                return t("tray_stopping_replay", app=app)
            return t("tray_stopping_record", app=app)
        return t("tray_ready", app=app, key=display_combo(self._cfg.record_hotkey))

    def _update_tray_state(self, snap=None) -> None:
        if not self.tray:
            return
        snap = snap or self.recorder.snapshot()
        self.tray.set_state(snap.state != RecorderState.IDLE, self._tray_tooltip(snap))

    def _add_tray(self) -> None:
        try:
            self.tray = TrayIcon(
                self.hwnd,
                WM_APP_TRAY,
                TRAY_UID,
                self._app_icon_path,
                self._rec_icon_path,
                self._tray_tooltip(),
            )
            self._update_tray_state()
        except Exception:
            log.exception("添加托盘图标失败")
            self.tray = None

    def _on_tray_callback(self, lparam: int) -> None:
        event = loword(lparam)
        if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
            if self.capture_hk:
                self._cancel_hotkey_capture()
            self._show_window()
        elif event == WM_RBUTTONUP:
            self._show_tray_menu()

    def _show_tray_menu(self) -> None:
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        snap = self.recorder.snapshot()
        rec_key = display_combo(self._cfg.record_hotkey)
        rep_key = display_combo(self._cfg.replay_hotkey)
        user32.AppendMenuW(menu, MF_STRING, CMD_SHOW, t("menu_show", key=display_combo(self._cfg.show_hotkey)))
        if snap.state == RecorderState.IDLE:
            user32.AppendMenuW(menu, MF_STRING, CMD_TOGGLE_REC, t("menu_start_record", key=rec_key))
            user32.AppendMenuW(menu, MF_STRING, CMD_REPLAY, t("menu_start_replay", key=rep_key))
        elif snap.state in (RecorderState.STARTING, RecorderState.RECORDING):
            if snap.mode == "replay":
                if snap.saving:
                    user32.AppendMenuW(menu, MF_STRING | MF_GRAYED, CMD_TOGGLE_REC, t("menu_saving_replay"))
                else:
                    user32.AppendMenuW(menu, MF_STRING, CMD_TOGGLE_REC, t("menu_save_replay", key=rep_key))
                user32.AppendMenuW(menu, MF_STRING, CMD_REPLAY, t("menu_end_replay"))
            else:
                user32.AppendMenuW(menu, MF_STRING, CMD_TOGGLE_REC, t("menu_stop_record", key=rec_key))
        else:
            user32.AppendMenuW(menu, MF_STRING | MF_GRAYED, CMD_TOGGLE_REC, t("menu_saving_video"))
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, CMD_OPEN_DIR, t("menu_open_dir"))
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, CMD_EXIT, t("menu_exit", qinglu=t("app_name"), app=t("app_name")))
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self.hwnd)
        user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_BOTTOMALIGN | TPM_LEFTALIGN, pt.x, pt.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, 0, 0, 0)
        user32.DestroyMenu(menu)

    def _show_window(self) -> None:
        if not self.hwnd:
            return
        self._bring_to_front()

    def _bring_to_front(self) -> None:
        hwnd = self.hwnd
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.ShowWindow(hwnd, SW_SHOW)
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW | SWP_NOACTIVATE)
        user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        user32.SetFocus(hwnd)
        self._invalidate()

    def _hide_window(self) -> None:
        if self.capture_hk:
            self._cancel_hotkey_capture()
        if self._donate_open:
            self._close_donate()
        user32.ShowWindow(self.hwnd, SW_HIDE)

    def _toggle_window(self) -> None:
        if user32.IsWindowVisible(self.hwnd) and user32.GetForegroundWindow() == self.hwnd and not user32.IsIconic(self.hwnd):
            log.info("快捷键隐藏窗口")
            self._hide_window()
        else:
            log.info("快捷键呼出窗口")
            self._show_window()

    def _hide_to_tray_with_hint(self) -> None:
        log.info("隐藏到托盘")
        self._hide_window()
        if not self._cfg.tray_hint_shown:
            show_txt = t("balloon_show_hotkey", key=display_combo(self._cfg.show_hotkey))
            if "show" in self.hotkey_errors:
                show_txt = t("balloon_show_click")
            rec_txt = t("balloon_record_hotkey", key=display_combo(self._cfg.record_hotkey))
            if "record" in self.hotkey_errors:
                rec_txt = t("balloon_record_tray")
            if self.tray:
                self.tray.balloon(t("balloon_tray_hint", app=t("app_name")), f"{show_txt} {rec_txt}", self._tray_tooltip())
            try:
                self._cfg = self.store.update(tray_hint_shown=True)
            except Exception:
                pass

    # ------------------------------------------------------------------ 退出与清理
    def _quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._cancel_hotkey_capture()
        self._hide_overlay()
        user32.ShowWindow(self.hwnd, SW_HIDE)
        if self.tray:
            self.tray.remove()
        if self.recorder.is_active:
            try:
                self.recorder.stop()
                self.recorder.wait_idle(12)
            except Exception:
                log.exception("退出前停止录制失败")
        self.hotkeys.unregister_all()
        user32.DestroyWindow(self.hwnd)

    def _on_destroy(self) -> None:
        self._kill_tick_timer()
        if self.tray:
            self.tray.remove()
            self.tray = None
        self.hotkeys.unregister_all()
        try:
            for font in self._fonts.values():
                gdi32.DeleteObject(font)
            self._fonts.clear()
            if self._edit_bg_brush:
                gdi32.DeleteObject(self._edit_bg_brush)
                self._edit_bg_brush = 0
        except Exception:
            pass
        if self.overlay is not None:
            try:
                self.overlay.destroy()
            except Exception:
                log.exception("销毁悬浮窗失败")
            self.overlay = None
        user32.PostQuitMessage(0)

    def run(self) -> int:
        msg = wt.MSG()
        while True:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret <= 0:
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        return int(msg.wParam)


def key_name_safe(vk: int) -> str:
    from .hotkeys import key_name

    return key_name(vk)
