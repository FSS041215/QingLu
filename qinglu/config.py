"""配置模型、画质档位与持久化。

配置优先写在程序所在目录（便携模式，E:\\QingLu\\config.json），
若目录不可写则回退到 %APPDATA%\\QingLu\\config.json。
"""
from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
import threading
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from .hotkeys import HotkeyError, parse_combo

log = logging.getLogger(__name__)

MIN_DURATION = 0
MAX_DURATION = 24 * 3600  # 24 小时
MIN_REPLAY = 15
MAX_REPLAY = 3600  # 即时回放最长 1 小时
MIN_VOLUME = 0
MAX_VOLUME = 100  # 音量百分比，仅衰减不放大
REPLAY_PRESETS: tuple[int, ...] = (60, 180, 300, 600)


@dataclass(frozen=True)
class QualityPreset:
    key: str
    title: str
    fps: int
    max_width: int | None  # None 表示保持原始分辨率
    crf: int
    preset: str = "veryfast"


QUALITY_PRESETS: dict[str, QualityPreset] = {
    "smooth": QualityPreset("smooth", "流畅", 15, 1280, 28),
    "standard": QualityPreset("standard", "标准", 24, 1920, 24),
    "high": QualityPreset("high", "高清", 30, None, 21),
    "ultra": QualityPreset("ultra", "超清", 60, None, 18),
}
QUALITY_ORDER: tuple[str, ...] = ("smooth", "standard", "high", "ultra")


@dataclass
class AppConfig:
    version: int = 1
    record_hotkey: str = "Ctrl+Alt+F9"
    replay_hotkey: str = "Ctrl+Alt+F8"
    show_hotkey: str = "Ctrl+Alt+F10"
    duration_seconds: int = 0  # 0 = 不限时长
    replay_seconds: int = 180  # 即时回放时长（秒）
    quality: str = "high"
    save_dir: str = ""
    draw_mouse: bool = True
    hide_on_start: bool = True
    show_on_stop: bool = True
    capture_system: bool = False  # 录制系统声音
    capture_mic: bool = False  # 录制麦克风
    system_volume: int = 100  # 系统声音录制音量百分比 0~100
    mic_volume: int = 100  # 麦克风录制音量百分比 0~100
    show_overlay: bool = True  # 显示录制悬浮窗
    overlay_x: int = -1  # 悬浮窗位置（-1 表示默认顶部居中）
    overlay_y: int = -1
    tray_hint_shown: bool = False
    language: str = "zh-CN"


