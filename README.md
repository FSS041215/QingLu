# 轻录 QingLu

**不用配场景，打开就能录。**

轻录 QingLu 是一款轻量、便携的 Windows 录屏工具。没有直播控制台，没有一堆用不上的设置：打开软件，点开始，录完点停止，文件就在那里。

它还有一个很多人真正需要的本事——**即时回放**。先开启缓冲，精彩瞬间发生之后再按保存键，就能拿到刚刚过去几分钟的录像，不用提前录制，也不用整天挂着录。

免费使用，赞赏自愿。核心功能不锁，不强制收费。

说实话，做它是因为我一直没找到一款真正方便好用的录屏软件：要么太重，要么太复杂。于是我干脆自己做了一个，先方便自己用。现在把它上架分享出来，如果你用着有什么不顺手、想加什么功能，欢迎告诉我，我会认真看、慢慢改。

## 为什么用轻录

- **打开就能录**：不用建场景、加来源、调半天参数，适合随手录操作、录问题、录教程、录游戏片段。
- **即时回放最近 N 分钟**：1 / 3 / 5 / 10 分钟可选，保存时缓冲不中断，可以反复保存。
- **系统声音和麦克风分开选**：只录电脑声音、只录人声、两个一起录，或者录无声视频，都由你决定。
- **声音比例可调**：系统声音和麦克风音量分别按百分比调（0–100%），录制前、录制中都能改，电脑声压人声时随手拉低就行。
- **全局快捷键**：默认 `Ctrl+Alt+F9` 开始/停止录制，`Ctrl+Alt+F8` 保存回放，`Ctrl+Alt+F10` 呼出窗口，全部可以改。
- **悬浮窗不会被录进去**：录制时顶部有黑白极简悬浮窗显示状态和时长，但它不会出现在录像里。
- **每次录完都能自己命名**：录制一结束就能直接给文件起名字，不用进文件夹重命名，也不用对着一堆日期命名的视频猜哪个是哪个。
- **后台待命**：关闭窗口后缩到系统托盘，快捷键随时呼出。
- **绿色便携**：无需安装，整个文件夹约 36 MB，配置、日志和录制文件默认都放在程序目录，不往 C 盘塞东西。
- **三语界面**：简体中文 / English / 繁體中文一键切换。
- **画质可选**：流畅、标准、高清、超清四档，最高 2560×1600 · 60fps，高于上限等比缩小、绝不拉伸。

## 快速开始

下载：[itch.io](https://fss041215.itch.io/qinglu) 或本仓库 Releases 里的 `QingLu-1.0.0-windows-x64.zip`。

1. 下载并解压，整个文件夹放在任意位置。
2. 双击 `QingLu.exe`。
3. 按 `Ctrl+Alt+F9` 开始录制，再按一次停止并保存，随手给文件起个名字。
4. 想保存刚刚过去的几分钟：先开启「即时回放」，需要时按 `Ctrl+Alt+F8`。

录制文件默认保存在程序目录的 `recordings` 文件夹，可在界面里修改保存位置。

## 系统要求

- Windows 10 1809 及以上（本地桌面会话；远程桌面和部分虚拟机环境可能不支持桌面复制采集）
- 使用麦克风时，需在系统隐私设置中允许桌面应用访问麦克风

## 免费与赞赏

轻录免费使用，全部功能开放。

如果它帮你省了时间，欢迎点界面右上角的「♥ 赞赏」支持作者继续维护。赞赏完全自愿，不赞赏也能正常使用全部功能。

## 说明

- 主程序未做数字签名，个别安全软件可能对未签名的新程序弹出询问；源码公开，可自行审查与重新打包。
- 本程序使用 FFmpeg（GPL v2 或更高版本）、SleekRec（MIT）、PyAudioWPatch（Apache 2.0）等开源组件，许可文件随程序分发。

---

# QingLu

**Open it. Record. Done.**

QingLu is a lightweight, portable screen recorder for Windows. No streaming dashboard, no scene setup, no clutter — open the app, press record, press stop, and your video is saved.

It also does the one thing people actually wish for: **instant replay**. Turn on the buffer first, and when something worth keeping happens, press save to get the last few minutes — no need to record everything in advance.

Free to use. Donations are voluntary and never required.

Honestly, I built QingLu because I could never find a screen recorder that was simply convenient: everything was either too heavy or too complicated. So I made one for myself first. Now I am sharing it — if something feels awkward or you wish it did more, tell me. I read feedback and keep improving it.

## Highlights

- **Instant replay**: keep the last 1 / 3 / 5 / 10 minutes and save on demand, repeatedly, without interrupting the buffer.
- **System audio and microphone, separately**: record either, both mixed together, or neither.
- **Adjustable volume mix**: set system audio and microphone levels separately (0–100%), before or during recording.
- **Global hotkeys**: `Ctrl+Alt+F9` record/stop, `Ctrl+Alt+F8` save replay, `Ctrl+Alt+F10` show/hide — all customizable.
- **Overlay that stays out of your video**: a minimal black-and-white recording indicator that never appears in the recording itself.
- **Rename right after saving**: name the file immediately instead of digging through folders later.
- **Portable**: no installation, about 36 MB total, settings and recordings stay in the app folder by default.
- **Trilingual UI**: Simplified Chinese / English / Traditional Chinese.
- **Quality presets**: up to 2560×1600 at 60fps, scaled proportionally, never stretched.

## Quick start

1. Download and unzip anywhere.
2. Run `QingLu.exe`.
3. Press `Ctrl+Alt+F9` to start, press again to stop and save.
4. For instant replay, enable it first, then press `Ctrl+Alt+F8` whenever you want to save the last few minutes.

## Requirements

- Windows 10 version 1809 or later, local desktop session

---

## 开发 / Development

- 运行环境：Windows 10 1809 及以上，Python 3.13。
- 依赖：`PyAudioWPatch`（系统声音 / 麦克风采集）。其余为 Python 标准库。
- 从源码运行：`python run_qinglu.py`
- 测试：`python -m pytest tests/`（或直接运行 `tests/` 下的测试文件）。

### FFmpeg 获取方式

录制依赖 `ffmpeg.exe`。正式发布包（Release zip）已内置裁剪版 FFmpeg；本仓库不存放该二进制文件。从源码运行时请二选一：

1. 把 `ffmpeg.exe` 放到 `vendor/bin/ffmpeg.exe`；或
2. 设置环境变量 `QINGLU_FFMPEG` 指向你自己的 `ffmpeg.exe`；或确保 `ffmpeg` 在系统 `PATH` 中。

发布包内置版本为 SleekRec 裁剪版 FFmpeg 6.1.1（含 libx264，支持桌面复制 ddagrab 采集），其 SHA256 为 `92a9f4b73091806a358668d4b5e40509d22f1db8dec5cdeef6faabd01af59e71`。

## 许可证 / License

- 轻录 QingLu 自有源码：MIT License，见 [LICENSE](LICENSE)。（版权署名暂用 “QingLu contributors”，待作者确认最终署名。）
- FFmpeg（含 libx264）：GPL v2 或更高版本，许可文本见 `vendor/licenses/ffmpeg-sleekrec-LICENSE.txt`，对应源码可从 FFmpeg 与 x264 上游获取。
- SleekRec：MIT License，见 `vendor/licenses/SleekRec-LICENSE.txt`。
- PyAudioWPatch：Apache License 2.0，见 `vendor/licenses/PyAudioWPatch-LICENSE.txt`。

第三方组件不属于 MIT 授权范围，分别遵循其各自许可。
