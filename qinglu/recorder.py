"""录制引擎：使用精简版 FFmpeg 的 ddagrab（桌面复制）+ libx264 录制主显示器。

包含两种工作模式：
- 普通录制（record）：直接写入 MP4，可选同时采集系统声音 / 麦克风（WASAPI），结束时与视频合并；
- 即时回放（replay）：用 segment 封装器把最近 N 秒的画面环形写入缓冲目录，
  按下回放快捷键时把最近 N 秒合并为「回放_时间.mp4」，缓冲不中断。

设计要点：
- 视频编码全部在独立的 ffmpeg 子进程里完成，Python 侧只负责状态机、计时与音频；
- 停止录制时向 ffmpeg 发送 q 优雅退出，保证 MP4 的 moov 原子完整写入；
- 所有状态变化通过回调通知界面（回调里只做 PostMessage，不直接操作 UI）。
"""
from __future__ import annotations

import logging
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path

from .audio import (
    SAMPLE_RATE,
    AudioCapture,
    AudioError,
    GainController,
    RecordAudioSink,
    RingAudioSink,
    mix_pcm_to_raw,
    mux_audio_into_video,
    probe_duration,
    write_pcm_mkv,
)
from .config import QUALITY_PRESETS, QualityPreset, resource_path

log = logging.getLogger(__name__)

CREATE_NO_WINDOW = 0x08000000
SETTLE_SECONDS = 0.75
FILE_PREFIX = "录屏_"
REPLAY_PREFIX = "回放_"
BUFFER_DIR_NAME = ".qinglu_replay"
SEGMENT_SECONDS = 2.0

_PROGRESS_LINE = re.compile(r"^(frame|fps|stream_\d+_\d+_q|bitrate|total_size|out_time_us|out_time_ms|out_time|dup_frames|drop_frames|speed|progress)=")


class RecorderState(str, Enum):
    IDLE = "idle"
    STARTING = "starting"
    RECORDING = "recording"
    STOPPING = "stopping"


@dataclass
class RecordingOptions:
    save_dir: str
    quality: str = "high"
    duration_seconds: int = 0  # 0 = 不限时长（仅普通录制）
    draw_mouse: bool = True
    system_audio: bool = False  # 录制系统声音（WASAPI 环回）
    mic_audio: bool = False  # 录制麦克风
    system_volume: int = 100  # 系统声音录制音量 0~100%
    mic_volume: int = 100  # 麦克风录制音量 0~100%
    replay_seconds: int = 0  # > 0 表示即时回放模式，缓冲最近 N 秒


@dataclass
class RecorderSnapshot:
    state: RecorderState
    mode: str | None = None  # "record" | "replay"
    output_path: str | None = None
    limit_seconds: int = 0
    elapsed: float = 0.0
    error: str | None = None
    saved_path: str | None = None
    saved_elapsed: float = 0.0
    saved_size: int = 0
    saved_kind: str | None = None
    cancelled: bool = False
    saving: bool = False
    save_error: str | None = None
    save_error_at: float = 0.0
    replay_seconds: int = 0


def find_ffmpeg() -> str | None:
    """定位随应用分发的 ffmpeg.exe（也支持用环境变量 QINGLU_FFMPEG 覆盖）。"""
    override = os.environ.get("QINGLU_FFMPEG")
    candidates = [override]
    candidates += [str(resource_path(rel)) for rel in ("bin/ffmpeg.exe", "vendor/bin/ffmpeg.exe", "bin/ffmpeg", "vendor/bin/ffmpeg")]
    for item in candidates:
        if item and Path(item).is_file():
            return str(Path(item))
    return shutil.which("ffmpeg")


def output_dimensions(native_w: int, native_h: int, max_width: int | None) -> tuple[int, int]:
    """估算某档画质的输出尺寸（与 ffmpeg 滤镜逻辑保持一致，供界面展示）。"""
    width = native_w if max_width is None else min(native_w, max_width)
    width -= width % 2
    if width <= 0:
        width = 2
    height = int(round(width * native_h / max(native_w, 1) / 2.0)) * 2 if native_w > 0 else native_h
    return width, max(height, 2)


def _video_filters(preset: QualityPreset) -> str:
    limit_width = preset.max_width if preset.max_width is not None else 100000
    # 先按宽度上限等比缩小，再保证宽高为偶数（yuv420p / libx264 的硬性要求）
    return "hwdownload,format=bgra," f"scale=w='trunc(min(iw,{limit_width})/2)*2':h=-2:flags=lanczos"


