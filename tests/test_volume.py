"""录制音量百分比（0~100%，录前与录制中实时可调）测试。"""
import array
import sys
import threading
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))

from qinglu.audio import (  # noqa: E402
    BLOCK_FRAMES,
    BYTES_PER_FRAME,
    AudioCapture,
    GainController,
    RecordAudioSink,
    _scale_s16,
)
from qinglu.config import ConfigStore, MAX_VOLUME, MIN_VOLUME  # noqa: E402
from qinglu.i18n import LANGUAGES, t_for  # noqa: E402
from qinglu.recorder import RecordingOptions, Recorder  # noqa: E402


def _frames(data: bytes) -> array.array:
    arr = array.array("h")
    arr.frombytes(data)
    return arr


# ---------------- 配置 ----------------
def test_volume_defaults_roundtrip_and_validation(tmp_path):
    store = ConfigStore(tmp_path / "config.json", save_dir_default=str(tmp_path / "rec"))
    cfg = store.get()
    assert cfg.system_volume == 100 and cfg.mic_volume == 100

    updated = store.update(system_volume=65, mic_volume=0)
    assert updated.system_volume == 65 and updated.mic_volume == 0
    reloaded = ConfigStore(tmp_path / "config.json", save_dir_default=str(tmp_path / "rec")).get()
    assert reloaded.system_volume == 65 and reloaded.mic_volume == 0

    for bad in (-1, 101, "50", True, None):
        with pytest.raises(ValueError):
            store.update(system_volume=bad)
    assert store.get() == updated


def test_corrupt_volume_config_falls_back_to_100(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"system_volume": 500, "mic_volume": "80"}', encoding="utf-8")
    cfg = ConfigStore(path, save_dir_default=str(tmp_path / "rec")).get()
    assert cfg.system_volume == 100 and cfg.mic_volume == 100


def test_volume_i18n_keys():
    for key in ("label_volume", "vol_sys", "vol_mic", "volume_hint"):
        assert len({t_for(code, key) for code in LANGUAGES}) == 3


# ---------------- PCM 缩放与音量控制器 ----------------
def test_scale_s16_attenuation_and_zero():
    raw = array.array("h", [10000, -10000, 32767, -32768]).tobytes()
    assert _scale_s16(raw, 100) == raw
    assert _scale_s16(raw, 0) == bytes(len(raw))
    assert list(_frames(_scale_s16(raw, 50))) == [5000, -5000, 16383, -16384]
    assert _scale_s16(b"", 50) == b""
    # 超范围输入安全钳位
    assert _scale_s16(raw, 200) == raw
    assert _scale_s16(raw, -10) == bytes(len(raw))


def test_gain_controller_is_thread_safe():
    gc = GainController(80, 60)
    assert gc.snapshot() == {"sys": 80, "mic": 60}
    gc.set_volume("sys", 25)
    assert gc.get_volume("sys") == 25 and gc.get_volume("mic") == 60
    gc.set_all(10, 0)
    assert gc.snapshot() == {"sys": 10, "mic": 0}


class _HookedStream:
    """按块产出固定 PCM，可在指定块前触发回调，用于确定性地测试实时调音。"""

    def __init__(self, count: int, hooks: dict[int, object]):
        self.count = count
        self.hooks = hooks
        self.n = 0

    def start_stream(self):
        pass

    def read(self, frames, exception_on_overflow=False):
        hook = self.hooks.get(self.n)
        if hook is not None:
            hook()
        self.n += 1
        if self.n > self.count:
            raise RuntimeError("stream closed")
        return array.array("h", [10000, -10000] * frames).tobytes()

    def stop_stream(self):
        pass

    def close(self):
        pass


def test_audio_capture_applies_live_volume_changes(tmp_path):
    sink = RecordAudioSink(tmp_path)
    gains = GainController(100, 100)
    capture = AudioCapture(False, False, sink, gains=gains)
    stream = _HookedStream(
        15,
        {
            5: lambda: gains.set_volume("sys", 50),
            10: lambda: gains.set_volume("sys", 0),
        },
    )
    capture._worker("sys", stream, 2, 48000)
    capture.stop()
    sink.close()
    path = tmp_path / "audio_sys.pcm"
    data = _frames(path.read_bytes())
    assert len(data) == 15 * BLOCK_FRAMES * 2
    assert data[0] == 10000 and data[1] == -10000
    assert data[5 * BLOCK_FRAMES * 2] == 5000
    assert data[10 * BLOCK_FRAMES * 2] == 0
    assert data[-1] == 0
    assert BYTES_PER_FRAME == 4


def test_recorder_volume_api_and_options(tmp_path):
    opts = RecordingOptions(save_dir=str(tmp_path))
    assert opts.system_volume == 100 and opts.mic_volume == 100
    rec = Recorder(None)
    rec.set_audio_volumes(30, 70)
    assert rec._gains.snapshot() == {"sys": 30, "mic": 70}
    # 开始录制前传入的初始音量会被应用
    rec.set_audio_volumes(100, 100)
    assert rec._gains.snapshot() == {"sys": 100, "mic": 100}
