"""设置对话框。

单页布局，分「基础设置」和「背景自适应」两个分组。
- 控件按配置类型选择：整数用 QSpinBox、开关用 QCheckBox、
  目录路径用 QLineEdit + QFileDialog；
- 脏状态检测：无修改时保存按钮禁用，有修改时启用；
- 保存成功后更新基线、给出反馈，并通过 settings_saved 信号通知主窗口
  立即应用新配置（无需重启）；
- 存在未保存修改时关闭/取消会询问用户。
"""

from __future__ import annotations

import logging

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from .config import AppConfig, ConfigManager

logger = logging.getLogger(__name__)


class SettingsDialog(QDialog):
    """单页设置对话框。通过 settings_saved(AppConfig) 广播已保存的配置。"""

    settings_saved = Signal(object)

    def __init__(self, config_manager: ConfigManager, parent=None):
        super().__init__(parent)
        self._manager = config_manager
        self.setWindowTitle("设置 - WulingWords")
        self.setMinimumWidth(420)
        # 当前生效的基线配置，用于脏状态比较
        self._baseline = config_manager.load()

        self._init_ui()
        self._load_to_widgets(self._baseline)
        self._update_save_state()

    # ------------------------------------------------------------ UI 构建

    def _init_ui(self):
        layout = QVBoxLayout(self)

        # ---- 基础设置 ----
        basic_box = QGroupBox("基础设置")
        basic_layout = QVBoxLayout(basic_box)

        switch_row = QHBoxLayout()
        switch_label = QLabel("自动换词间隔(&M):")
        self.auto_switch_spin = QSpinBox()
        self.auto_switch_spin.setRange(1, 120)
        self.auto_switch_spin.setSuffix(" 分钟")
        self.auto_switch_spin.setToolTip("每隔该时间自动切换一个随机单词")
        switch_label.setBuddy(self.auto_switch_spin)
        switch_row.addWidget(switch_label)
        switch_row.addWidget(self.auto_switch_spin)
        switch_row.addStretch()
        basic_layout.addLayout(switch_row)

        vocab_label = QLabel("自定义词库目录(&V):")
        vocab_row = QHBoxLayout()
        self.vocab_dir_edit = QLineEdit()
        self.vocab_dir_edit.setPlaceholderText("留空使用内置 CET-4 词库")
        self.vocab_dir_edit.setToolTip(
            "目录下需包含若干 .json 词库文件，格式与内置 CET-4 词库一致"
        )
        vocab_browse_btn = QPushButton("浏览…")
        vocab_browse_btn.clicked.connect(self._browse_vocab_dir)
        vocab_row.addWidget(vocab_label)
        vocab_row.addWidget(self.vocab_dir_edit)
        vocab_row.addWidget(vocab_browse_btn)
        basic_layout.addLayout(vocab_row)

        layout.addWidget(basic_box)

        # ---- 背景自适应 ----
        adapt_box = QGroupBox("背景自适应")
        adapt_layout = QVBoxLayout(adapt_box)

        refresh_row = QHBoxLayout()
        refresh_label = QLabel("背景检测间隔(&R):")
        self.auto_refresh_spin = QSpinBox()
        self.auto_refresh_spin.setRange(1, 60)
        self.auto_refresh_spin.setSuffix(" 秒")
        self.auto_refresh_spin.setToolTip(
            "自动调整字体颜色 / 检查窗口位置的频率。\n越小反应越快，但 CPU 占用略高"
        )
        refresh_label.setBuddy(self.auto_refresh_spin)
        refresh_row.addWidget(refresh_label)
        refresh_row.addWidget(self.auto_refresh_spin)
        refresh_row.addStretch()
        adapt_layout.addLayout(refresh_row)

        self.auto_move_check = QCheckBox("背景杂乱时自动移动窗口到更干净的位置(&A)")
        self.auto_move_check.setToolTip("可随时按 F 键手动强制触发一次")
        adapt_layout.addWidget(self.auto_move_check)

        threshold_row = QHBoxLayout()
        threshold_label = QLabel("背景干净阈值(&T):")
        self.clean_threshold_spin = QSpinBox()
        self.clean_threshold_spin.setRange(0, 200)
        self.clean_threshold_spin.setToolTip(
            "综合杂乱度（亮度标准差 + 0.5×相邻对比度）低于该值视为干净。\n"
            "调大更容易判定为“杂乱”，窗口更倾向于移动；0 相当于基本不移动。"
        )
        threshold_label.setBuddy(self.clean_threshold_spin)
        threshold_row.addWidget(threshold_label)
        threshold_row.addWidget(self.clean_threshold_spin)
        threshold_row.addStretch()
        adapt_layout.addLayout(threshold_row)

        layout.addWidget(adapt_box)

        # ---- 生效说明 + 状态反馈 ----
        hint = QLabel("所有设置在保存后立即生效，无需重启程序。")
        hint.setStyleSheet("color: gray;")
        layout.addWidget(hint)

        self.status_label = QLabel()
        layout.addWidget(self.status_label)

        # ---- 按钮行 ----
        btn_row = QHBoxLayout()
        defaults_btn = QPushButton("恢复默认(&D)")
        defaults_btn.clicked.connect(self._restore_defaults)
        self.save_btn = QPushButton("保存(&S)")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("取消(&C)")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(defaults_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.save_btn)
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

        # 任一字段变化 → 重新计算脏状态
        self.auto_switch_spin.valueChanged.connect(self._on_field_changed)
        self.auto_refresh_spin.valueChanged.connect(self._on_field_changed)
        self.clean_threshold_spin.valueChanged.connect(self._on_field_changed)
        self.auto_move_check.toggled.connect(self._on_field_changed)
        self.vocab_dir_edit.textChanged.connect(self._on_field_changed)

    # ---------------------------------------------------------- 数据绑定

    def _collect_config(self) -> AppConfig:
        """从控件收集当前值，生成 AppConfig。"""
        return AppConfig(
            auto_switch_minutes=self.auto_switch_spin.value(),
            vocab_dir=self.vocab_dir_edit.text().strip(),
            auto_refresh_seconds=self.auto_refresh_spin.value(),
            auto_move_enabled=self.auto_move_check.isChecked(),
            clean_threshold=self.clean_threshold_spin.value(),
        )

    def _load_to_widgets(self, config: AppConfig) -> None:
        """把 AppConfig 写入控件（不触发脏状态重算前的中间态也无妨）。"""
        self.auto_switch_spin.setValue(config.auto_switch_minutes)
        self.vocab_dir_edit.setText(config.vocab_dir)
        self.auto_refresh_spin.setValue(config.auto_refresh_seconds)
        self.auto_move_check.setChecked(config.auto_move_enabled)
        self.clean_threshold_spin.setValue(config.clean_threshold)

    def _is_dirty(self) -> bool:
        return self._collect_config() != self._baseline

    def reload(self) -> None:
        """从磁盘重新加载配置并刷新控件（用于对话框重复打开时同步最新值）。"""
        self._baseline = self._manager.load()
        self._load_to_widgets(self._baseline)
        self.status_label.clear()
        self._update_save_state()

    # ------------------------------------------------------------ 行为

    def _on_field_changed(self) -> None:
        self.status_label.clear()
        self._update_save_state()

    def _update_save_state(self) -> None:
        dirty = self._is_dirty()
        self.save_btn.setEnabled(dirty)
        title = "设置 - WulingWords"
        self.setWindowTitle(title + (" *" if dirty else ""))

    def _browse_vocab_dir(self) -> None:
        current = self.vocab_dir_edit.text().strip() or str(
            self._manager.path.parent
        )
        chosen = QFileDialog.getExistingDirectory(
            self, "选择词库目录", current
        )
        if chosen:
            self.vocab_dir_edit.setText(chosen)

    def _restore_defaults(self) -> None:
        self._load_to_widgets(AppConfig())
        self.status_label.setText("已恢复为默认值，点击“保存”后生效。")

    def _save(self) -> None:
        config = self._collect_config()

        # 校验：自定义词库目录不存在时确认，而不是静默保存坏配置
        vocab = config.vocab_dir
        if vocab and not Path(vocab).is_dir():
            answer = QMessageBox.question(
                self,
                "词库目录不存在",
                f"目录不存在:\n{vocab}\n\n仍要保存吗？\n"
                "(保存后词库加载失败时界面会有提示)",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        if not self._manager.save(config):
            QMessageBox.critical(
                self, "保存失败",
                f"无法写入配置文件:\n{self._manager.path}\n\n详情见日志输出。",
            )
            return

        self._baseline = config
        self._update_save_state()
        self.status_label.setText("✓ 已保存，设置已生效")
        logger.info("设置已保存: %s", self._manager.path)
        self.settings_saved.emit(config)

    # ------------------------------------------------------- 关闭前提醒

    def _confirm_discard(self) -> bool:
        """存在未保存修改时询问用户。返回 True 表示可以继续关闭。"""
        if not self._is_dirty():
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("未保存的修改")
        box.setText("当前存在未保存的设置修改，是否保存？")
        save_btn = box.addButton("保存(&S)", QMessageBox.ButtonRole.AcceptRole)
        discard_btn = box.addButton("放弃修改(&Q)", QMessageBox.ButtonRole.DestructiveRole)
        cancel_btn = box.addButton("取消(&C)", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is save_btn:
            self._save()
            # 保存失败（基线未更新）则留在对话框
            return not self._is_dirty()
        return clicked is discard_btn

    def reject(self) -> None:  # Esc / 取消按钮
        if self._confirm_discard():
            super().reject()

    def closeEvent(self, event) -> None:  # 标题栏 X
        if self._confirm_discard():
            super().closeEvent(event)
        else:
            event.ignore()