@dataclass
class ChangeResult:
    config: AppConfig
    error: str | None = None


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """程序所在目录（便携配置、默认录制目录的基准）。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def resource_path(relative: str) -> Path:
    """读取随应用分发的资源（ffmpeg、图标）。"""
    if is_frozen():
        base = Path(getattr(sys, "_MEIPASS", app_dir()))
        return base / relative
    return Path(__file__).resolve().parents[1] / relative


def _dir_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        fd, probe = tempfile.mkstemp(prefix=".ql_probe_", dir=str(path))
        os.close(fd)
        os.unlink(probe)
        return True
    except OSError:
        return False


def config_path() -> Path:
    local = app_dir() / "config.json"
    if _dir_writable(app_dir()):
        return local
    base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    return base / "QingLu" / "config.json"


def log_path() -> Path:
    local = app_dir() / "logs"
    if _dir_writable(log_path_dir()):
        return local / "qinglu.log"
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return base / "QingLu" / "logs" / "qinglu.log"


def log_path_dir() -> Path:
    return app_dir() / "logs"


def default_save_dir() -> str:
    """默认保存到程序目录下的 recordings（程序在 E:，录制文件不会落到 C:）。"""
    return str(app_dir() / "recordings")


def default_config() -> AppConfig:
    return AppConfig(save_dir=default_save_dir())


def _normalize_dir(value: str) -> str:
    text = str(value).strip().strip('"').strip("'")
    if not text:
        return ""
    text = os.path.expandvars(os.path.expanduser(text))
    return os.path.normpath(text)


class ConfigStore:
    """线程安全的 JSON 配置存储，写入采用临时文件 + 原子替换。"""

    def __init__(self, path: Path | str | None = None, save_dir_default: str | None = None):
        self.path = Path(path) if path is not None else config_path()
        self._save_dir_default = save_dir_default or default_save_dir()
        self._lock = threading.Lock()
        self._config = self._load()

    def _defaults(self) -> AppConfig:
        cfg = default_config()
        cfg.save_dir = self._save_dir_default
        return cfg

    def _load(self) -> AppConfig:
        cfg = self._defaults()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cfg
        except (OSError, ValueError, TypeError) as exc:
            log.warning("读取配置失败，使用默认配置：%s", exc)
            return cfg
        if not isinstance(raw, dict):
            return cfg

        def as_bool(key: str, current: bool) -> bool:
            val = raw.get(key, current)
            return val if isinstance(val, bool) else current

        for key in ("record_hotkey", "replay_hotkey", "show_hotkey"):
            val = raw.get(key)
            if isinstance(val, str):
                try:
                    parse_combo(val)
                    setattr(cfg, key, canonical_combo(val))
                except HotkeyError:
                    pass

        val = raw.get("duration_seconds")
        if isinstance(val, int) and not isinstance(val, bool) and MIN_DURATION <= val <= MAX_DURATION:
            cfg.duration_seconds = val

        val = raw.get("replay_seconds")
        if isinstance(val, int) and not isinstance(val, bool) and MIN_REPLAY <= val <= MAX_REPLAY:
            cfg.replay_seconds = val

        val = raw.get("quality")
        if isinstance(val, str) and val in QUALITY_PRESETS:
            cfg.quality = val

        val = raw.get("language")
        if isinstance(val, str) and val in ("zh-CN", "en", "zh-TW"):
            cfg.language = val

        for key in ("system_volume", "mic_volume"):
            val = raw.get(key)
            if isinstance(val, int) and not isinstance(val, bool) and MIN_VOLUME <= val <= MAX_VOLUME:
                setattr(cfg, key, val)

        for key in ("overlay_x", "overlay_y"):
            val = raw.get(key)
            if isinstance(val, int) and not isinstance(val, bool) and -30000 <= val <= 30000:
                setattr(cfg, key, val)

        val = raw.get("save_dir")
        if isinstance(val, str) and _normalize_dir(val):
            cfg.save_dir = _normalize_dir(val)

        for key in ("draw_mouse", "hide_on_start", "show_on_stop", "capture_system", "capture_mic", "show_overlay", "tray_hint_shown"):
            setattr(cfg, key, as_bool(key, getattr(cfg, key)))
        return cfg

    def get(self) -> AppConfig:
        with self._lock:
            return replace(self._config)

    def update(self, **changes: Any) -> AppConfig:
        """校验并保存修改；校验失败抛 ValueError，不修改内存中的配置。"""
        allowed = set(asdict(self._config))
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"未知配置项：{', '.join(sorted(unknown))}")
        with self._lock:
            candidate = replace(self._config)
            for key, value in changes.items():
                if key in ("record_hotkey", "replay_hotkey", "show_hotkey"):
                    if not isinstance(value, str):
                        raise ValueError("快捷键必须是字符串")
                    value = canonical_combo(value)  # 可能抛 HotkeyError(ValueError)
                elif key == "replay_seconds":
                    if isinstance(value, bool) or not isinstance(value, int):
                        raise ValueError("回放时长必须是整数秒")
                    if not (MIN_REPLAY <= value <= MAX_REPLAY):
                        raise ValueError("回放时长需在 15 ~ 3600 秒之间")
                elif key in ("system_volume", "mic_volume"):
                    if isinstance(value, bool) or not isinstance(value, int):
                        raise ValueError("录制音量必须是整数百分比")
                    if not (MIN_VOLUME <= value <= MAX_VOLUME):
                        raise ValueError("录制音量需在 0 ~ 100% 之间")
                elif key in ("overlay_x", "overlay_y"):
                    if isinstance(value, bool) or not isinstance(value, int):
                        raise ValueError("悬浮窗位置必须是整数")
                    if not (-30000 <= value <= 30000):
                        raise ValueError("悬浮窗位置超出范围")
                elif key == "duration_seconds":
                    if isinstance(value, bool) or not isinstance(value, int):
                        raise ValueError("录制时长必须是整数秒")
                    if not (MIN_DURATION <= value <= MAX_DURATION):
                        raise ValueError("录制时长需在 0 ~ 86400 秒之间")
                elif key == "quality":
                    if value not in QUALITY_PRESETS:
                        raise ValueError("未知的画质档位")
                elif key == "language":
                    if value not in ("zh-CN", "en", "zh-TW"):
                        raise ValueError("不支持的语言")
                elif key == "save_dir":
                    value = _normalize_dir(str(value))
                    if not value:
                        raise ValueError("保存位置不能为空")
                elif key in ("draw_mouse", "hide_on_start", "show_on_stop", "capture_system", "capture_mic", "show_overlay", "tray_hint_shown"):
                    if not isinstance(value, bool):
                        raise ValueError(f"{key} 必须是布尔值")
                setattr(candidate, key, value)
            self._write(candidate)
            self._config = candidate
            return replace(candidate)

    def _write(self, cfg: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(cfg), ensure_ascii=False, indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".config_", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise


def canonical_combo(text: str) -> str:
    """规范化快捷键字符串，如 ' alt + ctrl + f9 ' -> 'Ctrl+Alt+F9'。"""
    from .hotkeys import format_combo

    mods, vk = parse_combo(text)
    return format_combo(mods, vk)