def build_command(
    ffmpeg: str,
    preset: QualityPreset,
    options: RecordingOptions,
    output_path: str,
    with_progress: bool = False,
) -> list[str]:
    source = f"ddagrab=0:framerate={preset.fps}:draw_mouse={1 if options.draw_mouse else 0}"
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostats",
        "-y",
    ]
    if with_progress:
        # 输出进度信息，用于估算画面首帧时间，进而对齐音频
        cmd += ["-progress", "pipe:2", "-stats_period", "0.1"]
    cmd += [
        "-f",
        "lavfi",
        "-i",
        source,
        "-vf",
        _video_filters(preset),
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        preset.preset,
        "-crf",
        str(preset.crf),
        "-pix_fmt",
        "yuv420p",
        "-threads",
        "2",  # 限制编码线程数：1600p 下内存可从 ~1GB 降到 ~430MB，画质与帧数不受影响
    ]
    if options.duration_seconds and options.duration_seconds > 0:
        cmd += ["-t", str(int(options.duration_seconds))]
    cmd += [
        "-movflags",
        "+faststart",
        "-metadata",
        "title=QingLu Recording",
        "-metadata",
        "comment=Recorded with QingLu (ddagrab + libx264)",
        output_path,
    ]
    return cmd


def segment_count_for(replay_seconds: float) -> int:
    return int(math.ceil(max(1.0, replay_seconds) / SEGMENT_SECONDS)) + 2


def build_replay_command(ffmpeg: str, preset: QualityPreset, options: RecordingOptions, buffer_dir: str) -> list[str]:
    source = f"ddagrab=0:framerate={preset.fps}:draw_mouse={1 if options.draw_mouse else 0}"
    gop = max(1, int(round(preset.fps * SEGMENT_SECONDS)))
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostats",
        "-y",
        "-f",
        "lavfi",
        "-i",
        source,
        "-vf",
        _video_filters(preset),
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        preset.preset,
        "-crf",
        str(preset.crf),
        "-pix_fmt",
        "yuv420p",
        "-threads",
        "2",  # 同录制：限制编码线程，降低内存占用
        "-g",
        str(gop),
        "-keyint_min",
        str(gop),
        "-sc_threshold",
        "0",
        "-f",
        "segment",
        "-segment_time",
        str(int(SEGMENT_SECONDS)),
        "-segment_wrap",
        str(segment_count_for(options.replay_seconds)),
        "-segment_format",
        "mp4",
        "-segment_format_options",
        "movflags=+faststart",
        "-reset_timestamps",
        "1",
        str(Path(buffer_dir) / "seg_%03d.mp4"),
    ]
    return cmd


def classify_error(stderr_text: str, returncode: int) -> str:
    low = (stderr_text or "").lower()
    if any(k in low for k in ("ddagrab", "duplication", "dxgi", "d3d11", "failed to configure output", "failed to create")):
        return "当前显示环境不支持桌面复制（远程桌面或部分虚拟机无法录制），请在本地桌面会话中使用"
    if any(k in low for k in ("no such filter", "unknown encoder", "unknown input format")):
        return "录制组件不完整，请重新安装轻录"
    if any(k in low for k in ("permission denied", "error opening output", "no such file or directory", "could not open")):
        return "无法写入保存位置，请检查文件夹是否存在以及是否有写入权限"
    if "no space left" in low:
        return "磁盘空间不足，无法继续保存"
    last = ""
    for line in reversed((stderr_text or "").splitlines()):
        stripped = line.strip()
        if stripped:
            last = stripped
            break
    if last.startswith("[") and "]" in last:
        last = last.split("]", 1)[1].strip()
    if last:
        return "录制引擎错误：" + (last[:88] + "…" if len(last) > 88 else last)
    return f"录制引擎异常退出（代码 {returncode}）"


def human_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def human_size(num_bytes: int) -> str:
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} GB"


