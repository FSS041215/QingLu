"""录制输出文件的重命名辅助：文件名校验与同目录内改名（纯逻辑，可单测）。"""
from __future__ import annotations

import os
from pathlib import Path

INVALID_CHARS = set('<>:"/\\|?*')
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
MAX_BASE_CHARS = 120


def normalize_output_name(text: str, ext: str = ".mp4") -> str:
    """把用户输入规整为合法的输出文件名（含扩展名）。

    - 去掉首尾空白与引号、只保留文件名部分（误粘贴路径时取最后一段）；
    - 无论是否带扩展名，最终统一为 ext（默认 .mp4）；
    - 去掉末尾的空格和点（Windows 不允许）；
    - 非法字符 / 系统保留名 / 空名称 / 过长 抛出 ValueError（中文原因）。
    """
    raw = (text or "").strip().strip('"')
    if not raw:
        raise ValueError("文件名不能为空")
    raw = raw.replace("\\", "/").split("/")[-1]
    base = raw
    suffix = ext.lower()
    if base.lower().endswith(suffix):
        base = base[: -len(suffix)]
    base = base.rstrip(" .")
    if not base or not base.strip():
        raise ValueError("文件名不能为空")
    if any(ord(ch) < 32 or ch in INVALID_CHARS for ch in base):
        raise ValueError('文件名不能包含 \\ / : * ? " < > | 等字符')
    if base.upper() in RESERVED_NAMES:
        raise ValueError("该名称是系统保留名，请换一个")
    if len(base) > MAX_BASE_CHARS:
        raise ValueError(f"文件名过长（最多 {MAX_BASE_CHARS} 个字符）")
    return base + ext


def rename_output(path: str | Path, new_name: str, ext: str = ".mp4") -> Path:
    """把同目录下的视频文件重命名为 new_name。

    - 名称未变化（仅大小写不同也算变化）时直接返回原路径；
    - 目标文件已存在（非自身）抛 FileExistsError；
    - 其它系统错误原样抛出 OSError，由调用方给出中文提示。
    """
    src = Path(path)
    final_name = normalize_output_name(new_name, ext)
    if final_name == src.name:
        return src
    dst = src.with_name(final_name)
    if dst.exists():
        try:
            same = os.path.samefile(src, dst)
        except OSError:
            same = False
        if not same:
            raise FileExistsError(final_name)
    os.replace(src, dst)
    return dst
