"""轻录界面文案：简体中文 / English / 繁體中文。

只负责界面显示文字，不参与任何录制、音频、回放或快捷键逻辑。
每个 key 对应固定顺序的三语元组：(zh-CN, en, zh-TW)。
"""
from __future__ import annotations

LANGUAGES: tuple[str, ...] = ("zh-CN", "en", "zh-TW")
DEFAULT_LANGUAGE = "zh-CN"

# 语言切换按钮上显示的短标签
LANG_SHORT: dict[str, str] = {
    "zh-CN": "简体",
    "en": "EN",
    "zh-TW": "繁體",
}

# 每条文案：(简体中文, English, 繁體中文)
MESSAGES: dict[str, tuple[str, str, str]] = {
    # ---- 品牌与标题栏 ----
    "window_title": ("轻录 QingLu", "QingLu Screen Recorder", "輕錄 QingLu"),
    "brand": ("轻录", "QingLu", "輕錄"),
    "brand_sub": ("QingLu", "Recorder", "QingLu"),
    "app_name": ("轻录", "QingLu", "輕錄"),
    "donate_btn": ("赞赏", "Support", "讚賞"),

    # ---- 顶部状态卡 ----
    "status_start_replay_auto": ("马上开始缓冲画面，窗口即将自动隐藏", "Buffering starts now; window will hide", "馬上開始緩衝畫面，視窗即將自動隱藏"),
    "status_start_replay": ("正在开启回放缓冲，马上开始", "Starting replay buffer…", "正在開啟回放緩衝，馬上開始"),
    "title_start_replay": ("正在开启即时回放…", "Starting Instant Replay…", "正在開啟即時回放…"),
    "status_start_record_auto": ("马上开始，窗口即将自动隐藏", "Starting now; window will hide", "馬上開始，視窗即將自動隱藏"),
    "status_start_record": ("正在准备录制引擎，马上开始", "Preparing recorder…", "正在準備錄製引擎，馬上開始"),
    "title_start_record": ("正在启动录制…", "Starting recording…", "正在啟動錄製…"),
    "title_saving_replay": ("正在保存回放…", "Saving replay…", "正在儲存回放…"),
    "status_saving_replay": ("正在合并最近 {label} 的画面，请稍候", "Merging the last {label} of footage…", "正在合併最近 {label} 的畫面，請稍候"),
    "title_replay_running": ("即时回放中 {elapsed}", "Instant Replay {elapsed}", "即時回放中 {elapsed}"),
    "status_replay_running": ("持续缓冲最近 {label} · 按 {key} 或「{save}」立即保存", "Buffering last {label} · Press {key} or {save} to save", "持續緩衝最近 {label} · 按 {key} 或「{save}」立即儲存"),
    "title_recording": ("录制中 {elapsed}", "Recording {elapsed}", "錄製中 {elapsed}"),
    "status_record_remaining": ("剩余 {remaining} · {quality}", "{remaining} left · {quality}", "剩餘 {remaining} · {quality}"),
    "status_record_unlimited": ("不限时长 · {quality}", "Unlimited · {quality}", "不限時長 · {quality}"),
    "title_stopping_replay": ("正在结束即时回放…", "Stopping Instant Replay…", "正在結束即時回放…"),
    "status_stopping_replay": ("正在清理回放缓冲，稍候即可重新开始", "Clearing replay buffer…", "正在清理回放緩衝，稍候即可重新開始"),
    "title_stopping_record": ("正在保存视频…", "Saving video…", "正在儲存影片…"),
    "status_stopping_record": ("正在写入视频文件，请稍候", "Writing video file…", "正在寫入影片檔案，請稍候"),
    "title_ready": ("准备就绪", "Ready", "準備就緒"),
    "status_ready": ("按 {key} 随时开始录制；窗口隐藏后依然有效", "Press {key} to start recording anywhere", "按 {key} 隨時開始錄製；視窗隱藏後依然有效"),
    "status_ready_no_hk": ("录制快捷键不可用，请点击下方「全局快捷键」重新设置", "Record hotkey unavailable; set it below", "錄製快捷鍵不可用，請點擊下方「全域快捷鍵」重新設定"),

    # ---- 主操作按钮与快捷键提示 ----
    "btn_instant_replay": ("即时回放", "Instant Replay", "即時回放"),
    "btn_end_replay": ("结束回放", "Stop Replay", "結束回放"),
    "btn_start_record": ("开始录制", "Start Recording", "開始錄製"),
    "btn_save_replay": ("保存回放", "Save Replay", "儲存回放"),
    "btn_buffering": ("正在缓冲…", "Buffering…", "正在緩衝…"),
    "btn_saving": ("正在保存…", "Saving…", "正在儲存…"),
    "btn_cancel_start": ("取消启动", "Cancel", "取消啟動"),
    "btn_stop_record": ("停止录制", "Stop Recording", "停止錄製"),
    "cap_replay_buffering": ("正在缓冲回放…", "Buffering replay…", "正在緩衝回放…"),
    "cap_save_replay": ("保存回放  {key}", "Save Replay  {key}", "儲存回放  {key}"),
    "cap_capture_record": ("正在设置录制快捷键…", "Setting record hotkey…", "正在設定錄製快捷鍵…"),
    "cap_capture_replay": ("正在设置回放快捷键…", "Setting replay hotkey…", "正在設定回放快捷鍵…"),
    "cap_hk_record_error": ("录制快捷键未生效，点击下方重新设置", "Record hotkey failed; click below to reset", "錄製快捷鍵未生效，點擊下方重新設定"),
    "cap_hk_replay_error": ("回放快捷键未生效，点击下方重新设置", "Replay hotkey failed; click below to reset", "回放快捷鍵未生效，點擊下方重新設定"),
    "cap_hk_record": ("快捷键  {key}", "Hotkey  {key}", "快捷鍵  {key}"),

    # ---- 设置区：标签与时长 ----
    "sec_settings": ("录制设置", "Recording Settings", "錄製設定"),
    "lock_replay": ("即时回放中，设置已锁定", "Settings locked during replay", "即時回放中，設定已鎖定"),
    "lock_record": ("录制中，设置已锁定", "Settings locked while recording", "錄製中，設定已鎖定"),
    "label_duration": ("录制时长", "Duration", "錄製時長"),
    "dur_unlimited": ("不限", "Unlimited", "不限"),
    "dur_seconds": ("{n} 秒", "{n}s", "{n} 秒"),
    "dur_minutes": ("{n} 分钟", "{n} min", "{n} 分鐘"),
    "dur_custom": ("自定义", "Custom", "自訂"),
    "dur_unit": ("秒", "s", "秒"),
    "dur_hint": ("到设定时长自动停止；0 表示不限时长，可直接输入秒数", "Auto-stop at the set time; 0 = unlimited, or type seconds", "到設定時長自動停止；0 表示不限時長，可直接輸入秒數"),

    # ---- 设置区：画质 ----
    "label_quality": ("录制画质", "Quality", "錄製畫質"),
    "quality_smooth": ("流畅", "Smooth", "流暢"),
    "quality_standard": ("标准", "Standard", "標準"),
    "quality_high": ("高清", "HD", "高清"),
    "quality_ultra": ("超清", "Ultra", "超清"),

    # ---- 设置区：即时回放时长 ----
    "label_replay": ("回放时长", "Replay", "回放時長"),
    "replay_hint": ("开启即时回放后持续缓冲最近 {label} 的画面，按回放快捷键或「{save}」立即保存（缓冲不中断）", "Buffering the last {label}; press the hotkey or {save} to save without interruption", "開啟即時回放後持續緩衝最近 {label} 的畫面，按回放快捷鍵或「{save}」立即儲存（緩衝不中斷）"),

    # ---- 设置区：保存位置 ----
    "label_path": ("保存位置", "Save Path", "儲存位置"),
    "path_hint": ("录制完成的 MP4 视频会保存到此文件夹", "Finished MP4 videos are saved here", "錄製完成的 MP4 影片會儲存到此資料夾"),
    "btn_browse": ("浏览…", "Browse…", "瀏覽…"),
    "btn_open": ("打开", "Open", "開啟"),

    # ---- 设置区：全局快捷键 ----
    "label_hotkey": ("全局快捷键", "Hotkeys", "全域快捷鍵"),
    "hk_record": ("开始/停止", "Record", "開始/停止"),
    "hk_replay": ("保存回放", "Replay", "儲存回放"),
    "hk_show": ("呼出窗口", "Show", "喚出視窗"),
    "hk_capturing": ("请按下快捷键…", "Press keys…", "請按下快捷鍵…"),
    "hk_hint_capture": ("请直接按下新的组合键，按 Esc 取消", "Press a new combo; Esc to cancel", "請直接按下新的組合鍵，按 Esc 取消"),
    "hk_hint_default": ("点击输入框后按下组合键，Esc 取消 · 需含 Ctrl / Alt / Shift / Win（F1~F24 可单用）", "Click a field and press a combo · Include Ctrl / Alt / Shift / Win (F1–F24 alone OK)", "點擊輸入框後按下組合鍵，Esc 取消 · 需含 Ctrl / Alt / Shift / Win（F1~F24 可單用）"),
    "hk_error_invalid": ("{label}快捷键不可用：{detail}", "{label} hotkey unavailable: {detail}", "{label}快捷鍵不可用：{detail}"),
    "hk_error_duplicate": ("该组合键已用于另一个动作，请换一个", "That combo is already in use; choose another", "該組合鍵已用於另一個動作，請換一個"),
    "hk_error_save": ("保存快捷键失败：{detail}", "Failed to save hotkey: {detail}", "儲存快捷鍵失敗：{detail}"),
    "hk_ok_updated": ("已更新为 {combo}", "Updated to {combo}", "已更新為 {combo}"),
    "hk_live_modifier": ("需要包含 Ctrl / Alt / Shift / Win（F1~F24 可单用），请重新按下", "Include Ctrl / Alt / Shift / Win (F1–F24 alone OK)", "需包含 Ctrl / Alt / Shift / Win（F1~F24 可單用），請重新按下"),

    # ---- 设置区：选项 ----
    "opt_draw_mouse": ("显示鼠标指针", "Show cursor", "顯示滑鼠指標"),
    "opt_hide_on_start": ("开始录制时自动隐藏窗口", "Hide window on start", "開始錄製時自動隱藏視窗"),
    "opt_show_on_stop": ("停止后显示主窗口", "Show window on stop", "停止後顯示主視窗"),
    "opt_capture_system": ("录制系统声音", "System audio", "錄製系統聲音"),
    "opt_capture_mic": ("录制麦克风", "Microphone", "錄製麥克風"),
    "opt_show_overlay": ("显示录制悬浮窗", "Floating overlay", "顯示錄製懸浮窗"),
    "label_volume": ("录制音量", "Volume", "錄製音量"),
    "vol_sys": ("系统声音", "System", "系統聲音"),
    "vol_mic": ("麦克风", "Mic", "麥克風"),
    "volume_hint": ("两条滑块分别调节系统声音与麦克风的录入音量（0–100%），录制中也可实时拖动", "Sliders set System / Mic capture levels (0–100%); adjustable live while recording", "兩條滑桿分別調整系統聲音與麥克風的錄入音量（0–100%），錄製中亦可即時拖動"),
    "audio_hint": ("系统声音 = 电脑内部播放的声音；麦克风 = 外界语音输入，两者可分开开关，同时录制会自动混音", "System audio = PC sound; Microphone = voice input. Toggle independently; both are mixed automatically", "系統聲音 = 電腦內部播放的聲音；麥克風 = 外界語音輸入，兩者可分開開關，同時錄製會自動混音"),

    # ---- 最近录制与命名 ----
    "recent_label": ("最近录制", "Recent", "最近錄製"),
    "meta_duration": ("时长 {d}", "Duration {d}", "時長 {d}"),
    "btn_save_name": ("保存名称", "Save Name", "儲存名稱"),
    "btn_play": ("播放", "Play", "播放"),
    "btn_reveal": ("打开文件夹", "Open Folder", "開啟資料夾"),
    "recent_empty_title": ("还没有录制文件", "No recordings yet", "還沒有錄製檔案"),
    "recent_empty_meta": ("完成一次录制后，可在这里播放、打开位置或直接改文件名", "After recording, play, open the folder or rename it here", "完成一次錄製後，可在此播放、開啟位置或直接改檔案名稱"),
    "flash_invalid_name": ("文件名无效", "Invalid file name", "檔案名稱無效"),
    "flash_duplicate_name": ("同名文件已存在", "File already exists", "同名檔案已存在"),
    "flash_duplicate_sub": ("文件夹里已经有「{name}」，请换一个名字", "\"{name}\" already exists; pick another name", "「{name}」已存在，請換個名稱"),
    "flash_rename_failed": ("重命名失败", "Rename failed", "重新命名失敗"),
    "flash_name_saved": ("已保存文件名", "Name saved", "已儲存檔案名稱"),
    "flash_name_saved_sub": ("{name} · 已保存到 {folder}", "{name} · Saved to {folder}", "{name} · 已儲存到 {folder}"),
    "flash_duration_range": ("录制时长超出范围", "Duration out of range", "錄製時長超出範圍"),
    "flash_duration_hint": ("请输入 0 ~ 86400 之间的秒数（0 表示不限时长）", "Enter seconds between 0 and 86400 (0 = unlimited)", "請輸入 0 ~ 86400 之間的秒數（0 表示不限時長）"),
    "flash_settings_failed": ("设置保存失败", "Failed to save settings", "設定儲存失敗"),
    "flash_empty_path": ("保存位置不能为空", "Save folder cannot be empty", "儲存位置不能為空"),
    "flash_empty_path_sub": ("请点击「{browse}」选择文件夹，或直接输入完整路径", "Click {browse} to choose a folder or enter a full path", "請點擊「{browse}」選擇資料夾，或直接輸入完整路徑"),
    "flash_bad_folder": ("无法使用该文件夹", "Cannot use this folder", "無法使用該資料夾"),
    "not_folder": ("目标不是文件夹", "Not a folder", "目標不是資料夾"),
    "flash_open_folder_failed": ("无法打开文件夹", "Cannot open folder", "無法開啟資料夾"),
    "flash_file_missing": ("文件不存在", "File not found", "檔案不存在"),
    "flash_file_missing_sub": ("{name} 可能已被移动或删除", "{name} may have been moved or deleted", "{name} 可能已被移動或刪除"),
    "flash_play_failed": ("无法播放视频", "Cannot play video", "無法播放影片"),
    "flash_start_failed": ("无法开始录制", "Cannot start recording", "無法開始錄製"),
    "flash_start_replay_failed": ("无法开启即时回放", "Cannot start Instant Replay", "無法開啟即時回放"),
    "flash_save_replay_failed": ("无法保存回放", "Cannot save replay", "無法儲存回放"),
    "flash_record_failed": ("录制失败", "Recording failed", "錄製失敗"),
    "flash_replay_interrupted": ("即时回放中断", "Instant Replay interrupted", "即時回放中斷"),
    "flash_saving_replay_failed": ("保存回放失败", "Failed to save replay", "儲存回放失敗"),
    "flash_saved": ("已保存", "Saved", "已儲存"),
    "flash_saved_sub": ("{name} · 时长 {d} · {size}", "{name} · {d} · {size}", "{name} · 時長 {d} · {size}"),
    "flash_replay_saved": ("已保存回放", "Replay saved", "已儲存回放"),
    "flash_replay_saved_sub": ("{name} · 最近 {label} · {size}", "{name} · Last {label} · {size}", "{name} · 最近 {label} · {size}"),

    # ---- 赞赏弹层 ----
    "donate_title": ("赞赏", "Support", "讚賞"),
    "donate_subtitle": ("感谢使用，有修改意见可以给我", "Thanks for using QingLu", "感謝使用，有意見歡迎告訴我"),
    "donate_qr_missing": ("赞赏码图片缺失，请重新解压完整程序", "Donation QR image missing; please reinstall", "讚賞碼圖片缺失，請重新解壓完整程式"),
    "donate_caption": ("Born 的赞赏码", "Born's Donation QR", "Born 的讚賞碼"),
    "donate_hint": ("打开微信扫一扫，感谢你的支持", "Scan with WeChat — thank you!", "開啟微信掃一掃，感謝你的支持"),
    "donate_close": ("关闭", "Close", "關閉"),

    # ---- 页脚 ----
    "footer": ("关闭后仍在后台运行 · {show} 呼出窗口 · {rec} 录制 · {rep} 保存回放", "Runs in background · {show} Show · {rec} Record · {rep} Save Replay", "關閉後仍在背景執行 · {show} 喚出視窗 · {rec} 錄製 · {rep} 儲存回放"),

    # ---- 托盘提示与菜单 ----
    "tray_start_replay": ("{app} · 正在开启即时回放…", "{app} · Starting Instant Replay…", "{app} · 正在開啟即時回放…"),
    "tray_start_record": ("{app} · 正在启动录制…", "{app} · Starting recording…", "{app} · 正在啟動錄製…"),
    "tray_saving_replay": ("{app} · 正在保存回放…", "{app} · Saving replay…", "{app} · 正在儲存回放…"),
    "tray_replay_running": ("{app} · 即时回放中（{key} 保存）", "{app} · Instant Replay ({key} to save)", "{app} · 即時回放中（{key} 儲存）"),
    "tray_recording": ("{app} · 录制中 {elapsed}", "{app} · Recording {elapsed}", "{app} · 錄製中 {elapsed}"),
    "tray_recording_remain": ("（剩余 {remaining}）", "({remaining} left)", "（剩餘 {remaining}）"),
    "tray_stopping_replay": ("{app} · 正在结束即时回放…", "{app} · Stopping Instant Replay…", "{app} · 正在結束即時回放…"),
    "tray_stopping_record": ("{app} · 正在保存视频…", "{app} · Saving video…", "{app} · 正在儲存影片…"),
    "tray_ready": ("{app} · 已就绪（{key} 开始/停止）", "{app} · Ready ({key} to record)", "{app} · 已就緒（{key} 開始/停止）"),
    "menu_show": ("显示主窗口\t{key}", "Show Window\t{key}", "顯示主視窗\t{key}"),
    "menu_start_record": ("开始录制\t{key}", "Start Recording\t{key}", "開始錄製\t{key}"),
    "menu_start_replay": ("开启即时回放\t{key}", "Instant Replay\t{key}", "開啟即時回放\t{key}"),
    "menu_saving_replay": ("正在保存回放…", "Saving replay…", "正在儲存回放…"),
    "menu_save_replay": ("保存最近回放\t{key}", "Save Replay\t{key}", "儲存最近回放\t{key}"),
    "menu_end_replay": ("结束即时回放", "Stop Instant Replay", "結束即時回放"),
    "menu_stop_record": ("停止录制\t{key}", "Stop Recording\t{key}", "停止錄製\t{key}"),
    "menu_saving_video": ("正在保存视频…", "Saving video…", "正在儲存影片…"),
    "menu_open_dir": ("打开保存文件夹", "Open Save Folder", "開啟儲存資料夾"),
    "menu_exit": ("退出{qinglu}", "Exit {app}", "退出{qinglu}"),
    "balloon_replay_started": ("即时回放已开启", "Instant Replay started", "即時回放已開啟"),
    "balloon_replay_started_sub": ("正在缓冲最近 {label}，再按 {key} 即可保存。", "Buffering last {label}; press {key} again to save.", "正在緩衝最近 {label}，再按 {key} 即可儲存。"),
    "balloon_replay_saved": ("回放已保存", "Replay saved", "回放已儲存"),
    "balloon_record_saved": ("录制已保存", "Recording saved", "錄製已儲存"),
    "balloon_tray_hint": ("{app} 仍在后台运行", "{app} is still running", "{app} 仍在背景執行"),
    "balloon_show_hotkey": ("按 {key} 随时呼出窗口", "Press {key} to show the window", "按 {key} 隨時喚出視窗"),
    "balloon_show_click": ("单击托盘图标可重新打开窗口", "Click the tray icon to reopen", "單擊托盤圖示可重新開啟視窗"),
    "balloon_record_hotkey": ("按 {key} 可在任何地方开始或停止录制", "Press {key} anywhere to start or stop recording", "按 {key} 可在任何地方開始或停止錄製"),
    "balloon_record_tray": ("可在托盘菜单中开始或停止录制", "Use the tray menu to record", "可在托盤選單中開始或停止錄製"),

    # ---- 悬浮窗 ----
    "overlay_recording": ("录制中 {elapsed}", "Rec {elapsed}", "錄製中 {elapsed}"),
    "overlay_recording_remain": ("录制中 {elapsed} · 余 {remain}", "Rec {elapsed} · {remain} left", "錄製中 {elapsed} · 餘 {remain}"),
    "overlay_replay": ("即时回放 {label}", "Replay {label}", "即時回放 {label}"),
    "overlay_start_replay": ("正在开启即时回放…", "Starting replay…", "正在開啟即時回放…"),
    "overlay_start_record": ("正在启动录制…", "Starting…", "正在啟動錄製…"),
    "overlay_saving_replay": ("正在保存回放…", "Saving replay…", "正在儲存回放…"),
    "overlay_saved": ("已保存回放", "Saved", "已儲存回放"),
    "overlay_stopping_replay": ("正在结束回放…", "Stopping replay…", "正在結束回放…"),
    "overlay_saving_video": ("正在保存视频…", "Saving video…", "正在儲存影片…"),
    "overlay_save_btn": ("保存", "Save", "儲存"),
}