class Recorder:
    """单实例录制状态机。start/stop/save_replay 可从任意线程调用，回调在后台线程触发。"""

    def __init__(self, ffmpeg_path: str | None, on_event=None):
        self.ffmpeg_path = ffmpeg_path
        self._on_event = on_event
        self._lock = threading.RLock()
        self._state = RecorderState.IDLE
        self._mode: str | None = None
        self._thread: threading.Thread | None = None
        self._save_thread: threading.Thread | None = None
        self._proc: subprocess.Popen | None = None
        self._stop_event = threading.Event()
        self._cancel_requested = False
        self._manual_stop = False
        self._started_at: float | None = None
        self._limit_seconds = 0
        self._replay_seconds = 0
        self._output_path: str | None = None
        self._save_dir: str | None = None
        self._quality: str = "high"
        self._log_lines: deque[str] = deque(maxlen=80)
        self._error: str | None = None
        self._saved_path: str | None = None
        self._saved_elapsed = 0.0
        self._saved_size = 0
        self._saved_kind: str | None = None
        self._cancelled = False
        self._saving = False
        self._save_error: str | None = None
        self._save_error_at = 0.0
        # 录音相关
        self._capture: AudioCapture | None = None
        self._gains = GainController()
        self._sink: RecordAudioSink | RingAudioSink | None = None
        self._tmp_dir: Path | None = None
        self._progress_mode = False
        self._first_frame_at: float | None = None
        self._audio_started_at: float | None = None
        # 回放缓冲
        self._buffer_dir: Path | None = None

    # ---------- 对外接口 ----------
    def set_on_event(self, callback) -> None:
        self._on_event = callback

    def set_audio_volumes(self, system: int, mic: int) -> None:
        """实时设置录制音量百分比（0~100），对录制中与回放缓冲中的采集立即生效。"""
        self._gains.set_all(system, mic)

    def snapshot(self) -> RecorderSnapshot:
        with self._lock:
            elapsed = 0.0
            if self._state in (RecorderState.RECORDING, RecorderState.STOPPING) and self._started_at is not None and self._mode == "replay":
                elapsed = max(0.0, time.monotonic() - self._started_at)
            elif self._state == RecorderState.RECORDING and self._started_at is not None:
                elapsed = max(0.0, time.monotonic() - self._started_at)
            elif self._state == RecorderState.IDLE and self._saved_path and self._saved_kind == "record":
                elapsed = self._saved_elapsed
            elif self._state == RecorderState.IDLE:
                elapsed = self._saved_elapsed
            return RecorderSnapshot(
                state=self._state,
                mode=self._mode,
                output_path=self._output_path,
                limit_seconds=self._limit_seconds,
                elapsed=elapsed,
                error=self._error,
                saved_path=self._saved_path,
                saved_elapsed=self._saved_elapsed,
                saved_size=self._saved_size,
                saved_kind=self._saved_kind,
                cancelled=self._cancelled,
                saving=self._saving,
                save_error=self._save_error,
                save_error_at=self._save_error_at,
                replay_seconds=self._replay_seconds,
            )

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._state != RecorderState.IDLE

    def start(self, options: RecordingOptions) -> str:
        if not self.ffmpeg_path or not Path(self.ffmpeg_path).is_file():
            raise RuntimeError("找不到录制组件 ffmpeg.exe，请重新安装轻录")
        if options.quality not in QUALITY_PRESETS:
            raise RuntimeError("未知的画质档位")
        preset = QUALITY_PRESETS[options.quality]
        save_dir = Path(os.path.expandvars(os.path.expanduser(options.save_dir.strip().strip('"'))))
        try:
            save_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise RuntimeError(f"无法创建保存文件夹：{save_dir}（{exc.strerror or exc}）") from exc
        if not save_dir.is_dir():
            raise RuntimeError(f"保存位置不是文件夹：{save_dir}")
        replay_mode = int(options.replay_seconds) > 0
        limit = 0 if replay_mode else max(0, int(options.duration_seconds))

        with self._lock:
            if self._state != RecorderState.IDLE:
                raise RuntimeError("当前正在录制或正在保存，请稍候")
            if self._saving:
                raise RuntimeError("正在保存回放，请稍候")
            self._reset_locked()
            self._mode = "replay" if replay_mode else "record"
            self._state = RecorderState.STARTING
            self._save_dir = str(save_dir)
            self._quality = options.quality
            self._limit_seconds = limit
            self._replay_seconds = int(options.replay_seconds) if replay_mode else 0
            self._stop_event.clear()
            if replay_mode:
                output = str(save_dir / (REPLAY_PREFIX + datetime.now().strftime("%Y%m%d_%H%M%S") + ".mp4"))
                self._output_path = None
                target = self._run_replay
            else:
                output = str(self._unique_output(save_dir))
                self._output_path = output
                target = self._run
            thread = threading.Thread(target=target, args=(preset, options, output, limit), name="QingLuRecorder", daemon=True)
            self._thread = thread
        self._notify()
        thread.start()
        return output

    def stop(self) -> None:
        """停止录制 / 结束即时回放；若仍在启动阶段则取消。"""
        notify = False
        with self._lock:
            if self._state == RecorderState.STARTING:
                self._cancel_requested = True
                self._stop_event.set()
            elif self._state == RecorderState.RECORDING:
                self._manual_stop = True
                self._state = RecorderState.STOPPING
                self._stop_event.set()
                notify = True
        if notify:
            self._notify()

    def save_replay(self) -> bool:
        """把缓冲中最近 replay_seconds 秒保存为回放文件（不中断缓冲）。"""
        notify = False
        with self._lock:
            if self._mode != "replay" or self._state != RecorderState.RECORDING:
                raise RuntimeError("即时回放还没有开启")
            if self._saving:
                return False
            if not self._buffer_dir or not self._save_dir:
                raise RuntimeError("即时回放缓冲尚未就绪")
            self._saving = True
            self._save_error = None
            replay_seconds = self._replay_seconds
            buffer_dir = self._buffer_dir
            save_dir = Path(self._save_dir)
            ffmpeg = self.ffmpeg_path
            sink = self._sink if isinstance(self._sink, RingAudioSink) else None
            thread = threading.Thread(
                target=self._save_replay_worker,
                args=(ffmpeg, buffer_dir, save_dir, replay_seconds, sink),
                name="QingLuReplaySave",
                daemon=True,
            )
            self._save_thread = thread
            notify = True
        if notify:
            self._notify()
        thread.start()
        return True

    def wait_idle(self, timeout: float | None = None) -> bool:
        with self._lock:
            thread = self._thread
            save_thread = self._save_thread
        if thread is None:
            return True
        thread.join(timeout)
        if save_thread is not None and save_thread.is_alive():
            save_thread.join(max(0.1, min(3.0, timeout or 3.0)))
        return not thread.is_alive()

    # ---------- 内部实现 ----------
    def _reset_locked(self) -> None:
        self._cancel_requested = False
        self._manual_stop = False
        self._started_at = None
        self._error = None
        self._saved_path = None
        self._saved_elapsed = 0.0
        self._saved_size = 0
        self._saved_kind = None
        self._cancelled = False
        self._proc = None
        self._log_lines.clear()
        self._capture = None
        self._sink = None
        self._tmp_dir = None
        self._progress_mode = False
        self._first_frame_at = None
        self._audio_started_at = None
        self._buffer_dir = None
        self._save_error = None
        self._save_error_at = 0.0

    @staticmethod
    def _unique_output(save_dir: Path, prefix: str = FILE_PREFIX) -> Path:
        base = f"{prefix}{datetime.now():%Y%m%d_%H%M%S}"
        candidate = save_dir / f"{base}.mp4"
        index = 2
        while candidate.exists():
            candidate = save_dir / f"{base}_{index}.mp4"
            index += 1
        return candidate

    def _notify(self) -> None:
        callback = self._on_event
        if callback is None:
            return
        try:
            callback()
        except Exception:  # noqa: BLE001 - 回调失败不能影响录制线程
            pass

    def _pump_stderr(self, proc: subprocess.Popen) -> None:
        try:
            for raw in iter(proc.stderr.readline, b""):
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                if self._progress_mode:
                    if line.startswith("frame="):
                        try:
                            self._pending_frame = int(line[6:])
                        except ValueError:
                            self._pending_frame = 0
                        continue
                    if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                        try:
                            out_us = int(line.split("=", 1)[1])
                        except ValueError:
                            out_us = 0
                        if self._pending_frame > 0 and self._first_frame_at is None and out_us > 0:
                            self._first_frame_at = time.monotonic() - out_us / 1e6
                        continue
                    if _PROGRESS_LINE.match(line):
                        continue
                self._log_lines.append(line)
        except (OSError, ValueError):
            pass

    def _graceful_quit(self, proc: subprocess.Popen) -> None:
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.write(b"q\n")
                proc.stdin.flush()
        except (OSError, ValueError):
            pass
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            try:
                proc.terminate()
            except OSError:
                pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except (OSError, ValueError):
            pass

    def _discard_output(self) -> None:
        with self._lock:
            path = self._output_path
        if path:
            try:
                os.remove(path)
            except OSError:
                pass

    def _cleanup_audio(self, stop_capture: bool = True) -> None:
        """停止音频采集、关闭文件、清理临时目录（幂等）。"""
        with self._lock:
            capture = self._capture
            sink = self._sink
        if capture is not None and stop_capture:
            try:
                capture.stop()
            except Exception:  # noqa: BLE001
                log.exception("停止音频采集失败")
        if sink is not None:
            try:
                sink.close()
            except Exception:  # noqa: BLE001
                log.exception("关闭音频缓存失败")

    def _remove_tmp(self) -> None:
        with self._lock:
            tmp_dir = self._tmp_dir
        if isinstance(tmp_dir, Path):
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def _spawn(self, cmd: list[str]) -> subprocess.Popen:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0  # SW_HIDE
        return subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            startupinfo=startupinfo,
        )

    # ---------- 普通录制 ----------
    def _run(self, preset: QualityPreset, options: RecordingOptions, output_path: str, limit: int) -> None:
        want_audio = bool(options.system_audio or options.mic_audio)
        video_target = output_path
        if want_audio:
            save_dir = Path(output_path).parent
            try:
                tmp_dir = Path(tempfile.mkdtemp(prefix=".ql_", dir=str(save_dir)))
            except OSError as exc:
                self._finish_failure(f"无法创建临时文件夹：{exc.strerror or exc}", remove_output=False)
                return
            sink = RecordAudioSink(tmp_dir)
            self._gains.set_all(options.system_volume, options.mic_volume)
            capture = AudioCapture(options.system_audio, options.mic_audio, sink, gains=self._gains)
            try:
                capture.start()
            except AudioError as exc:
                capture.stop()
                sink.close()
                shutil.rmtree(tmp_dir, ignore_errors=True)
                self._finish_failure(str(exc), remove_output=False)
                return
            with self._lock:
                self._capture = capture
                self._sink = sink
                self._tmp_dir = tmp_dir
                self._audio_started_at = capture.started_at
            video_target = str(tmp_dir / "video.mp4")

        cmd = build_command(self.ffmpeg_path or "ffmpeg", preset, options, video_target)
        try:
            proc = self._spawn(cmd)
        except OSError as exc:
            self._cleanup_audio(stop_capture=True)
            self._finish_failure(f"无法启动录制引擎：{exc.strerror or exc}", remove_output=True)
            return
        with self._lock:
            self._proc = proc
            # 以 ffmpeg 实际启动时刻作为录制计时起点，使界面计时与成片时长基本一致
            self._started_at = time.monotonic()
        reader = threading.Thread(target=self._pump_stderr, args=(proc,), daemon=True, name="QingLuFFmpegLog")
        reader.start()

        # 短暂等待，确认 ddagrab 与编码器正常启动；期间收到停止请求则视为取消
        deadline = time.monotonic() + SETTLE_SECONDS
        cancel = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            with self._lock:
                cancel = self._cancel_requested
            if cancel:
                break
            time.sleep(0.025)

        if proc.poll() is None and (cancel or self._stop_event.is_set()):
            self._graceful_quit(proc)
            reader.join(timeout=1.0)
            self._finish_cancelled()
            return

        if proc.poll() is not None:
            returncode = proc.wait()
            reader.join(timeout=1.5)
            self._finalize(returncode)
            return

        with self._lock:
            late_cancel = self._cancel_requested
            if not late_cancel:
                self._state = RecorderState.RECORDING
        if late_cancel:
            self._graceful_quit(proc)
            reader.join(timeout=1.0)
            self._finish_cancelled()
            return
        self._notify()

        # 录制中：等待手动停止，或 ffmpeg 达到 -t 时长自行退出
        while proc.poll() is None:
            if self._stop_event.wait(0.05):
                break
        if proc.poll() is None:
            self._graceful_quit(proc)
        returncode = proc.wait()
        reader.join(timeout=1.5)
        self._finalize(returncode)

    def _finish_cancelled(self) -> None:
        self._cleanup_audio()
        self._remove_tmp()
        self._discard_output()
        with self._lock:
            self._state = RecorderState.IDLE
            self._started_at = None
            self._proc = None
            self._thread = None
            self._error = None
            self._saved_path = None
            self._saved_elapsed = 0.0
            self._saved_size = 0
            self._saved_kind = None
            self._cancelled = True
            self._capture = None
            self._sink = None
            self._tmp_dir = None
        self._notify()

    def _finish_failure(self, message: str, remove_output: bool) -> None:
        self._remove_tmp()
        if remove_output:
            self._discard_output()
        with self._lock:
            self._state = RecorderState.IDLE
            self._started_at = None
            self._proc = None
            self._thread = None
            self._error = message
            self._saved_path = None
            self._saved_elapsed = 0.0
            self._saved_size = 0
            self._saved_kind = None
            self._cancelled = False
            self._capture = None
            self._sink = None
            self._tmp_dir = None
        self._notify()

    def _finalize(self, returncode: int) -> None:
        exit_at = time.monotonic()
        with self._lock:
            output_path = self._output_path
            started_at = self._started_at
            limit = self._limit_seconds
            manual_stop = self._manual_stop
            tmp_dir = self._tmp_dir
            sink = self._sink
            audio_started_at = self._audio_started_at
            ffmpeg = self.ffmpeg_path or "ffmpeg"
        elapsed = max(0.0, time.monotonic() - started_at) if started_at is not None else 0.0

        # 先停止音频采集（此后不再有数据写入临时文件）
        self._cleanup_audio(stop_capture=True)

        video_path = str(tmp_dir / "video.mp4") if isinstance(tmp_dir, Path) else output_path
        size = 0
        exists = False
        if video_path:
            try:
                size = os.path.getsize(video_path)
                exists = True
            except OSError:
                exists = False
        stderr_text = "\n".join(self._log_lines)

        if returncode == 0 and exists and size > 0:
            saved_path = output_path
            final_elapsed = elapsed
            final_size = size
            if isinstance(tmp_dir, Path) and output_path:
                moved = False
                sources = sink.sources() if isinstance(sink, RecordAudioSink) else []
                if sources:
                    try:
                        vdur = probe_duration(ffmpeg, video_path) or elapsed
                        if vdur <= 0:
                            vdur = max(elapsed, 0.05)
                        target_frames = max(1, int(round(vdur * SAMPLE_RATE)))
                        # 画面第 0 帧大约在「进程退出时刻 - 成片时长 - 收尾耗时」处开始，
                        # 音频若早于该时刻启动，则丢弃音频开头的多余部分以对齐口型。
                        lead = 0.0
                        if audio_started_at is not None:
                            frame0_at = exit_at - vdur - 0.08
                            lead = max(0.0, min(3.0, frame0_at - audio_started_at))
                        mix_raw = tmp_dir / "mix.pcm"
                        mixed = mix_pcm_to_raw([path for _, path, _ in sources], mix_raw, skip_frames=int(round(lead * SAMPLE_RATE)), target_frames=target_frames)
                        mkv = tmp_dir / "audio.mkv"
                        write_pcm_mkv(mix_raw, mkv, mixed)
                        mux_audio_into_video(ffmpeg, video_path, mkv, output_path)
                        final_elapsed = vdur
                        moved = True
                        log.info("已合并音频：%s（%s）", ", ".join(src for src, _, _ in sources), f"音频补偿 {lead:.2f} 秒")
                    except Exception as exc:  # noqa: BLE001
                        log.warning("音视频合并失败，保留纯视频：%s", exc)
                        try:
                            if os.path.exists(output_path):
                                os.remove(output_path)
                        except OSError:
                            pass
                if not moved:
                    try:
                        shutil.move(video_path, output_path)
                    except Exception:  # noqa: BLE001
                        shutil.copyfile(video_path, output_path)
                try:
                    final_size = os.path.getsize(output_path)
                except OSError:
                    final_size = size
                saved_path = output_path
            if limit > 0:
                final_elapsed = min(final_elapsed, float(limit)) if manual_stop else float(limit)
            shutil.rmtree(tmp_dir, ignore_errors=True) if isinstance(tmp_dir, Path) else None
            with self._lock:
                self._state = RecorderState.IDLE
                self._started_at = None
                self._proc = None
                self._thread = None
                self._error = None
                self._saved_path = saved_path
                self._saved_elapsed = final_elapsed
                self._saved_size = final_size
                self._saved_kind = "record"
                self._cancelled = False
                self._capture = None
                self._sink = None
                self._tmp_dir = None
            self._notify()
            return

        # 失败：清理写了一半或无效的文件，避免用户误以为录制成功
        if isinstance(tmp_dir, Path):
            shutil.rmtree(tmp_dir, ignore_errors=True)
        self._discard_output()
        message = classify_error(stderr_text, returncode)
        self._finish_failure(message, remove_output=False)

    # ---------- 即时回放 ----------
    def _run_replay(self, preset: QualityPreset, options: RecordingOptions, output_path: str, limit: int) -> None:
        save_dir = Path(self._save_dir or ".")
        buffer_dir = save_dir / BUFFER_DIR_NAME
        shutil.rmtree(buffer_dir, ignore_errors=True)
        try:
            buffer_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self._finish_failure(f"无法创建回放缓冲目录：{exc.strerror or exc}", remove_output=False)
            return
        with self._lock:
            self._buffer_dir = buffer_dir

        # 音频环形缓冲（可选）
        want_audio = bool(options.system_audio or options.mic_audio)
        if want_audio:
            ring = RingAudioSink(buffer_dir, keep_seconds=float(options.replay_seconds))
            self._gains.set_all(options.system_volume, options.mic_volume)
            capture = AudioCapture(options.system_audio, options.mic_audio, ring, gains=self._gains)
            try:
                capture.start()
            except AudioError as exc:
                capture.stop()
                ring.close()
                shutil.rmtree(buffer_dir, ignore_errors=True)
                with self._lock:
                    self._buffer_dir = None
                self._finish_failure(str(exc), remove_output=False)
                return
            with self._lock:
                self._capture = capture
                self._sink = ring
                self._audio_started_at = capture.started_at

        cmd = build_replay_command(self.ffmpeg_path or "ffmpeg", preset, options, str(buffer_dir))
        try:
            proc = self._spawn(cmd)
        except OSError as exc:
            self._cleanup_replay_audio(buffer_dir)
            self._finish_failure(f"无法启动录制引擎：{exc.strerror or exc}", remove_output=False)
            return
        with self._lock:
            self._proc = proc
            self._started_at = time.monotonic()
        reader = threading.Thread(target=self._pump_stderr, args=(proc,), daemon=True, name="QingLuFFmpegLog")
        reader.start()

        deadline = time.monotonic() + SETTLE_SECONDS
        cancel = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            with self._lock:
                cancel = self._cancel_requested
            if cancel:
                break
            time.sleep(0.025)

        if proc.poll() is None and (cancel or self._stop_event.is_set()):
            self._graceful_quit(proc)
            reader.join(timeout=1.0)
            self._cleanup_replay_audio(buffer_dir)
            self._finish_replay_stopped(cancelled=True)
            return

        if proc.poll() is not None:
            returncode = proc.wait()
            reader.join(timeout=1.5)
            self._cleanup_replay_audio(buffer_dir)
            message = classify_error("\n".join(self._log_lines), returncode) if returncode != 0 else "即时回放意外结束"
            self._finish_failure(message, remove_output=False)
            return

        with self._lock:
            late_cancel = self._cancel_requested
            if not late_cancel:
                self._state = RecorderState.RECORDING
        if late_cancel:
            self._graceful_quit(proc)
            reader.join(timeout=1.0)
            self._cleanup_replay_audio(buffer_dir)
            self._finish_replay_stopped(cancelled=True)
            return
        log.info("即时回放缓冲已开启：%s（最近 %s 秒，缓冲目录 %s）", self._output_path or "", self._replay_seconds, buffer_dir)
        self._notify()

        # 缓冲中：等待手动结束，或 ffmpeg 异常退出
        while proc.poll() is None:
            if self._stop_event.wait(0.05):
                break
        stopped_by_user = self._stop_event.is_set()
        if proc.poll() is None:
            self._graceful_quit(proc)
        returncode = proc.wait()
        reader.join(timeout=1.5)
        # 等待可能仍在进行的回放保存，避免缓冲目录被提前清理
        with self._lock:
            save_thread = self._save_thread
        if save_thread is not None:
            save_thread.join(timeout=30.0)
        self._cleanup_replay_audio(buffer_dir)
        if returncode == 0 or stopped_by_user:
            self._finish_replay_stopped(cancelled=False)
        else:
            message = classify_error("\n".join(self._log_lines), returncode)
            shutil.rmtree(buffer_dir, ignore_errors=True)
            self._finish_failure(message, remove_output=False)

    def _cleanup_replay_audio(self, buffer_dir: Path | None) -> None:
        with self._lock:
            capture = self._capture
            ring = self._sink
        if capture is not None:
            try:
                capture.stop()
            except Exception:  # noqa: BLE001
                log.exception("停止音频采集失败")
        if isinstance(ring, RingAudioSink):
            try:
                ring.close()
            except Exception:  # noqa: BLE001
                log.exception("关闭音频缓存失败")
        if buffer_dir is not None:
            shutil.rmtree(buffer_dir, ignore_errors=True)

    def _finish_replay_stopped(self, cancelled: bool) -> None:
        with self._lock:
            self._state = RecorderState.IDLE
            self._started_at = None
            self._proc = None
            self._thread = None
            self._error = None
            self._cancelled = cancelled
            self._capture = None
            self._sink = None
            self._buffer_dir = None
            self._saving = False
        # 注意：保留最近一次回放保存结果（_saved_path 等），直到下一次 start() 才清空，
        # 避免保存刚完成就结束回放时界面漏掉“回放已保存”的通知。
        self._notify()

    def _save_replay_worker(self, ffmpeg: str | None, buffer_dir: Path, save_dir: Path, replay_seconds: int, ring: RingAudioSink | None) -> None:
        merge_dir: Path | None = None
        try:
            if not ffmpeg or not Path(ffmpeg).is_file():
                raise RuntimeError("找不到录制组件 ffmpeg.exe")
            segments = sorted(buffer_dir.glob("seg_*.mp4"), key=lambda p: p.stat().st_mtime)
            # 最新的分段可能仍在写入（缺少 moov），只使用已写完的分段
            completed = segments[:-1]
            if not completed:
                raise RuntimeError("回放缓冲还不完整，请再录几秒后重试")
            need = int(math.ceil(replay_seconds / SEGMENT_SECONDS)) + 1
            picked = completed[-need:]
            v_end = picked[-1].stat().st_mtime  # 画面最后一段写完的时刻（用于对齐音频结尾）
            merge_dir = buffer_dir / f"save_{int(time.time() * 1000)}"
            merge_dir.mkdir(parents=True, exist_ok=True)
            lines = []
            for i, seg in enumerate(picked):
                dst = merge_dir / f"s{i:03d}.mp4"
                shutil.copyfile(seg, dst)
                lines.append("file '" + dst.as_posix().replace("'", "'\\''") + "'")
            list_file = merge_dir / "list.txt"
            list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            merged = merge_dir / "merged.mp4"
            cmd = [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostats",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-c",
                "copy",
                "-t",
                str(int(replay_seconds)),
                "-movflags",
                "+faststart",
                "-metadata",
                "title=QingLu Instant Replay",
                str(merged),
            ]
            proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120, creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
            if proc.returncode != 0 or not merged.exists() or merged.stat().st_size <= 0:
                detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
                raise RuntimeError("合并且片段失败" + ("：" + detail[-1][:80] if detail else ""))
            duration = probe_duration(ffmpeg, merged) or float(replay_seconds)
            out_path = self._unique_output(save_dir, REPLAY_PREFIX)
            final_ready = False
            if ring is not None:
                try:
                    target_frames = max(1, int(round(duration * SAMPLE_RATE)))
                    chunks = ring.snapshot_chunks()
                    if chunks:
                        raw_paths = []
                        for src, items in chunks.items():
                            if not items:
                                continue
                            pcm = ring.read_slice(src, end_epoch=v_end, seconds=duration + 0.5, target_frames=target_frames)
                            if pcm:
                                raw_file = merge_dir / f"audio_{src}.pcm"
                                raw_file.write_bytes(pcm)
                                raw_paths.append(raw_file)
                        if raw_paths:
                            mix_raw = merge_dir / "mix.pcm"
                            mixed = mix_pcm_to_raw(raw_paths, mix_raw, skip_frames=0, target_frames=target_frames)
                            mkv = merge_dir / "audio.mkv"
                            write_pcm_mkv(mix_raw, mkv, mixed)
                            mux_audio_into_video(ffmpeg, merged, mkv, out_path, title="QingLu Instant Replay")
                            final_ready = True
                except Exception as exc:  # noqa: BLE001
                    log.warning("回放音频合并失败，保留无声回放：%s", exc)
            if not final_ready:
                shutil.move(str(merged), str(out_path))
            size = os.path.getsize(out_path)
            with self._lock:
                self._saving = False
                self._saved_path = str(out_path)
                self._saved_elapsed = duration
                self._saved_size = size
                self._saved_kind = "replay"
                self._save_error = None
            log.info("回放已保存：%s（%.1f 秒，%s）", out_path, duration, human_size(size))
        except Exception as exc:  # noqa: BLE001
            message = str(exc) if isinstance(exc, RuntimeError) else f"保存回放失败：{exc}"
            log.warning("保存回放失败：%s", exc)
            with self._lock:
                self._saving = False
                self._save_error = message
                self._save_error_at = time.time()
        finally:
            if merge_dir is not None:
                shutil.rmtree(merge_dir, ignore_errors=True)
            self._notify()
