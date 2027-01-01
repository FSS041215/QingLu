"""轻量位图资源：读取随应用分发的压缩 RGB 图像并用 GDI 绘制。

文件格式（.zrgb）：
    前 8 字节：宽度、高度（各为 32 位小端无符号整数）
    其后：zlib 压缩的 BGR 像素（每像素 3 字节，逐行、自上而下；
          与 Windows 24 位 DIB 的通道顺序一致，绘制时无需换通道）

这样无需 Pillow / GDI+ 即可在自绘界面上显示高清图片，同时资源体积很小。
"""
from __future__ import annotations

import ctypes
import struct
import zlib
from pathlib import Path

from .win32 import (
    AC_SRC_OVER,
    BI_RGB,
    BITMAPINFO,
    BITMAPINFOHEADER,
    BLENDFUNCTION,
    DIB_RGB_COLORS,
    HALFTONE,
    SRCCOPY,
    gdi32,
    msimg32,
)

BYTES_PER_PIXEL = 3


class ZImage:
    """解码后的压缩位图，可直接交给 `draw_image` 绘制。"""

    def __init__(self, width: int, height: int, data: bytes):
        if width <= 0 or height <= 0:
            raise ValueError("图片尺寸无效")
        if len(data) != width * height * BYTES_PER_PIXEL:
            raise ValueError("图片像素数据长度不匹配")
        self.width = width
        self.height = height
        self._buf = ctypes.create_string_buffer(data, len(data))

    def _ptr(self):
        return ctypes.cast(self._buf, ctypes.c_void_p)


def load_zimage(path: str | Path) -> ZImage:
    raw = Path(path).read_bytes()
    if len(raw) < 8:
        raise ValueError("位图资源头部不完整")
    width, height = struct.unpack_from("<II", raw, 0)
    data = zlib.decompress(raw[8:])
    return ZImage(width, height, data)


def _make_info(width: int, height: int, top_down: bool = True, bit_count: int = 24) -> BITMAPINFO:
    bi = BITMAPINFO()
    bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.bmiHeader.biWidth = width
    bi.bmiHeader.biHeight = -height if top_down else height
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = bit_count
    bi.bmiHeader.biCompression = BI_RGB
    return bi


def draw_image(hdc, image: ZImage, x: int, y: int, width: int, height: int) -> None:
    """把 24 位 RGB 图像平滑缩放到 (x, y, width, height)（均为物理像素）。"""
    if width <= 0 or height <= 0:
        return
    bi = _make_info(image.width, image.height)
    gdi32.SetStretchBltMode(hdc, HALFTONE)
    gdi32.SetBrushOrgEx(hdc, x, y, None)
    gdi32.StretchDIBits(
        hdc,
        x,
        y,
        width,
        height,
        0,
        0,
        image.width,
        image.height,
        image._ptr(),
        ctypes.byref(bi),
        DIB_RGB_COLORS,
        SRCCOPY,
    )


def dim_rect(hdc, x: int, y: int, width: int, height: int, alpha: int = 104) -> None:
    """用半透明纯黑压暗一块区域（alpha 0~255），用于弹层背后的遮罩。"""
    if width <= 0 or height <= 0:
        return
    bi = _make_info(1, 1, bit_count=32)
    bits = ctypes.c_void_p()
    bmp = gdi32.CreateDIBSection(hdc, ctypes.byref(bi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
    if not bmp:
        return
    mem = gdi32.CreateCompatibleDC(hdc)
    old = gdi32.SelectObject(mem, bmp)
    try:
        if bits:
            ctypes.memset(bits, 0, 4)  # 预乘黑：RGB=0、Alpha=0，仅靠 SourceConstantAlpha 控制
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, max(0, min(255, int(alpha))), 0)
        msimg32.AlphaBlend(hdc, x, y, width, height, mem, 0, 0, 1, 1, blend)
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteDC(mem)
        gdi32.DeleteObject(bmp)
