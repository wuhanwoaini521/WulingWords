"""ConfigManager 单元测试（纯 Python，无需 Qt 环境）。

运行方式::

    python -m unittest discover -s tests -v
"""

import json
import tempfile
import unittest
from pathlib import Path

from selfword.config import (
    AppConfig,
    ConfigManager,
    _coerce_bool,
    _coerce_int,
    _coerce_str,
    fields,
)


class ConfigManagerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "config.json"
        self.manager = ConfigManager(self.path)

    # ------------------------------------------------------------ 加载

    def test_missing_file_returns_defaults(self):
        cfg = self.manager.load()
        self.assertEqual(cfg, AppConfig())
        self.assertFalse(self.path.exists())  # 不应意外创建文件

    def test_roundtrip_save_load(self):
        cfg = AppConfig(
            auto_switch_minutes=15,
            vocab_dir="D:/words",
            auto_refresh_seconds=7,
            auto_move_enabled=False,
            clean_threshold=88,
        )
        self.assertTrue(self.manager.save(cfg))
        loaded = ConfigManager(self.path).load()
        self.assertEqual(loaded, cfg)

    def test_partial_config_fills_defaults(self):
        self.path.write_text(
            json.dumps({"auto_switch_minutes": 9}), encoding="utf-8"
        )
        cfg = self.manager.load()
        self.assertEqual(cfg.auto_switch_minutes, 9)
        self.assertEqual(cfg.auto_refresh_seconds, AppConfig().auto_refresh_seconds)
        self.assertTrue(cfg.auto_move_enabled)

    def test_corrupt_json_falls_back_to_defaults_and_backup(self):
        self.path.write_text("{not valid json", encoding="utf-8")
        cfg = self.manager.load()
        self.assertEqual(cfg, AppConfig())
        backup = self.path.with_suffix(".json.bak")
        self.assertTrue(backup.exists())

    def test_non_dict_top_level_falls_back(self):
        self.path.write_text("[1, 2, 3]", encoding="utf-8")
        self.assertEqual(self.manager.load(), AppConfig())

    def test_out_of_range_int_is_clamped(self):
        self.path.write_text(
            json.dumps({"auto_switch_minutes": 0,
                        "auto_refresh_seconds": 999,
                        "clean_threshold": -5}),
            encoding="utf-8",
        )
        cfg = self.manager.load()
        self.assertEqual(cfg.auto_switch_minutes, 1)   # 下限
        self.assertEqual(cfg.auto_refresh_seconds, 60)  # 上限
        self.assertEqual(cfg.clean_threshold, 0)

    def test_wrong_types_are_coerced_or_defaulted(self):
        raw = {
            "auto_switch_minutes": "12",       # 数字字符串 → 可转换
            "auto_refresh_seconds": None,      # 无法转换 → 默认值
            "auto_move_enabled": "false",      # 字符串布尔 → False
            "vocab_dir": 123,                  # 非 str → 默认空串
        }
        self.path.write_text(json.dumps(raw), encoding="utf-8")
        cfg = self.manager.load()
        self.assertEqual(cfg.auto_switch_minutes, 12)
        self.assertEqual(cfg.auto_refresh_seconds, AppConfig().auto_refresh_seconds)
        self.assertFalse(cfg.auto_move_enabled)
        self.assertEqual(cfg.vocab_dir, "")

    def test_unknown_keys_are_ignored(self):
        self.path.write_text(
            json.dumps({"future_option": "whatever",
                        "auto_switch_minutes": 5}),
            encoding="utf-8",
        )
        self.assertEqual(self.manager.load().auto_switch_minutes, 5)

    # ------------------------------------------------------------ 保存

    def test_save_creates_parent_dirs(self):
        deep = Path(self.tmp.name) / "a" / "b" / "config.json"
        self.assertTrue(ConfigManager(deep).save(AppConfig()))
        self.assertTrue(deep.exists())

    def test_failed_write_returns_false_not_raises(self):
        # 目录路径当作文件路径写入，必然失败但不应抛异常
        bad = ConfigManager(Path(self.tmp.name))  # 指向目录本身
        self.assertFalse(bad.save(AppConfig()))

    def test_no_tmp_file_left_after_save(self):
        self.manager.save(AppConfig())
        leftovers = list(Path(self.tmp.name).glob("*.tmp"))
        self.assertEqual(leftovers, [])


class CoerceHelperTest(unittest.TestCase):
    def test_coerce_int(self):
        self.assertEqual(_coerce_int("42", 0, 1, 100), 42)
        self.assertEqual(_coerce_int("abc", 0, 1, 100), 0)
        self.assertEqual(_coerce_int(True, 0, 1, 100), 0)   # bool 不是 int
        self.assertEqual(_coerce_int(500, 0, 1, 100), 100)  # 钳制

    def test_coerce_bool(self):
        for value in (True, 1, "true", "Yes", "ON"):
            self.assertTrue(_coerce_bool(value, False), value)
        for value in (False, 0, "false", "No", "OFF"):
            self.assertFalse(_coerce_bool(value, True), value)
        self.assertTrue(_coerce_bool("junk", True))     # 无效取值用默认
        self.assertIs(_coerce_bool(None, False), False)

    def test_coerce_str(self):
        self.assertEqual(_coerce_str("  x  ", ""), "x")
        self.assertEqual(_coerce_str(123, "d"), "d")

    def test_all_fields_have_rules(self):
        """防止新增字段漏登记校验规则。"""
        known = {"auto_switch_minutes", "auto_refresh_seconds", "clean_threshold",
                 "auto_move_enabled", "vocab_dir"}
        self.assertEqual({f.name for f in fields(AppConfig)}, known)


if __name__ == "__main__":
    unittest.main()
