"""音频采集与封装：WASAPI 环回（系统声音）与麦克风输入，统一为 16bit / 48kHz / 立体声 PCM。

设计要点：
- 采集放在后台线程（PyAudioWPatch / WASAPI），不依赖 numpy；
- 记录模式把各路 PCM 顺序写入临时文件，停止后混合并对齐视频时长；
- 即时回放模式按 2 秒分片环形写入，便于随时截取最近 N 秒；
- 由于随附的精简版 FFmpeg 不支持 wav / 裸 PCM 输入与 amix 滤镜，
  这里用纯 Python 写出最小 Matroska 封装（PCM 轨），再由 FFmpeg 复用视频流并编码 AAC。
"""
from __future__ import annotations

import array
import logging
import operator
import re
import struct
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

log = logging.getLogger(__name__)

SAMPLE_RATE = 48000
CHANNELS = 2
BYTES_PER_FRAME = 4  # 2ch × 16bit
BLOCK_FRAMES = 960  # 20ms
RING_CHUNK_SECONDS = 2.0
RING_CHUNK_FRAMES = int(SAMPLE_RATE * RING_CHUNK_SECONDS)
CREATE_NO_WINDOW = 0x08000000
SOURCE_LABELS = {"sys": "系统声音", "mic": "麦克风"}


class AudioError(RuntimeError):
    """音频设备不可用或采集失败。"""


def _load_pa():
    try:
        import pyaudiowpatch  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise AudioError("缺少音频采集组件，无法录制声音") from exc
    return pyaudiowpatch


def _create_flags() -> int:
    return CREATE_NO_WINDOW if sys.platform == "win32" else 0


# ------------------------------------------------------------------ PCM 基础


def _clamp_percent(value: int) -> int:
    try:
        pct = int(value)
    except (TypeError, ValueError):
        return 100
    return 0 if pct < 0 else (100 if pct > 100 else pct)


def _scale_s16(data: bytes, percent: int) -> bytes:
    """按 0~100% 衰减 16bit PCM；100% 原样返回，0% 返回静音，不会溢出。"""
    pct = _clamp_percent(percent)
    if pct >= 100 or not data:
        return data
    if pct <= 0:
        return bytes(len(data))
    factor = pct / 100.0
    arr = array.array("h")
    arr.frombytes(data)
    return array.array("h", (int(v * factor) for v in arr)).tobytes()


class GainController:
    """线程安全的分路录制音量控制器，采集线程每 20ms 读取一次，支持录制中实时调节。"""

    def __init__(self, system: int = 100, mic: int = 100):
        self._lock = threading.Lock()
        self._values = {"sys": _clamp_percent(system), "mic": _clamp_percent(mic)}

    def set_volume(self, src: str, percent: int) -> None:
        pct = _clamp_percent(percent)
        with self._lock:
            if src in self._values:
                self._values[src] = pct

    def set_all(self, system: int, mic: int) -> None:
        with self._lock:
            self._values["sys"] = _clamp_percent(system)
            self._values["mic"] = _clamp_percent(mic)

    def get_volume(self, src: str) -> int:
        with self._lock:
            return self._values.get(src, 100)

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._values)


