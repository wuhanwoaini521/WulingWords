"""词库数据加载与解析。

数据来自 ``data/CET4/*.json``（或用户自定义词库目录），每个文件是一个
无换行压缩的 JSON 数组，元素结构见 README「数据格式」一节。

- 路径解析不依赖当前工作目录：
  打包(PyInstaller)时基于 ``sys._MEIPASS``，源码运行时基于包所在目录；
- 已解析的词库文件按 (路径, mtime) 缓存在内存中，
  避免每次换词都重新读取/解析数 MB 的 JSON 造成卡顿。
"""

from __future__ import annotations

import json
import logging
import random
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

# 相对于程序根目录的内置词库位置（打包 --add-data "data;data" 后保持一致）
DATA_SUBDIR = Path("data") / "CET4"


def get_default_data_dir() -> Path:
    """返回内置词库目录的绝对路径。"""
    if getattr(sys, "frozen", False):
        # PyInstaller: 数据资源解压在 _MEIPASS 临时目录（或 onedir 的应用目录）
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent.parent
    return base / DATA_SUBDIR


# 文件解析缓存：{绝对路径: (mtime, 解析后的 list)}
_cache: dict[Path, tuple[float, list]] = {}


def _load_file(path: Path) -> list:
    """读取并解析单个词库文件，带 mtime 缓存。"""
    resolved = path.resolve()
    try:
        mtime = resolved.stat().st_mtime
    except OSError:
        raise FileNotFoundError(f"无法访问词库文件: {resolved}") from None

    cached = _cache.get(resolved)
    if cached is not None and cached[0] == mtime:
        return cached[1]

    with resolved.open("r", encoding="utf-8") as f:
        words = json.load(f)

    if not isinstance(words, list):
        raise ValueError(f"{resolved} 的内容必须是一个 list")

    if not words:
        raise ValueError(f"{resolved} 是空文件")

    _cache[resolved] = (mtime, words)
    logger.debug("已缓存词库 %s (%d 条)", resolved.name, len(words))
    return words


def load_random_word(data_dir: str | Path | None = None) -> dict:
    """随机选择一个 JSON 词库文件，再从中随机取一条单词记录。

    data_dir: 自定义词库目录；None 表示使用内置 ``data/CET4``。
    """
    directory = Path(data_dir) if data_dir else get_default_data_dir()

    json_files = sorted(directory.glob("*.json"))
    if not json_files:
        raise FileNotFoundError(f"词库目录下没有找到任何 .json 文件: {directory}")

    random_file = random.choice(json_files)
    words = _load_file(random_file)

    word_info = random.choice(words)

    if not isinstance(word_info, dict):
        raise ValueError(f"{random_file} 中的单词数据必须是 dict")

    return word_info


def get_first_list_value(
    data: dict, list_key: str, value_key: str, default: str = ""
) -> str:
    """取 ``data[list_key]`` 中第一条记录的 ``value_key`` 字段，缺失时返回默认值。"""
    items = data.get(list_key) or []

    if not isinstance(items, list) or not items:
        return default

    first_item = items[0] or {}

    if not isinstance(first_item, dict):
        return default

    return str(first_item.get(value_key) or default)
