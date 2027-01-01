"""三语界面文案层与配置语言字段测试。"""
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))

from qinglu import i18n  # noqa: E402
from qinglu.config import AppConfig, ConfigStore  # noqa: E402


@pytest.fixture(autouse=True)
def _restore_language():
    old = i18n.get_language()
    yield
    i18n.set_language(old)


def test_all_messages_have_three_nonempty_languages():
    assert len(i18n.LANGUAGES) == 3
    for key, triple in i18n.MESSAGES.items():
        assert len(triple) == 3, key
        assert all(isinstance(v, str) and v.strip() for v in triple), key


def test_lang_short_covers_all_languages():
    assert set(i18n.LANG_SHORT) == set(i18n.LANGUAGES)
    assert all(i18n.LANG_SHORT[code].strip() for code in i18n.LANGUAGES)


def test_three_languages_produce_distinct_strings():
    for key in ("btn_start_record", "sec_settings", "donate_btn", "footer", "overlay_save_btn"):
        values = [i18n.t_for(code, key) for code in i18n.LANGUAGES]
        assert len(set(values)) == 3, key


def test_switch_language_cycle_and_validation():
    i18n.set_language("zh-CN")
    assert i18n.next_language() == "en"
    assert i18n.next_language("en") == "zh-TW"
    assert i18n.next_language("zh-TW") == "zh-CN"
    i18n.set_language("en")
    assert i18n.get_language() == "en"
    with pytest.raises(ValueError):
        i18n.set_language("ja")


def test_t_uses_current_language_and_formats():
    i18n.set_language("zh-CN")
    assert i18n.t("btn_start_record") == "开始录制"
    i18n.set_language("en")
    assert i18n.t("btn_start_record") == "Start Recording"
    assert "3 min" in i18n.t("replay_hint", label="3 min", save="Save Replay")
    assert "Ctrl+Alt+F9" in i18n.t("status_ready", key="Ctrl+Alt+F9")
    assert "Ctrl+Alt+F8" in i18n.t("tray_replay_running", app="QingLu", key="Ctrl+Alt+F8")
    i18n.set_language("zh-TW")
    assert i18n.t("btn_start_record") == "開始錄製"
    assert i18n.t("nonexistent_key") == "nonexistent_key"


def test_duration_and_quality_labels():
    assert i18n.t_for("zh-CN", "dur_minutes", n=3) == "3 分钟"
    assert i18n.t_for("en", "dur_minutes", n=3) == "3 min"
    assert i18n.t_for("zh-TW", "dur_minutes", n=3) == "3 分鐘"
    assert i18n.t_for("en", "dur_seconds", n=30) == "30s"
    assert i18n.duration_label(180, "en") == "3 min"
    assert i18n.quality_label("high", "en") == "HD"
    assert i18n.quality_label("high", "zh-TW") == "高清"


def test_config_language_default_load_save_and_validation(tmp_path: Path):
    cfg_path = tmp_path / "config.json"
    store = ConfigStore(cfg_path, save_dir_default=str(tmp_path / "recordings"))
    assert store.get().language == "zh-CN"

    store.update(language="en")
    assert ConfigStore(cfg_path, save_dir_default=str(tmp_path / "recordings")).get().language == "en"

    with pytest.raises(ValueError):
        store.update(language="fr")
    assert store.get().language == "en"

    cfg_path.write_text('{"language": "zh-TW", "unknown": 1}', encoding="utf-8")
    assert ConfigStore(cfg_path, save_dir_default=str(tmp_path / "recordings")).get().language == "zh-TW"
    assert "language" in AppConfig().__dict__