def _to_stereo_s16(data: bytes, channels: int) -> bytes:
    """把 16bit PCM 规整为双声道（单声道复制到左右，多声道取前两路）。"""
    if channels == 2:
        return data
    usable = (len(data) // (2 * channels)) * (2 * channels)
    data = data[:usable]
    if channels == 1:
        out = bytearray(len(data) * 2)
        out[0::4] = data[0::2]
        out[1::4] = data[1::2]
        out[2::4] = data[0::2]
        out[3::4] = data[1::2]
        return bytes(out)
    if channels <= 0:
        return b""
    frames = len(data) // (2 * channels)
    out = bytearray(frames * 4)
    for c in range(2):
        out[c * 2 :: 4] = data[c * 2 :: 2 * channels]
        out[c * 2 + 1 :: 4] = data[c * 2 + 1 :: 2 * channels]
    return bytes(out)


def _resample_s16_stereo(data: bytes, src_rate: int, dst_rate: int = SAMPLE_RATE) -> bytes:
    """线性插值重采样（仅用于 44.1k 等非 48k 设备，保证可用性）。"""
    if src_rate == dst_rate:
        return data
    src = array.array("h")
    src.frombytes(data)
    in_frames = len(src) // 2
    if in_frames == 0:
        return b""
    ratio = src_rate / float(dst_rate)
    out_frames = int(round(in_frames / ratio))
    out = array.array("h", bytes(out_frames * 4))
    pos = 0.0
    last = in_frames - 1
    for i in range(out_frames):
        i0 = int(pos)
        if i0 >= last:
            i0 = last
            frac = 0.0
        else:
            frac = pos - i0
        j = i0 * 2
        k = min(i0 + 1, last) * 2
        for ch in (0, 1):
            v0 = src[j + ch]
            v1 = src[k + ch]
            out[i * 2 + ch] = int(v0 + (v1 - v0) * frac)
        pos += ratio
    return out.tobytes()


def mix_pcm_to_raw(sources: list[Path], out_path: Path, skip_frames: int = 0, target_frames: int | None = None) -> int:
    """把多路 raw PCM（48k/立体声/s16le）相加混合，写出结果为单路 raw 文件。

    - skip_frames: 丢弃开头多少帧（用于补偿音频早于画面启动的时间）；
    - target_frames: 目标总帧数（与视频对齐：多退少补，缺失部分补静音）。
    返回实际写出的帧数。
    """
    block_frames = 48000  # 每次处理 1 秒，控制内存
    handles = []
    try:
        for path in sources:
            fh = open(path, "rb")
            if skip_frames > 0:
                fh.seek(min(skip_frames, max(0, (Path(path).stat().st_size // BYTES_PER_FRAME) - 0)) * BYTES_PER_FRAME)
            handles.append(fh)
        out = open(out_path, "wb")
    except OSError:
        for fh in handles:
            fh.close()
        raise
    written = 0
    silence = bytes(block_frames * BYTES_PER_FRAME)
    try:
        while True:
            if target_frames is not None and written >= target_frames:
                break
            want_frames = block_frames if target_frames is None else min(block_frames, target_frames - written)
            blocks = []
            eof = 0
            for fh in handles:
                raw = fh.read(want_frames * BYTES_PER_FRAME)
                if not raw:
                    eof += 1
                    blocks.append(silence[: want_frames * BYTES_PER_FRAME])
                elif len(raw) < want_frames * BYTES_PER_FRAME:
                    blocks.append(raw + silence[: want_frames * BYTES_PER_FRAME - len(raw)])
                else:
                    blocks.append(raw)
            if eof == len(handles):
                break
            if len(blocks) == 1:
                out.write(blocks[0])
            else:
                arrs = []
                for raw in blocks:
                    a = array.array("h")
                    a.frombytes(raw)
                    arrs.append(a)
                merged = arrs[0]
                for nxt in arrs[1:]:
                    merged = _clamp_add_from(merged, nxt)
                out.write(merged.tobytes())
            written += want_frames
        if target_frames is not None and written < target_frames:
            remaining = target_frames - written
            while remaining > 0:
                n = min(block_frames, remaining)
                out.write(silence[: n * BYTES_PER_FRAME])
                remaining -= n
                written += n
    finally:
        out.close()
        for fh in handles:
            fh.close()
    return written


def _clamp_add_from(a: array.array, b: array.array) -> array.array:
    return array.array("h", (32767 if v > 32767 else (-32768 if v < -32768 else v) for v in map(operator.add, a, b)))


# ------------------------------------------------------------------ 最小 Matroska 封装


def _vint(n: int) -> bytes:
    for length in range(1, 9):
        if n < (1 << (7 * length)) - 1:
            out = bytearray(n.to_bytes(length, "big"))
            out[0] |= 0x80 >> (length - 1)
            return bytes(out)
    raise ValueError("size too large")


def _eid(eid: int) -> bytes:
    return eid.to_bytes((eid.bit_length() + 7) // 8, "big")


def _el(eid: int, payload: bytes) -> bytes:
    return _eid(eid) + _vint(len(payload)) + payload


def _uint(eid: int, value: int) -> bytes:
    return _el(eid, value.to_bytes(max(1, (value.bit_length() + 7) // 8), "big"))


def _str(eid: int, text: str) -> bytes:
    return _el(eid, text.encode("utf-8"))


def _float(eid: int, value: float) -> bytes:
    return _el(eid, struct.pack(">d", value))


def write_pcm_mkv(raw_path: Path | str, mkv_path: Path | str, total_frames: int | None = None, sample_rate: int = SAMPLE_RATE, channels: int = CHANNELS, bits: int = 16) -> int:
    """把 s16le 裸 PCM 写成最小 Matroska 文件（单条 A_PCM/INT/LIT 音轨）。返回写入帧数。"""
    raw_path = Path(raw_path)
    frame_bytes = channels * bits // 8
    size_bytes = raw_path.stat().st_size
    frames = size_bytes // frame_bytes
    if total_frames is not None:
        frames = min(frames, total_frames)
    duration_ms = frames * 1000.0 / sample_rate

    ebml = _el(
        0x1A45DFA3,
        b"".join(
            [
                _uint(0x4286, 1),
                _uint(0x42F7, 1),
                _uint(0x42F2, 4),
                _uint(0x42F3, 8),
                _str(0x4282, "matroska"),
                _uint(0x4287, 4),
                _uint(0x4285, 2),
            ]
        ),
    )
    info = _el(
        0x1549A966,
        b"".join(
            [
                _uint(0x2AD7B1, 1000000),
                _float(0x4489, duration_ms),
                _str(0x4D80, "QingLu"),
                _str(0x5741, "QingLu"),
            ]
        ),
    )
    audio = _el(
        0xE1,
        _float(0xB5, float(sample_rate)) + _uint(0x9F, channels) + _uint(0x6264, bits),
    )
    track = _el(
        0xAE,
        _uint(0xD7, 1)
        + _uint(0x73C5, 1)
        + _uint(0x83, 2)
        + _str(0x86, "A_PCM/INT/LIT")
        + _uint(0x9C, 0)
        + audio,
    )
    tracks = _el(0x1654AE6B, track)
    segment_children = info + tracks

    block_frames = 960  # 20ms 一块，时间戳恰好为整数毫秒
    blocks_per_cluster = 100  # 2 秒一个 Cluster
    cluster_count = max(1, (frames + block_frames * blocks_per_cluster - 1) // (block_frames * blocks_per_cluster))

    tmp = Path(str(mkv_path) + ".part")
    with open(raw_path, "rb") as src, open(tmp, "wb") as out:
        out.write(ebml)
        out.write(_eid(0x18538067))
        out.write(b"\x01\xFF\xFF\xFF\xFF\xFF\xFF\xFF")  # 未知长度 Segment（顺序写入，FFmpeg 可直接读取）
        out.write(segment_children)
        block_index = 0
        done_frames = 0
        for _ in range(cluster_count):
            cluster_start_ms = block_index * block_frames * 1000 // sample_rate
            body = bytearray(_uint(0xE7, cluster_start_ms))
            for _ in range(blocks_per_cluster):
                if done_frames >= frames:
                    break
                n = min(block_frames, frames - done_frames)
                data = src.read(n * frame_bytes)
                if len(data) < n * frame_bytes:
                    data += bytes(n * frame_bytes - len(data))
                pts_ms = done_frames * 1000 // sample_rate
                rel = pts_ms - cluster_start_ms
                block = bytearray(b"\x81")
                block += struct.pack(">hB", rel, 0x80)
                block += data
                body += _el(0xA3, bytes(block))
                done_frames += n
                block_index += 1
            out.write(_el(0x1F43B675, bytes(body)))
        out.flush()
    tmp.replace(mkv_path)
    return done_frames


def probe_duration(ffmpeg: str, path: str | Path, timeout: float = 20.0) -> float | None:
    """从 ffmpeg -i 的输出里解析媒体时长（秒）。"""
    try:
        proc = subprocess.run(
            [ffmpeg, "-hide_banner", "-i", str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout,
            creationflags=_create_flags(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = proc.stderr.decode("utf-8", "replace")
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    value = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    return value if value > 0 else None


def mux_audio_into_video(ffmpeg: str, video_path: str | Path, mkv_path: str | Path, out_path: str | Path, title: str = "QingLu Recording", timeout: float = 600.0) -> None:
    """把视频流（原样复制）与 Matroska 中的 PCM 音轨（编码为 AAC）合并为 MP4。失败抛 RuntimeError。"""
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostats",
        "-y",
        "-i",
        str(video_path),
        "-i",
        str(mkv_path),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-movflags",
        "+faststart",
        "-metadata",
        f"title={title}",
        str(out_path),
    ]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=timeout, creationflags=_create_flags())
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("音视频合并超时") from exc
    except OSError as exc:
        raise RuntimeError(f"无法启动合并进程：{exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError("音视频合并失败：" + (detail[-1][:120] if detail else f"代码 {proc.returncode}"))


# ------------------------------------------------------------------ 采集器


class RecordAudioSink:
    """记录模式：各路 PCM 顺序写入临时文件。"""

    def __init__(self, tmp_dir: Path):
        self.dir = Path(tmp_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._handles: dict[str, object] = {}
        self._frames: dict[str, int] = {}

    def write(self, src: str, pcm: bytes) -> None:
        with self._lock:
            fh = self._handles.get(src)
            if fh is None:
                fh = open(self.dir / f"audio_{src}.pcm", "wb")
                self._handles[src] = fh
                self._frames[src] = 0
            fh.write(pcm)
            self._frames[src] += len(pcm) // BYTES_PER_FRAME

    def close(self) -> None:
        with self._lock:
            for fh in self._handles.values():
                try:
                    fh.close()
                except OSError:
                    pass
            self._handles.clear()

    def sources(self) -> list[tuple[str, Path, int]]:
        with self._lock:
            return [(src, self.dir / f"audio_{src}.pcm", n) for src, n in self._frames.items() if n > 0]


class RingAudioSink:
    """即时回放模式：按 2 秒分片循环写入，只保留最近 keep_seconds 秒。"""

    def __init__(self, buf_dir: Path, keep_seconds: float):
        self.dir = Path(buf_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.keep_seconds = max(5.0, float(keep_seconds) + 10.0)
        self._lock = threading.Lock()
        self._cur: dict[str, dict] = {}
        self._chunks: dict[str, deque] = {}

    def write(self, src: str, pcm: bytes) -> None:
        with self._lock:
            view = memoryview(pcm)
            while len(view):
                cur = self._cur.get(src)
                if cur is None or cur["frames"] >= RING_CHUNK_FRAMES:
                    if cur is not None:
                        self._finish_locked(src, cur)
                    cur = self._open_locked(src)
                room = (RING_CHUNK_FRAMES - cur["frames"]) * BYTES_PER_FRAME
                part = view[:room].tobytes()
                view = view[room:]
                cur["fh"].write(part)
                cur["frames"] += len(part) // BYTES_PER_FRAME

    def _open_locked(self, src: str) -> dict:
        start = time.time()
        path = self.dir / f"ring_{src}_{int(start * 1000)}.pcm"
        cur = {"path": path, "fh": open(path, "wb"), "frames": 0, "start": start}
        self._cur[src] = cur
        self._chunks.setdefault(src, deque())
        return cur

    def _finish_locked(self, src: str, cur: dict) -> None:
        try:
            cur["fh"].close()
        except OSError:
            pass
        end = time.time()
        self._chunks.setdefault(src, deque()).append((cur["start"], end, cur["path"], cur["frames"]))
        cutoff = end - self.keep_seconds
        dq = self._chunks[src]
        while len(dq) > 1 and dq[0][1] < cutoff:
            _, _, old_path, _ = dq.popleft()
            try:
                old_path.unlink()
            except OSError:
                pass

    def close(self) -> None:
        with self._lock:
            for src, cur in list(self._cur.items()):
                self._finish_locked(src, cur)
                self._cur.pop(src, None)

    def snapshot_chunks(self) -> dict[str, list[tuple[float, float, Path, int]]]:
        """返回各音源截至当前的分片列表（包含尚未写满的当前分片，路径为真实文件）。"""
        with self._lock:
            result: dict[str, list[tuple[float, float, Path, int]]] = {}
            for src in set(self._chunks) | set(self._cur):
                items = list(self._chunks.get(src, ()))
                cur = self._cur.get(src)
                if cur is not None:
                    try:
                        cur["fh"].flush()
                    except (OSError, ValueError):
                        pass
                    items.append((cur["start"], time.time(), cur["path"], cur["frames"]))
                result[src] = items
            return result

    def read_slice(self, src: str, end_epoch: float, seconds: float, target_frames: int | None = None) -> bytes:
        """截取某音源在 [end_epoch - seconds, end_epoch] 内的 PCM（按样本精确裁剪，必要时补静音）。"""
        chunks = self.snapshot_chunks().get(src, [])
        if not chunks:
            return b""
        # 从最新往前累计，直到覆盖 seconds + 余量
        need_frames = int((seconds + 1.0) * SAMPLE_RATE)
        picked: list[tuple[float, float, Path, int]] = []
        total = 0
        for item in reversed(chunks):
            picked.append(item)
            total += item[3]
            if total >= need_frames:
                break
        picked.reverse()
        latest_end = picked[-1][1]
        # 以最新分片的结束时间为“现在”，换算 end_epoch 对应的绝对样本位置
        end_frame_from_latest = int((end_epoch - latest_end) * SAMPLE_RATE)
        end_index = min(total, total + end_frame_from_latest)  # 结束时刻不超出已有数据
        start_index = end_index - int(round(seconds * SAMPLE_RATE))
        # 读取所涉及的分片数据
        data = bytearray()
        pos = 0
        for start_t, end_t, path, frames in picked:
            want_lo = max(0, start_index - pos)
            want_hi = min(frames, end_index - pos)
            if want_hi > want_lo:
                try:
                    with open(path, "rb") as fh:
                        fh.seek(want_lo * BYTES_PER_FRAME)
                        data += fh.read((want_hi - want_lo) * BYTES_PER_FRAME)
                except OSError:
                    pass
            pos += frames
        try:
            if start_index < 0:
                data = bytearray(bytes((-start_index) * BYTES_PER_FRAME)) + data
        except Exception:  # noqa: BLE001
            pass
        if target_frames is not None:
            want_bytes = target_frames * BYTES_PER_FRAME
            if len(data) > want_bytes:
                data = data[len(data) - want_bytes :]  # 结尾对齐：取最后 target_frames
            elif len(data) < want_bytes:
                data = bytearray(bytes(want_bytes)) + data  # 开头补静音
            else:
                data = bytearray(data)
        return bytes(data)


class AudioCapture:
    """后台采集一路或两路音频（16bit / 48kHz / 立体声），写入 sink。"""

    def __init__(self, system: bool, mic: bool, sink, gains: GainController | None = None):
        self._want = {"sys": bool(system), "mic": bool(mic)}
        self._sink = sink
        self._gains = gains if gains is not None else GainController()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._pa = None
        self.started_at: float | None = None
        self.warnings: list[str] = []

    @property
    def active(self) -> bool:
        return bool(self._threads)

    def set_volume(self, src: str, percent: int) -> None:
        """录制中实时调整某一路音量百分比（0~100）。"""
        self._gains.set_volume(src, percent)

    def set_volumes(self, system: int, mic: int) -> None:
        """录制中实时调整两路音量百分比（0~100）。"""
        self._gains.set_all(system, mic)

    def start(self) -> None:
        sources = [src for src in ("sys", "mic") if self._want[src]]
        if not sources:
            return
        pa = _load_pa()
        try:
            self._pa = pa.PyAudio()
            streams = []
            for src in sources:
                try:
                    dev = self._pick_device(pa, src)
                    streams.append((src, dev, self._open_stream(pa, dev)))
                except AudioError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    raise AudioError(f"无法打开{SOURCE_LABELS[src]}设备：{exc}") from exc
        except Exception:
            self._close_streams(locals().get("streams", []))
            self._terminate_pa()
            raise
        self.started_at = time.monotonic()
        for src, dev, (stream, channels, rate) in streams:
            thread = threading.Thread(target=self._worker, args=(src, stream, channels, rate), name=f"QingLuAudio-{src}", daemon=True)
            self._threads.append(thread)
            thread.start()

    def _pick_device(self, pa, src: str) -> dict:
        if src == "sys":
            try:
                dev = self._pa.get_default_wasapi_loopback()
            except Exception as exc:  # noqa: BLE001
                raise AudioError("未检测到可用的播放设备，无法录制系统声音") from exc
            if not dev or int(dev.get("maxInputChannels", 0)) < 1:
                raise AudioError("未检测到可用的播放设备，无法录制系统声音")
            return dev
        wasapi = self._pa.get_host_api_info_by_type(pa.paWASAPI)
        idx = int(wasapi.get("defaultInputDevice", -1))
        if idx < 0:
            raise AudioError("未检测到麦克风设备")
        try:
            dev = self._pa.get_device_info_by_index(idx)
        except Exception as exc:  # noqa: BLE001
            raise AudioError("未检测到麦克风设备") from exc
        if int(dev.get("maxInputChannels", 0)) < 1:
            raise AudioError("未检测到麦克风设备")
        return dev

    def _open_stream(self, pa, dev: dict):
        name = str(dev.get("name", ""))[:40]
        native_ch = max(1, int(dev.get("maxInputChannels", 1)))
        native_rate = int(round(float(dev.get("defaultSampleRate", SAMPLE_RATE))))
        candidates = []
        for ch, rate in ((min(native_ch, 2), SAMPLE_RATE), (native_ch, SAMPLE_RATE), (native_ch, native_rate), (min(native_ch, 2), native_rate)):
            if (ch, rate) not in candidates:
                candidates.append((ch, rate))
        last_exc: Exception | None = None
        for ch, rate in candidates:
            try:
                stream = self._pa.open(
                    format=pa.paInt16,
                    channels=ch,
                    rate=rate,
                    input=True,
                    input_device_index=int(dev["index"]),
                    frames_per_buffer=BLOCK_FRAMES,
                )
                log.info("音频设备已打开：%s（%s，%s 声道，%s Hz）", name, "输入" if ch else "", ch, rate)
                return stream, ch, rate
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
        raise AudioError(f"设备不可用（{name}）：{last_exc}")

    def _worker(self, src: str, stream, channels: int, rate: int) -> None:
        try:
            stream.start_stream()
        except Exception as exc:  # noqa: BLE001
            msg = f"{SOURCE_LABELS[src]}采集启动失败：{exc}"
            self.warnings.append(msg)
            log.warning(msg)
            try:
                stream.close()
            except Exception:  # noqa: BLE001
                pass
            return
        resample = rate != SAMPLE_RATE
        try:
            while not self._stop.is_set():
                try:
                    data = stream.read(BLOCK_FRAMES, exception_on_overflow=False)
                except Exception as exc:  # noqa: BLE001
                    log.warning("%s读取中断：%s", SOURCE_LABELS[src], exc)
                    break
                if not data:
                    continue
                pcm = _to_stereo_s16(data, channels)
                if resample:
                    pcm = _resample_s16_stereo(pcm, rate)
                pcm = _scale_s16(pcm, self._gains.get_volume(src))
                try:
                    self._sink.write(src, pcm)
                except Exception:  # noqa: BLE001
                    log.exception("%s写入失败", SOURCE_LABELS[src])
                    break
        finally:
            try:
                stream.stop_stream()
            except Exception:  # noqa: BLE001
                pass
            try:
                stream.close()
            except Exception:  # noqa: BLE001
                pass

    def stop(self) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=2.0)
        self._threads = []
        self._terminate_pa()

    def _terminate_pa(self) -> None:
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:  # noqa: BLE001
                pass
            self._pa = None

    @staticmethod
    def _close_streams(streams) -> None:
        for item in streams or []:
            try:
                item[2][0].stop_stream()
                item[2][0].close()
            except Exception:  # noqa: BLE001
                pass
