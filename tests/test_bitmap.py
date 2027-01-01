"""赞赏码等压缩位图资源的读取测试。"""
import struct
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qinglu.bitmap import load_zimage  # noqa: E402

ASSET = Path(__file__).resolve().parents[1] / "assets" / "donate.zrgb"


def test_donate_asset_exists_and_decodes():
    assert ASSET.is_file(), "缺少赞赏码资源 assets/donate.zrgb"
    img = load_zimage(ASSET)
    assert img.width == img.height == 516
    assert len(img._buf) == 516 * 516 * 3


def test_zimage_rejects_bad_size():
    from qinglu.bitmap import ZImage

    with pytest.raises(ValueError):
        ZImage(0, 10, b"")
    with pytest.raises(ValueError):
        ZImage(2, 2, b"\x00" * 11)


def test_load_rejects_truncated(tmp_path):
    bad = tmp_path / "bad.zrgb"
    bad.write_bytes(b"\x01")
    with pytest.raises(ValueError):
        load_zimage(bad)
    bad.write_bytes(struct.pack("<II", 4, 4) + zlib.compress(b"\x00" * 10))
    with pytest.raises(ValueError):
        load_zimage(bad)
