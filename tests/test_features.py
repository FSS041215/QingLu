"""新功能测试：悬浮窗/即时回放/系统声音与麦克风采集。"""
import array
import subprocess
import sys
import time
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))

from qinglu.audio import (  # noqa: E402
    BYTES_PER_FRAME,
    AudioCapture,
    AudioError,
    RecordAudioSink,
    RingAudioSink,
    _resample_s16_stereo,
    _to_stereo_s16,
    mix_pcm_to_raw,
    probe_duration,
    write_pcm_mkv,
)
from qinglu.config import (  # noqa: E402
    ConfigStore,
    MAX_REPLAY,
    MIN_REPLAY,
    QUALITY_PRESETS,
    REPLAY_PRESETS,
)
from qinglu.recorder import (  # noqa: E402
    RecordingOptions,
    Recorder,
    RecorderState,
    build_replay_command,
    find_ffmpeg,
    segment_count_for,
)


def _stereo(value: int, frames: int) -> bytes:
    arr = array.array("h", [value]) * (frames * 2)
    return arr.tobytes()


def _sample_bytes(data: bytes) -> array.array:
    arr = array.array("h")
    arr.frombytes(data)
    return arr


# ---------------- 配置：新字段 ----------------
def test_config_new_defaults_and_roundtrip(tmp_path):
    store = ConfigStore(tmp_path / "config.json", save_dir_default=str(tmp_path / "rec"))
    cfg = store.get()
    assert cfg.replay_hotkey == "Ctrl+Alt+F8"
    assert cfg.replay_seconds == 180
    assert cfg.capture_system is False and cfg.capture_mic is False
    assert cfg.show_overlay is True
    assert (cfg.overlay_x, cfg.overlay_y) == (-1, -1)

    updated = store.update(
        replay_hotkey=" ctrl + shift + f8 ",
        replay_seconds=300,
        capture_system=True,
        capture_mic=True,
        show_overlay=False,
        overlay_x=120,
        overlay_y=80,
    )
    assert updated.replay_hotkey == "Ctrl+Shift+F8"
    assert updated.replay_seconds == 300
    reloaded = ConfigStore(tmp_path / "config.json", save_dir_default=str(tmp_path / "rec")).get()
    assert reloaded == updated
    assert reloaded.capture_system and reloaded.capture_mic and reloaded.show_overlay is False
    assert (reloaded.overlay_x, reloaded.overlay_y) == (120, 80)


def test_config_rejects_bad_new_values(tmp_path):
    store = ConfigStore(tmp_path / "config.json", save_dir_default=str(tmp_path / "rec"))
    before = store.get()
    with pytest.raises(ValueError):
        store.update(replay_seconds=MIN_REPLAY - 1)
    with pytest.raises(ValueError):
        store.update(replay_seconds=MAX_REPLAY + 1)
    with pytest.raises(ValueError):
        store.update(replay_seconds="60")
    with pytest.raises(ValueError):
        store.update(replay_seconds=True)
    with pytest.raises(ValueError):
        store.update(replay_hotkey="Ctrl+Alt")
    with pytest.raises(ValueError):
        store.update(overlay_x="top")
    with pytest.raises(ValueError):
        store.update(overlay_x=99999)
    with pytest.raises(ValueError):
        store.update(capture_system=1)
    with pytest.raises(ValueError):
        store.update(show_overlay="yes")
    assert store.get() == before


def test_replay_presets_and_corrupt_replay_fields(tmp_path):
    assert REPLAY_PRESETS == (60, 180, 300, 600)
    path = tmp_path / "config.json"
    path.write_text('{"replay_seconds": 5, "replay_hotkey": "bad", "capture_mic": "x"}', encoding="utf-8")
    cfg = ConfigStore(path, save_dir_default=str(tmp_path / "rec")).get()
    assert cfg.replay_seconds == 180
    assert cfg.replay_hotkey == "Ctrl+Alt+F8"
    assert cfg.capture_mic is False


# ---------------- 音频：格式规整与重采样 ----------------
def test_to_stereo_s16_mono_duplicates_both_channels():
    mono = array.array("h", [100, -200, 300]).tobytes()
    out = _sample_bytes(_to_stereo_s16(mono, 1))
    assert list(out) == [100, 100, -200, -200, 300, 300]


def test_to_stereo_s16_multichannel_keeps_first_two():
    # 4 声道交错：帧1 (1,2,3,4) 帧2 (5,6,7,8)
    raw = array.array("h", [1, 2, 3, 4, 5, 6, 7, 8]).tobytes()
    out = _sample_bytes(_to_stereo_s16(raw, 4))
    assert list(out) == [1, 2, 5, 6]
    assert _to_stereo_s16(b"\x01\x00\x02\x00", 2) == b"\x01\x00\x02\x00"


