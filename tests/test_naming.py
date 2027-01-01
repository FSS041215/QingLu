"""文件重命名逻辑测试：名称规整与同目录改名。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qinglu.naming import MAX_BASE_CHARS, normalize_output_name, rename_output  # noqa: E402


@pytest.mark.parametrize(
    "text, expected",
    [
        ("我的演示", "我的演示.mp4"),
        ("  demo video  ", "demo video.mp4"),
        ("demo.MP4", "demo.mp4"),
        ("report.2027.mp4", "report.2027.mp4"),
        ('"quoted name"', "quoted name.mp4"),
        ("C:\\Users\\someone\\视频\\clip", "clip.mp4"),
        ("a/b/c.mp4", "c.mp4"),
        ("name...", "name.mp4"),
        ("第一版 终稿", "第一版 终稿.mp4"),
    ],
)
def test_normalize_ok(text, expected):
    assert normalize_output_name(text) == expected


def test_normalize_custom_ext():
    assert normalize_output_name("clip", ext=".mkv") == "clip.mkv"


@pytest.mark.parametrize(
    "bad",
    ["", "   ", "...", " . ", "a<b", 'a"b', "a|b", "a?b", "a*b", "a:b", "CON", "con", "aux.mp4", "COM1", "lpt9", "a\x01b", "x" * (MAX_BASE_CHARS + 1)],
)
def test_normalize_rejects(bad):
    with pytest.raises(ValueError):
        normalize_output_name(bad)


def test_normalize_max_len_ok():
    name = "x" * MAX_BASE_CHARS
    assert normalize_output_name(name) == name + ".mp4"


def test_rename_output_basic(tmp_path):
    src = tmp_path / "录屏_20270101_101010.mp4"
    src.write_bytes(b"video-data")
    dst = rename_output(src, "旅行记录")
    assert dst == tmp_path / "旅行记录.mp4"
    assert dst.is_file() and dst.read_bytes() == b"video-data"
    assert not src.exists()


def test_rename_output_unchanged_and_normalized(tmp_path):
    src = tmp_path / "demo.mp4"
    src.write_bytes(b"x")
    # 输入仅缺扩展名/带空白：规整后与原名一致 → 返回原路径且文件不动
    assert rename_output(src, "  demo ") == src
    assert src.is_file()


def test_rename_output_case_only(tmp_path):
    src = tmp_path / "clip.mp4"
    src.write_bytes(b"v")
    dst = rename_output(src, "CLIP.MP4")
    assert dst.name == "CLIP.mp4" and dst.is_file()
    assert dst.read_bytes() == b"v"


def test_rename_output_collision(tmp_path):
    src = tmp_path / "a.mp4"
    other = tmp_path / "b.mp4"
    src.write_bytes(b"a")
    other.write_bytes(b"b")
    with pytest.raises(FileExistsError) as ei:
        rename_output(src, "b")
    assert ei.value.args[0] == "b.mp4"
    assert src.read_bytes() == b"a" and other.read_bytes() == b"b"


def test_rename_output_invalid_name_keeps_file(tmp_path):
    src = tmp_path / "a.mp4"
    src.write_bytes(b"a")
    with pytest.raises(ValueError):
        rename_output(src, "bad:name")
    assert src.exists()


def test_rename_output_missing_source(tmp_path):
    with pytest.raises(OSError):
        rename_output(tmp_path / "missing.mp4", "new")
