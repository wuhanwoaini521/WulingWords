"""应用配置管理。

设计原则：
- 不依赖 Qt：config / data_loader 保持纯 Python，方便单元测试与复用；
- 单一 JSON 配置文件，直观、可备份、可手动编辑；
- 读取时对每个字段做类型纠正 + 范围钳制，配置损坏/缺失时回退默认值，
  保证程序永远能以合法配置启动；
- 写入使用"临时文件 + 原子替换"，避免写一半崩溃导致配置损坏。

配置文件位置：
- Windows:   %APPDATA%/WulingWords/config.json
- 其他平台:  ~/.config/WulingWords/config.json（遵循 XDG 惯例）
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

logger = logging.getLogger(__name__)

APP_NAME = "WulingWords"
CONFIG_FILE_NAME = "config.json"


@dataclass
class AppConfig:
    """全部可配置项及默认值。

    新增配置项时只需在这里加字段并在 _FIELD_RULES 中登记规则，
    load/save 与设置对话框无需改动解析逻辑。
    """

    # ---- 基础设置 ----
    # 自动换词间隔（分钟），1 ~ 120
    auto_switch_minutes: int = 3
    # 自定义词库目录（含 *.json 的目录）；空字符串表示使用内置 CET-4 词库
    vocab_dir: str = ""

    # ---- 背景自适应 ----
    # 背景检测刷新间隔（秒），1 ~ 60；越小反应越快但 CPU 占用越高
    auto_refresh_seconds: int = 2
    # 背景杂乱时是否自动移动窗口到更干净的位置
    auto_move_enabled: bool = True
    # 背景"干净"判定阈值：综合杂乱度(std + 0.5*contrast)低于该值视为干净。
    # 越大越容易判定为杂乱、越倾向于移动窗口。0 ~ 200
    clean_threshold: int = 40


# 字段校验规则：(最小值, 最大值)，int 字段超出范围时钳制到边界
_INT_BOUNDS: dict[str, tuple[int, int]] = {
    "auto_switch_minutes": (1, 120),
    "auto_refresh_seconds": (1, 60),
    "clean_threshold": (0, 200),
}

_BOOL_FIELDS = {"auto_move_enabled"}
_STR_FIELDS = {"vocab_dir"}


def default_config_dir() -> Path:
    """返回配置目录（不存在时不创建）。"""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / APP_NAME
    return Path.home() / ".config" / APP_NAME


def default_config_file() -> Path:
    return default_config_dir() / CONFIG_FILE_NAME


def _coerce_int(value, default: int, lo: int, hi: int) -> int:
    """尽力把 value 转为 [lo, hi] 内的整数，失败则用默认值。"""
    if isinstance(value, bool):
        return default
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, result))


def _coerce_bool(value, default: bool) -> bool:
    """接受真正的 bool 以及 0/1、"true"/"false" 等常见手写取值。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "on"):
            return True
        if lowered in ("false", "0", "no", "off"):
            return False
    return default


def _coerce_str(value, default: str) -> str:
    return value.strip() if isinstance(value, str) else default


class ConfigManager:
    """负责单个配置文件的加载与保存。

    用法::

        manager = ConfigManager()           # 使用默认路径
        cfg = manager.load()                # 永远返回合法的 AppConfig
        ok = manager.save(new_cfg)          # 原子写入，失败返回 False
    """

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path is not None else default_config_file()

    # ------------------------------------------------------------ load

    def load(self) -> AppConfig:
        """加载配置。任何异常情况都回退默认值，绝不抛出。"""
        if not self.path.exists():
            logger.info("配置文件不存在，使用默认配置: %s", self.path)
            return AppConfig()

        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            logger.warning("配置文件损坏或无法读取: %s", self.path, exc_info=True)
            self._backup_corrupt_file()
            return AppConfig()

        if not isinstance(raw, dict):
            logger.warning("配置文件顶层结构不是对象，使用默认配置: %s", self.path)
            self._backup_corrupt_file()
            return AppConfig()

        config = AppConfig()
        for field in fields(AppConfig):
            name = field.name
            if name not in raw:
                continue
            value = raw[name]
            if name in _INT_BOUNDS:
                lo, hi = _INT_BOUNDS[name]
                setattr(config, name, _coerce_int(value, getattr(config, name), lo, hi))
            elif name in _BOOL_FIELDS:
                setattr(config, name, _coerce_bool(value, getattr(config, name)))
            elif name in _STR_FIELDS:
                setattr(config, name, _coerce_str(value, getattr(config, name)))

        unknown = set(raw) - {f.name for f in fields(AppConfig)}
        if unknown:
            logger.info("忽略未知配置项: %s", ", ".join(sorted(unknown)))
        return config

    def _backup_corrupt_file(self) -> None:
        """把损坏的配置改名为 .bak，避免用户数据直接丢失。"""
        backup = self.path.with_suffix(self.path.suffix + ".bak")
        try:
            self.path.replace(backup)
            logger.warning("已将损坏的配置备份为 %s", backup)
        except OSError:
            logger.warning("配置备份失败", exc_info=True)

    # ------------------------------------------------------------ save

    def save(self, config: AppConfig) -> bool:
        """原子写入配置，成功返回 True。"""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.path.with_suffix(".tmp")
            tmp_path.write_text(
                json.dumps(asdict(config), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(self.path)
            return True
        except OSError:
            logger.error("保存配置失败: %s", self.path, exc_info=True)
            return False
