"""生成黑白极简风格的应用图标 assets/app.ico（空闲）与 assets/rec.ico（录制中）。

设计：苹果式连续圆角（超椭圆）纯黑底 + 纯白图形，无渐变、无高光、无描边阴影。
  - app：白色圆环 + 白色圆点（极简录制符号）
  - rec：白色圆角方块（停止符号）
用法：python tools/make_icons.py
依赖：Pillow（仅构建期使用，运行时不依赖）。
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
S = 2048  # 超采样画布（输出时缩到 256 再生成各尺寸）

SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]

BLACK = (0, 0, 0, 255)
WHITE = (255, 255, 255, 255)
TRANSPARENT = (0, 0, 0, 0)


def squircle_points(size: int, exponent: float = 5.0, steps: int = 1440) -> list[tuple[float, float]]:
    """苹果式连续圆角轮廓：超椭圆 |x|^n + |y|^n = 1。"""
    c = size / 2.0
    power = 2.0 / exponent
    pts = []
    for i in range(steps):
        t = 2.0 * math.pi * i / steps
        ct, st = math.cos(t), math.sin(t)
        x = c + c * math.copysign(abs(ct) ** power, ct)
        y = c + c * math.copysign(abs(st) ** power, st)
        pts.append((x, y))
    return pts


def make_icon(kind: str) -> Image.Image:
    canvas = Image.new("RGBA", (S, S), TRANSPARENT)
    draw = ImageDraw.Draw(canvas)
    draw.polygon(squircle_points(S), fill=BLACK)

    cx = cy = S / 2.0
    if kind == "app":
        # 极简录制符号 ◉：纯白细环 + 纯白圆点
        r_out = S * 0.300
        ring_w = S * 0.060
        draw.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], fill=WHITE)
        r_in = r_out - ring_w
        draw.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill=BLACK)
        dot = S * 0.162
        draw.ellipse([cx - dot, cy - dot, cx + dot, cy + dot], fill=WHITE)
    else:
        # 录制中：纯白圆角方块（停止符号）
        half = S * 0.190
        radius = S * 0.052
        draw.rounded_rectangle([cx - half, cy - half, cx + half, cy + half], radius=radius, fill=WHITE)
    return canvas


def export(kind: str, filename: str) -> None:
    big = make_icon(kind)
    preview = big.resize((256, 256), Image.LANCZOS)
    ASSETS.mkdir(parents=True, exist_ok=True)
    out = ASSETS / filename
    preview.save(out, format="ICO", sizes=[(s, s) for s in SIZES])
    preview.save(ASSETS / filename.replace(".ico", "_preview.png"))
    print("wrote", out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    export("app", "app.ico")
    export("rec", "rec.ico")
