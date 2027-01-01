"""从赞赏码原图裁出二维码区域，生成随应用分发的压缩位图资源。

用法：
    python tools/make_donate_asset.py <原图路径>

产物：
    assets/donate.zrgb  —— 头部 8 字节（宽、高，各 32 位小端）+ zlib 压缩的 BGR 像素
                          （逐行、自上而下；Windows 24 位 DIB 的原生通道顺序）
    assets/donate_preview.png —— 便于人工核对的预览图（正常 RGB 顺序）
"""
from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"


def find_qr_box(im: Image.Image) -> tuple[int, int, int, int]:
    """找出画面中白色二维码方块的精确边界。"""
    w, h = im.size
    px = im.load()

    def is_white(x: int, y: int) -> bool:
        r, g, b = px[x, y][:3]
        return r > 235 and g > 235 and b > 235

    # 取图像中部的水平/垂直扫描线：二维码白块明显宽于其他白色元素
    mid_y = h // 2
    left = right = None
    for x in range(w):
        if is_white(x, mid_y):
            left = x
            break
    for x in range(w - 1, -1, -1):
        if is_white(x, mid_y):
            right = x
            break
    assert left is not None and right is not None, "未找到二维码白块"

    cx = (left + right) // 2
    top = bottom = None
    for y in range(h):
        if is_white(cx, y):
            top = y
            break
    for y in range(h - 1, -1, -1):
        if is_white(cx, y):
            bottom = y
            break
    assert top is not None and bottom is not None, "未找到二维码白块"
    return left, top, right + 1, bottom + 1


def main() -> int:
    if len(sys.argv) < 2:
        print("请提供赞赏码原图路径")
        return 2
    src = Path(sys.argv[1])
    im = Image.open(src).convert("RGB")
    box = find_qr_box(im)
    print("原图尺寸：", im.size, "二维码白块：", box, "边长：", box[2] - box[0], box[3] - box[1])
    qr = im.crop(box)
    # 统一为正方形并留出很窄的白边，保证缩放时不裁到定位点
    side = max(qr.size)
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(qr, ((side - qr.size[0]) // 2, (side - qr.size[1]) // 2))
    final_side = min(side, 720)
    if final_side != side:
        canvas = canvas.resize((final_side, final_side), Image.LANCZOS)

    ASSETS.mkdir(parents=True, exist_ok=True)
    canvas.save(ASSETS / "donate_preview.png")
    # Windows 24 位 DIB 采用 BGR 字节序，这里直接按 BGR 存储，运行时无需再换通道
    r, g, b = canvas.split()
    raw = Image.merge("RGB", (b, g, r)).tobytes()
    packed = struct.pack("<II", canvas.size[0], canvas.size[1]) + zlib.compress(raw, 9)
    (ASSETS / "donate.zrgb").write_bytes(packed)
    print(f"已生成 donate.zrgb：{canvas.size[0]}x{canvas.size[1]}，{len(packed) / 1024:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
