"""应用入口：DPI 感知、单实例、日志、配置与主窗口。"""
from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler

from . import APP_DISPLAY_NAME, __version__
from .config import ConfigStore, app_dir, config_path, log_path
from .recorder import Recorder, find_ffmpeg
from .ui import CLASS_NAME, WM_APP_SHOW, MainWindow
from .win32 import (
    ERROR_ALREADY_EXISTS,
    MB_ICONERROR,
    MB_OK,
    MB_SETFOREGROUND,
    enable_dpi_awareness,
    kernel32,
    ole32,
    user32,
)

log = logging.getLogger("qinglu")

MUTEX_NAME = "Local\\QingLu_SingleInstance_v1"


def setup_logging() -> None:
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=512 * 1024, backupCount=1, encoding="utf-8")
    except Exception:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for old in list(root.handlers):
        root.removeHandler(old)
    root.addHandler(handler)


def show_error_box(title: str, message: str) -> None:
    try:
        user32.MessageBoxW(None, message, title, MB_OK | MB_ICONERROR | MB_SETFOREGROUND)
    except Exception:
        pass


def _install_excepthooks() -> None:
    def handle(exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        log.error("未捕获异常：\n%s", text)

    sys.excepthook = handle

    def thread_handle(args):
        log.error("线程未捕获异常：\n%s", "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))

    threading.excepthook = thread_handle


def main() -> int:
    enable_dpi_awareness()
    setup_logging()
    _install_excepthooks()

    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        existing = user32.FindWindowW(CLASS_NAME, None)
        if existing:
            user32.PostMessageW(existing, WM_APP_SHOW, 0, 0)
        log.info("检测到已有实例，已通知其显示主窗口")
        return 0

    try:
        ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED，供文件夹选择框使用
    except Exception:
        pass

    try:
        store = ConfigStore()
        cfg = store.get()
        ffmpeg = find_ffmpeg()
        log.info(
            "启动 %s v%s | frozen=%s | app_dir=%s | config=%s | save_dir=%s | ffmpeg=%s | log=%s",
            APP_DISPLAY_NAME,
            __version__,
            getattr(sys, "frozen", False),
            app_dir(),
            config_path(),
            cfg.save_dir,
            ffmpeg,
            log_path(),
        )
        try:
            os.makedirs(cfg.save_dir, exist_ok=True)
        except OSError as exc:
            log.warning("无法创建默认保存目录 %s：%s", cfg.save_dir, exc)
        # 清理上次异常退出可能残留的即时回放缓冲目录
        try:
            import shutil
            from pathlib import Path

            stale = Path(cfg.save_dir) / ".qinglu_replay"
            if stale.exists():
                shutil.rmtree(stale, ignore_errors=True)
                log.info("已清理残留的回放缓冲目录：%s", stale)
        except Exception:  # noqa: BLE001
            pass
        if not ffmpeg:
            show_error_box("轻录", "找不到录制组件 ffmpeg.exe，请重新安装或解压完整的应用文件夹。")
            return 1
        recorder = Recorder(ffmpeg)
        window = MainWindow(store, recorder)
        code = window.run()
        log.info("正常退出，代码 %s", code)
        return code
    except Exception as exc:  # noqa: BLE001
        log.exception("启动失败")
        show_error_box("轻录启动失败", f"程序启动时遇到错误：\n{exc}\n\n详细信息已写入日志：\n{log_path()}")
        return 1
    finally:
        try:
            if mutex:
                kernel32.CloseHandle(mutex)
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
