import sys
import time
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))

from qinglu.config import (  # noqa: E402
    ConfigStore,
    QUALITY_PRESETS,
    default_save_dir,
)
from qinglu.hotkeys import (  # noqa: E402
    HotkeyError,
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    display_combo,
    format_combo,
    parse_combo,
)
from qinglu.recorder import (  # noqa: E402
    RecordingOptions,
    Recorder,
    RecorderState,
    build_command,
    find_ffmpeg,
    human_duration,
    human_size,
    output_dimensions,
)


# ---------------- 快捷键 ----------------
@pytest.mark.parametrize(
    "text, expected",
    [
        ("Ctrl+Alt+F9", "Ctrl+Alt+F9"),
        (" alt + ctrl + f9 ", "Ctrl+Alt+F9"),
        ("shift+ctrl+win+a", "Ctrl+Shift+Win+A"),
        ("Ctrl+Alt+Shift+Win+9", "Ctrl+Alt+Shift+Win+9"),
        ("F10", "F10"),
        ("ctrl+space", "Ctrl+Space"),
        ("Ctrl+Alt+Minus", "Ctrl+Alt+Minus"),
    ],
)
def test_parse_and_format(text, expected):
    mods, vk = parse_combo(text)
    assert format_combo(mods, vk) == expected


def test_parse_modifier_bits():
    mods, vk = parse_combo("Ctrl+Alt+F9")
    assert mods == MOD_CONTROL | MOD_ALT
    assert vk == 0x78
    assert parse_combo("Ctrl+Shift+F1")[0] == MOD_CONTROL | MOD_SHIFT


@pytest.mark.parametrize(
    "bad",
    ["", "A", "Ctrl", "Ctrl+Alt", "Ctrl+Alt+A+B", "Foo+Bar", "Ctrl++A", "Ctrl+Alt+Ctrl+A", "Hyper+F9"],
)
def test_parse_invalid(bad):
    with pytest.raises(HotkeyError):
        parse_combo(bad)


def test_display_combo():
    assert display_combo("Ctrl+Alt+F9") == "Ctrl + Alt + F9"
    assert display_combo("Ctrl+Alt+Minus") == "Ctrl + Alt + -"


# ---------------- 输出尺寸与命令 ----------------
def test_output_dimensions():
    assert output_dimensions(2560, 1600, None) == (2560, 1600)
    assert output_dimensions(2560, 1600, 1920) == (1920, 1200)
    assert output_dimensions(2560, 1600, 1280) == (1280, 800)
    assert output_dimensions(1366, 768, 1920) == (1366, 768)
    assert output_dimensions(1366, 768, 1280) == (1280, 720)


def test_build_command():
    opts = RecordingOptions(save_dir="E:/x", quality="standard", duration_seconds=60, draw_mouse=False)
    cmd = build_command("ffmpeg.exe", QUALITY_PRESETS["standard"], opts, "out.mp4")
    joined = " ".join(cmd)
    assert "ddagrab=0:framerate=24:draw_mouse=0" in joined
    assert "min(iw,1920)" in joined
    assert "-t 60" in joined
    assert "libx264" in joined and "-crf 24" in joined
    assert "-threads 2" in joined
    assert cmd[-1] == "out.mp4"

    opts2 = RecordingOptions(save_dir="E:/x", quality="high", duration_seconds=0, draw_mouse=True)
    cmd2 = build_command("ffmpeg.exe", QUALITY_PRESETS["high"], opts2, "out2.mp4")
    assert "-t" not in cmd2
    assert "min(iw,100000)" in " ".join(cmd2)


def test_human_formatters():
    assert human_duration(0) == "00:00"
    assert human_duration(75) == "01:15"
    assert human_duration(3725) == "01:02:05"
    assert human_size(512) == "512 B"
    assert human_size(1536) == "1.5 KB"
    assert human_size(5 * 1024 * 1024) == "5.0 MB"


# ---------------- 配置 ----------------
def test_config_defaults_and_roundtrip(tmp_path):
    store = ConfigStore(tmp_path / "config.json", save_dir_default=str(tmp_path / "rec"))
    cfg = store.get()
    assert cfg.record_hotkey == "Ctrl+Alt+F9"
    assert cfg.show_hotkey == "Ctrl+Alt+F10"
    assert cfg.duration_seconds == 0
    assert cfg.quality == "high"
    assert cfg.save_dir == str(tmp_path / "rec")
    assert store.update(record_hotkey=" shift + ctrl + f8 ", duration_seconds=90, quality="ultra").quality == "ultra"
    reloaded = ConfigStore(tmp_path / "config.json", save_dir_default=str(tmp_path / "rec")).get()
    assert reloaded.record_hotkey == "Ctrl+Shift+F8"
    assert reloaded.duration_seconds == 90
    assert reloaded.quality == "ultra"