def test_resample_s16_stereo_length():
    pcm = _stereo(1000, 44100)
    assert _resample_s16_stereo(pcm, 48000) == pcm
    out = _resample_s16_stereo(pcm, 44100, 48000)
    frames = len(out) // BYTES_PER_FRAME
    assert abs(frames - 48000) <= 2
    # 直流信号重采样后幅值保持
    arr = _sample_bytes(out)
    assert all(abs(v - 1000) <= 1 for v in arr[2:-2])


# ---------------- 音频：混音、封装、合并 ----------------
def test_mix_pcm_to_raw_mixes_and_pads(tmp_path):
    a = tmp_path / "a.pcm"
    b = tmp_path / "b.pcm"
    a.write_bytes(_stereo(1000, 48000))
    b.write_bytes(_stereo(2000, 24000))
    out = tmp_path / "mix.pcm"
    written = mix_pcm_to_raw([a, b], out, target_frames=48000 + 12000)
    assert written == 60000
    mix = _sample_bytes(out.read_bytes())
    assert len(mix) == 60000 * 2
    # 前 0.5 秒两路叠加
    assert mix[0] == 3000 and mix[1] == 3000
    # 0.5~1 秒只有 a
    assert mix[24000 * 2] == 1000
    # 1 秒以后补静音
    assert mix[48000 * 2] == 0


def test_mix_pcm_to_raw_clamps_and_skips(tmp_path):
    a = tmp_path / "a.pcm"
    b = tmp_path / "b.pcm"
    a.write_bytes(_stereo(30000, 48000))
    b.write_bytes(_stereo(30000, 48000))
    out = tmp_path / "mix.pcm"
    assert mix_pcm_to_raw([a, b], out, skip_frames=24000, target_frames=24000) == 24000
    mix = _sample_bytes(out.read_bytes())
    assert mix[0] == 32767  # 钳位，不溢出回绕


def test_mix_pcm_to_raw_empty_sources(tmp_path):
    out = tmp_path / "empty.pcm"
    assert mix_pcm_to_raw([], out) == 0
    assert out.read_bytes() == b""


FFMPEG = find_ffmpeg()


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not found")
def test_write_pcm_mkv_and_probe(tmp_path):
    raw = tmp_path / "a.pcm"
    raw.write_bytes(_stereo(500, 48000 * 2))  # 2 秒
    mkv = tmp_path / "a.mkv"
    written = write_pcm_mkv(raw, mkv, total_frames=96000)
    assert written == 96000
    assert mkv.is_file() and mkv.stat().st_size > 96000 * 4
    dur = probe_duration(FFMPEG, mkv)
    assert dur is not None and abs(dur - 2.0) < 0.15


# ---------------- 音频：临时文件 / 环形分片 ----------------
def test_record_audio_sink(tmp_path):
    sink = RecordAudioSink(tmp_path / "t")
    sink.write("sys", _stereo(10, 480))
    sink.write("mic", _stereo(20, 960))
    sink.write("sys", _stereo(10, 480))
    sink.close()
    sources = {src: (path, frames) for src, path, frames in sink.sources()}
    assert sources["sys"][1] == 960 and sources["mic"][1] == 960
    assert sources["sys"][0].stat().st_size == 960 * BYTES_PER_FRAME


def test_ring_audio_sink_chunks_and_slice(tmp_path):
    ring = RingAudioSink(tmp_path / "buf", keep_seconds=60)
    chunk_frames = 96000
    ring.write("mic", _stereo(100, chunk_frames))
    ring.write("mic", _stereo(200, chunk_frames))
    ring.write("mic", _stereo(300, 48000))
    chunks = ring.snapshot_chunks()["mic"]
    assert len(chunks) == 3
    assert [c[3] for c in chunks] == [96000, 96000, 48000]
    assert all(c[2].is_file() for c in chunks)
    # 取最新 1 秒：应全部是第三块（值 300）
    sl = _sample_bytes(ring.read_slice("mic", end_epoch=time.time() + 100, seconds=1.0, target_frames=48000))
    assert len(sl) == 48000 * 2
    assert set(sl) == {300}
    # 取最近 2 秒：1 秒值 200 + 1 秒值 300
    sl2 = _sample_bytes(ring.read_slice("mic", end_epoch=time.time() + 100, seconds=2.0, target_frames=96000))
    assert len(sl2) == 96000 * 2
    assert sl2[0] == 200 and sl2[-1] == 300
    assert ring.read_slice("sys", end_epoch=time.time(), seconds=1.0) == b""
    ring.close()


def test_audio_capture_without_selected_source_is_noop(tmp_path):
    capture = AudioCapture(False, False, RecordAudioSink(tmp_path))
    capture.start()  # 两路都没选：不打开设备、不开线程
    assert capture.active is False
    assert capture.started_at is None
    capture.stop()


