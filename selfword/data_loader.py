"""词库数据加载与解析。

数据来自 ``data/CET4/*.json``，每个文件是一个无换行压缩的 JSON 数组，
元素结构见 README「数据格式」一节。
"""

import json
import random
from pathlib import Path

# 注意：程序使用相对路径，打包后运行 exe 时工作目录必须是 exe 所在目录
DATA_DIR = Path("data/CET4")


def load_random_word() -> dict:
    """随机选择一个 JSON 词库文件，再从中随机取一条单词记录。"""
    json_files = list(DATA_DIR.glob("*.json"))
    if not json_files:
        raise FileNotFoundError("json 文件夹下没有找到任何 .json 文件")

    random_file = random.choice(json_files)

    with random_file.open("r", encoding="utf-8") as f:
        words = json.load(f)

    if not isinstance(words, list):
        raise ValueError(f"{random_file} 的内容必须是一个 list")

    if not words:
        raise ValueError(f"{random_file} 是空文件")

    word_info = random.choice(words)

    if not isinstance(word_info, dict):
        raise ValueError(f"{random_file} 中的单词数据必须是 dict")

    return word_info


def get_first_list_value(data: dict, list_key: str, value_key: str, default: str = "") -> str:
    """取 ``data[list_key]`` 中第一条记录的 ``value_key`` 字段，缺失时返回默认值。"""
    items = data.get(list_key) or []

    if not isinstance(items, list) or not items:
        return default

    first_item = items[0] or {}

    if not isinstance(first_item, dict):
        return default

    return str(first_item.get(value_key) or default)
