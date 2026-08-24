"""data_loader 单元测试（纯 Python，无需 Qt 环境）。"""

import json
import tempfile
import unittest
from pathlib import Path

from selfword import data_loader
from selfword.data_loader import (
    get_default_data_dir,
    get_first_list_value,
    load_random_word,
)

WORD = {
    "word": "test",
    "us": "test",
    "uk": "test",
    "translations": [{"translation": "测试", "type": "n"}],
    "sentences": [{"sentence": "This is a test.", "translation": "这是一个测试。"}],
}


class LoadRandomWordTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data_dir = Path(self.tmp.name)
        (self.data_dir / "a.json").write_text(
            json.dumps([WORD]), encoding="utf-8"
        )

    def test_loads_from_custom_dir(self):
        word = load_random_word(self.data_dir)
        self.assertEqual(word["word"], "test")

    def test_missing_dir_raises_filenotfound(self):
        with self.assertRaises(FileNotFoundError):
            load_random_word(self.data_dir / "nope")

    def test_empty_directory_raises(self):
        empty = self.data_dir / "empty"
        empty.mkdir()
        with self.assertRaises(FileNotFoundError):
            load_random_word(empty)

    def test_non_list_file_raises_valueerror(self):
        bad_dir = self.data_dir / "bad"
        bad_dir.mkdir()
        (bad_dir / "only.json").write_text('{"not": "a list"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            load_random_word(bad_dir)

    def test_entry_not_dict_raises(self):
        (self.data_dir / "c.json").write_text('[1, 2]', encoding="utf-8")
        for _ in range(20):  # 随机选中 c.json 才会抛错
            try:
                load_random_word(self.data_dir)
            except ValueError:
                break
        else:
            self.fail("从未随机到非 dict 记录（或校验未生效）")

    def test_cache_reuses_parsed_file(self):
        import json as json_mod
        calls = []
        original_loads = data_loader.json.loads

        def counting_loads(*args, **kwargs):
            calls.append(1)
            return original_loads(*args, **kwargs)

        data_loader.json.loads = counting_loads
        try:
            load_random_word(self.data_dir)
            first_count = len(calls)
            for _ in range(5):
                load_random_word(self.data_dir)
            self.assertEqual(len(calls), first_count)  # 缓存命中，不再重新解析
        finally:
            data_loader.json.loads = original_loads

    def test_cache_invalidated_by_mtime_change(self):
        load_random_word(self.data_dir)
        new_word = dict(WORD, word="updated")
        path = self.data_dir / "a.json"
        import os
        stat_before = path.stat()
        path.write_text(json.dumps([new_word]), encoding="utf-8")
        # 保证 mtime 变化（某些文件系统精度为 1s）
        os.utime(path, ns=(stat_before.st_mtime_ns + 2_000_000,) * 2)
        word = load_random_word(self.data_dir)
        self.assertEqual(word["word"], "updated")


class DefaultDataDirTest(unittest.TestCase):
    def test_default_dir_exists_in_source_checkout(self):
        data_dir = get_default_data_dir()
        self.assertTrue(data_dir.is_absolute())
        self.assertTrue(data_dir.exists(), f"内置词库目录不存在: {data_dir}")
        self.assertTrue(any(data_dir.glob("*.json")))


class GetFirstListValueTest(unittest.TestCase):
    def test_returns_first_value(self):
        data = {"translations": [{"translation": "测试"}, {"translation": "第二"}]}
        self.assertEqual(get_first_list_value(data, "translations", "translation"), "测试")

    def test_defaults_on_missing_or_malformed(self):
        self.assertEqual(get_first_list_value({}, "t", "v", "默认"), "默认")
        self.assertEqual(get_first_list_value({"t": []}, "t", "v", "默认"), "默认")
        self.assertEqual(
            get_first_list_value({"t": ["not-dict"]}, "t", "v", "默认"), "默认"
        )
        self.assertEqual(
            get_first_list_value({"t": [{"other": 1}]}, "t", "v", "默认"), "默认"
        )


if __name__ == "__main__":
    unittest.main()