# ---------------- 回放命令与环形缓冲 ----------------
def test_segment_count_and_replay_command():
    assert segment_count_for(60) == 32
    assert segment_count_for(15) == 10
    opts = RecordingOptions(save_dir="E:/x", quality="smooth", replay_seconds=180)
    cmd = build_replay_command("ffmpeg.exe", QUALITY_PRESETS["smooth"], opts, "E:/x/.qinglu_replay")
    joined = " ".join(cmd)
    assert "-f segment" in joined
    assert "-segment_time 2" in joined
    assert f"-segment_wrap {segment_count_for(180)}" in joined
    assert "seg_%03d.mp4" in cmd[-1].replace("\\", "/")
    assert "ddagrab=0" in joined and "libx264" in joined
    assert "-threads 2" in joined
    assert "-an" in cmd  # 音频由 Python 单独采集


# ---------------- 回放端到端（真实 ffmpeg） ----------------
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


def _wait_state(rec, target, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        snap = rec.snapshot()
        if snap.state == target:
            return snap
        time.sleep(0.05)
    raise AssertionError(f"state {rec.snapshot().state} != {target}")


def test_live_replay_mode_save_and_stop(live_recorder):
    rec, events, tmp_path = live_recorder
    out_cfg = RecordingOptions(save_dir=str(tmp_path), quality="smooth", duration_seconds=0, replay_seconds=30)
    rec.start(out_cfg)
    snap = _wait_state(rec, RecorderState.RECORDING)
    assert snap.mode == "replay" and snap.replay_seconds == 30
    buf = tmp_path / ".qinglu_replay"
    assert buf.is_dir()

    # 回放模式下才开始几秒时保存应提示缓冲不完整
    saved = None
    deadline = time.monotonic() + 12.0
    first_error = None
    while time.monotonic() < deadline:
        if rec.save_replay():
            # 等保存线程结束
            end = time.monotonic() + 20.0
            while time.monotonic() < end:
                snap = rec.snapshot()
                if snap.saved_kind == "replay" or snap.save_error:
                    break
                time.sleep(0.05)
            snap = rec.snapshot()
            if snap.saved_kind == "replay":
                saved = snap
                break
            first_error = first_error or snap.save_error
        time.sleep(0.75)
    assert saved is not None, f"回放保存失败：{first_error}"
    assert saved.saved_path and Path(saved.saved_path).is_file()
    assert Path(saved.saved_path).name.startswith("回放_")
    assert saved.saved_elapsed and saved.saved_elapsed > 0.5
    assert saved.saved_size > 1000
    # 保存后缓冲继续
    assert rec.is_active and rec.snapshot().state == RecorderState.RECORDING
    assert any(p.name.startswith("seg_") for p in buf.glob("seg_*.mp4"))

    rec.stop()
    assert rec.wait_idle(20)
    final = rec.snapshot()
    assert final.state == RecorderState.IDLE and final.error is None, final.error
    assert final.mode == "replay"
    assert not buf.exists(), "结束回放后应清除缓冲目录"


def test_replay_save_before_buffer_ready_reports_error(live_recorder):
    rec, events, tmp_path = live_recorder
    rec.start(RecordingOptions(save_dir=str(tmp_path), quality="smooth", replay_seconds=30))
    _wait_state(rec, RecorderState.RECORDING)
    assert rec.save_replay() is True
    end = time.monotonic() + 10.0
    while time.monotonic() < end:
        snap = rec.snapshot()
        if snap.save_error or snap.saved_kind:
            break
        time.sleep(0.05)
    snap = rec.snapshot()
    assert snap.saved_kind != "replay"
    assert snap.save_error and "缓冲" in snap.save_error


def test_live_recording_with_system_audio(live_recorder):
    rec, events, tmp_path = live_recorder
    try:
        rec.start(
            RecordingOptions(
                save_dir=str(tmp_path), quality="smooth", duration_seconds=2, draw_mouse=True, system_audio=True
            )
        )
    except AudioError as exc:  # 设备缺失环境跳过
        pytest.skip(f"无音频设备：{exc}")
    snap = _wait_state(rec, RecorderState.RECORDING, timeout=12)
    assert snap.state == RecorderState.RECORDING
    assert rec.wait_idle(20)
    snap = rec.snapshot()
    if snap.error and "音频" in (snap.error or "") or "设备" in (snap.error or ""):
        pytest.skip(f"音频设备不可用：{snap.error}")
    assert snap.error is None, snap.error
    assert snap.saved_kind == "record"
    out = Path(snap.saved_path)
    assert out.is_file() and out.name.startswith("录屏_")
    info = subprocess.run([FFMPEG, "-hide_banner", "-i", str(out)], capture_output=True, text=True, timeout=30).stderr
    assert "Video: h264" in info
    assert "Audio: aac" in info and "48000 Hz" in info and "stereo" in info
    # 不应残留临时音频目录
    assert list(tmp_path.glob(".ql_*")) == []
