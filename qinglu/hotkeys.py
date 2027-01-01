"""全局快捷键：解析 / 规范化 / RegisterHotKey 注册。

只依赖 ctypes 调用 user32，不引入第三方库。
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

ERROR_HOTKEY_ALREADY_REGISTERED = 1409

user32 = ctypes.WinDLL("user32", use_last_error=True)

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetKeyState.argtypes = [ctypes.c_int]
user32.GetKeyState.restype = ctypes.c_short


class HotkeyError(ValueError):
    """快捷键非法或被占用。"""


# Windows 虚拟键码 -> 配置中的规范名称
VK_NAMES: dict[int, str] = {}
for _i in range(26):
    VK_NAMES[0x41 + _i] = chr(0x41 + _i)
for _i in range(10):
    VK_NAMES[0x30 + _i] = str(_i)
for _i in range(24):
    VK_NAMES[0x70 + _i] = f"F{_i + 1}"

VK_NAMES.update(
    {
        0x20: "Space",
        0x09: "Tab",
        0x2D: "Insert",
        0x2E: "Delete",
        0x24: "Home",
        0x23: "End",
        0x21: "PageUp",
        0x22: "PageDown",
        0x25: "Left",
        0x26: "Up",
        0x27: "Right",
        0x28: "Down",
        0xBA: "Semicolon",
        0xBB: "Equal",
        0xBC: "Comma",
        0xBD: "Minus",
        0xBE: "Period",
        0xBF: "Slash",
        0xC0: "Backquote",
        0xDB: "BracketLeft",
        0xDC: "Backslash",
        0xDD: "BracketRight",
        0xDE: "Quote",
    }
)

NAME_TO_VK: dict[str, int] = {name.upper(): vk for vk, name in VK_NAMES.items()}

# 界面展示时把 OEM 键名换成更直观的符号
DISPLAY_KEY = {
    "Semicolon": ";",
    "Equal": "=",
    "Comma": ",",
    "Minus": "-",
    "Period": ".",
    "Slash": "/",
    "Backquote": "`",
    "BracketLeft": "[",
    "Backslash": "\\",
    "BracketRight": "]",
    "Quote": "'",
}

MODIFIER_ORDER = (
    ("Ctrl", MOD_CONTROL),
    ("Alt", MOD_ALT),
    ("Shift", MOD_SHIFT),
    ("Win", MOD_WIN),
)

MODIFIER_VKS = {0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5}


def is_f_key(vk: int) -> bool:
    return 0x70 <= vk <= 0x87


def is_modifier_vk(vk: int) -> bool:
    return vk in MODIFIER_VKS


def key_name(vk: int) -> str:
    try:
        return VK_NAMES[vk]
    except KeyError as exc:
        raise HotkeyError("仅支持字母、数字、F1~F24、方向键及常用符号键") from exc


def format_combo(mods: int, vk: int) -> str:
    parts = [name for name, bit in MODIFIER_ORDER if mods & bit]
    parts.append(key_name(vk))
    return "+".join(parts)


def parse_combo(text: str) -> tuple[int, int]:
    """解析快捷键字符串，返回 (修饰键掩码, 虚拟键码)。非法时抛 HotkeyError。"""
    if not isinstance(text, str) or not text.strip():
        raise HotkeyError("快捷键不能为空")
    mods = 0
    vk: int | None = None
    seen_mods: set[str] = set()
    tokens = [t.strip() for t in text.split("+")]
    if any(not t for t in tokens):
        raise HotkeyError("快捷键格式不正确")
    for token in tokens:
        low = token.lower()
        mod_name = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win", "windows": "Win", "meta": "Win"}.get(low)
        if mod_name:
            if mod_name in seen_mods:
                raise HotkeyError("快捷键中存在重复的修饰键")
            seen_mods.add(mod_name)
            mods |= dict(MODIFIER_ORDER)[mod_name]
            continue
        name = NAME_TO_VK.get(token.upper())
        if name is None:
            # 允许直接写符号
            symbol_map = {v: k for k, v in DISPLAY_KEY.items()}
            pretty = symbol_map.get(token)
            name = NAME_TO_VK.get(pretty.upper()) if pretty else None
        if name is None:
            raise HotkeyError(f"不支持的按键：{token}")
        if vk is not None:
            raise HotkeyError("一个快捷键只能包含一个主按键")
        vk = name
    if vk is None:
        raise HotkeyError("快捷键必须包含一个主按键")
    if mods == 0 and not is_f_key(vk):
        raise HotkeyError("除 F1~F24 外，快捷键需至少包含 Ctrl / Alt / Shift / Win 之一")
    return mods, vk


def normalize_combo(text: str) -> str:
    mods, vk = parse_combo(text)
    return format_combo(mods, vk)


def display_combo(text: str) -> str:
    """用于界面展示：'Ctrl+Alt+F9' -> 'Ctrl + Alt + F9'。"""
    try:
        mods, vk = parse_combo(text)
    except HotkeyError:
        return text
    parts = [name for name, bit in MODIFIER_ORDER if mods & bit]
    name = key_name(vk)
    parts.append(DISPLAY_KEY.get(name, name))
    return " + ".join(parts)


def pressed_modifiers() -> int:
    """读取当前物理按下的修饰键（用于快捷键捕获）。"""
    mods = 0
    if user32.GetKeyState(0x11) & 0x8000:  # VK_CONTROL
        mods |= MOD_CONTROL
    if user32.GetKeyState(0x12) & 0x8000:  # VK_MENU
        mods |= MOD_ALT
    if user32.GetKeyState(0x10) & 0x8000:  # VK_SHIFT
        mods |= MOD_SHIFT
    if (user32.GetKeyState(0x5B) | user32.GetKeyState(0x5C)) & 0x8000:  # LWIN / RWIN
        mods |= MOD_WIN
    return mods


class HotkeyManager:
    """把全局快捷键绑定到指定窗口的 WM_HOTKEY 消息。"""

    def __init__(self, hwnd: int):
        self.hwnd = hwnd
        self._registered: dict[int, str] = {}

    def register(self, hotkey_id: int, combo: str) -> None:
        mods, vk = parse_combo(combo)
        if hotkey_id in self._registered:
            self.unregister(hotkey_id)
        if not user32.RegisterHotKey(self.hwnd, hotkey_id, mods | MOD_NOREPEAT, vk):
            err = ctypes.get_last_error()
            if err == ERROR_HOTKEY_ALREADY_REGISTERED:
                raise HotkeyError(f"快捷键 {display_combo(combo)} 已被其他程序占用，请换一个")
            raise HotkeyError(f"快捷键注册失败（错误码 {err}）")
        self._registered[hotkey_id] = normalize_combo(combo)

    def unregister(self, hotkey_id: int) -> None:
        if hotkey_id in self._registered:
            user32.UnregisterHotKey(self.hwnd, hotkey_id)
            del self._registered[hotkey_id]

    def unregister_all(self) -> None:
        for hotkey_id in list(self._registered):
            self.unregister(hotkey_id)

    def is_registered(self, hotkey_id: int) -> bool:
        return hotkey_id in self._registered

    def registered_combo(self, hotkey_id: int) -> str | None:
        return self._registered.get(hotkey_id)