# 三语完整性校验（导入时立即发现漏项）
for _key, _triple in MESSAGES.items():
    if len(_triple) != len(LANGUAGES) or not all(isinstance(v, str) and v for v in _triple):
        raise ValueError(f"文案 {_key!r} 缺少某种语言")

_LANG_INDEX = {code: i for i, code in enumerate(LANGUAGES)}
_language = DEFAULT_LANGUAGE


def is_valid_language(code: str) -> bool:
    return code in _LANG_INDEX


def get_language() -> str:
    return _language


def set_language(code: str) -> str:
    global _language
    if not is_valid_language(code):
        raise ValueError(f"不支持的语言：{code}")
    _language = code
    return _language


def next_language(code: str | None = None) -> str:
    """按 简体 -> EN -> 繁體 -> 简体 循环。"""
    current = code or _language
    idx = _LANG_INDEX[current]
    return LANGUAGES[(idx + 1) % len(LANGUAGES)]


def t(msg_key: str, **kwargs: object) -> str:
    """按当前语言取文案；可选 format 参数。未知 key 回退为 key 本身。

    注意第一个形参不用 `key`，以免与文案里的 `{key}` 快捷键参数冲突。
    """
    triple = MESSAGES.get(msg_key)
    if triple is None:
        return msg_key
    text = triple[_LANG_INDEX.get(_language, 0)]
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, ValueError):
            return text
    return text


def t_for(lang: str, msg_key: str, **kwargs: object) -> str:
    """按指定语言取文案（便于测试与生成）。"""
    triple = MESSAGES.get(msg_key)
    if triple is None:
        return msg_key
    text = triple[_LANG_INDEX.get(lang, 0)]
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, ValueError):
            return text
    return text


def duration_label(secs: int, lang: str | None = None) -> str:
    """本地化时长短标签，如 '3 分钟' / '3 min' / '3 分鐘'。"""
    code = lang or _language
    if secs >= 60 and secs % 60 == 0:
        return t_for(code, "dur_minutes", n=secs // 60)
    return t_for(code, "dur_seconds", n=secs)


def quality_label(key: str, lang: str | None = None) -> str:
    return t_for(lang or _language, f"quality_{key}")