def test_config_rejects_bad_values(tmp_path):
    store = ConfigStore(tmp_path / "config.json", save_dir_default=str(tmp_path / "rec"))
    before = store.get()
    with pytest.raises(ValueError):
        store.update(duration_seconds=-1)
    with pytest.raises(ValueError):
        store.update(duration_seconds=86401)
    with pytest.raises(ValueError):
        store.update(quality="8k")
    with pytest.raises(ValueError):
        store.update(record_hotkey="A")
    with pytest.raises(ValueError):
        store.update(save_dir="   ")
    with pytest.raises(ValueError):
        store.update(unknown_key=1)
    assert store.get() == before


def test_config_corrupt_file_falls_back(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    store = ConfigStore(path, save_dir_default=str(tmp_path / "rec"))
    assert store.get().record_hotkey == "Ctrl+Alt+F9"
    path.write_text('{"duration_seconds": "abc", "quality": "bogus", "save_dir": ""}', encoding="utf-8")
    cfg = ConfigStore(path, save_dir_default=str(tmp_path / "rec")).get()
    assert cfg.duration_seconds == 0 and cfg.quality == "high" and cfg.save_dir == str(tmp_path / "rec")


def test_default_save_dir_is_not_on_c_drive():
    # 当前工程在 E 盘，默认录制目录应跟随程序目录
    assert not default_save_dir().lower().startswith("c:")


# ---------------- 录制引擎（真实调用 ffmpeg，较慢） ----------------
FFMPEG = find_ffmpeg()


@pytest.fixture
def live_recorder(tmp_path):
    if not FFMPEG:
        pytest.skip("ffmpeg not found")
    events = []
    rec = Recorder(FFMPEG, on_event=lambda: events.append(rec.snapshot()))
    yield rec, events, tmp_path
    if rec.is_active:
        rec.stop()
        rec.wait_idle(10)


def _wait_state(rec, target, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        snap = rec.snapshot()
        if snap.state == target:
            return snap
        time.sleep(0.05)
    raise AssertionError(f"state {rec.snapshot().state} != {target}")


def test_live_manual_stop(live_recorder):
    rec, events, tmp_path = live_recorder
    out = rec.start(RecordingOptions(save_dir=str(tmp_path), quality="smooth", duration_seconds=0, draw_mouse=True))
    snap = _wait_state(rec, RecorderState.RECORDING)
    assert snap.state == RecorderState.RECORDING
    time.sleep(1.6)
    rec.stop()
    assert rec.wait_idle(12)
    snap = rec.snapshot()
    assert snap.state == RecorderState.IDLE and snap.error is None, snap.error
    assert snap.saved_path == out and Path(out).is_file()
    assert snap.saved_size > 1000
    assert 1.0 < snap.saved_elapsed < 4.0
    assert any(e.state == RecorderState.RECORDING for e in events)


def test_live_auto_stop_by_duration(live_recorder):
    rec, events, tmp_path = live_recorder
    rec.start(RecordingOptions(save_dir=str(tmp_path), quality="smooth", duration_seconds=2, draw_mouse=True))
    _wait_state(rec, RecorderState.RECORDING)
    # 不调用 stop()，等待 ffmpeg 的 -t 2 到时自行退出
    assert rec.wait_idle(12)
    snap = rec.snapshot()
    assert snap.error is None, snap.error
    assert snap.saved_path and Path(snap.saved_path).is_file()
    assert snap.saved_elapsed == pytest.approx(2.0)
    assert snap.saved_size > 1000


def test_live_cancel_during_startup(live_recorder):
    rec, events, tmp_path = live_recorder
    rec.start(RecordingOptions(save_dir=str(tmp_path), quality="smooth", duration_seconds=0))
    rec.stop()  # 立即取消
    assert rec.wait_idle(12)
    snap = rec.snapshot()
    assert snap.state == RecorderState.IDLE
    assert snap.cancelled is True
    assert list(tmp_path.glob("*.mp4")) == []


def test_start_failure_missing_dir(tmp_path):
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("x", encoding="utf-8")
    rec = Recorder(FFMPEG or "missing-ffmpeg")
    with pytest.raises(RuntimeError):
        rec.start(RecordingOptions(save_dir=str(blocker), quality="smooth"))
    rec2 = Recorder(str(tmp_path / "no-such-ffmpeg.exe"))
    with pytest.raises(RuntimeError):
        rec2.start(RecordingOptions(save_dir=str(tmp_path / "rec"), quality="smooth"))
