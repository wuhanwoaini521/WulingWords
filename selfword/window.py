"""主窗口与拖动覆盖层。

- ``DragOverlay``：覆盖在整个窗口上的透明层，统一处理拖动事件
- ``FlocatingWordWindows``：悬浮单词窗口本体
"""

import logging
import time

from PySide6.QtCore import Qt, QPoint, QRect, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import (
    QKeySequence,
    QMouseEvent,
    QKeyEvent,
    QScreen,
    QShortcut,
    QColor,
    QIcon,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QMenu,
    QSystemTrayIcon,
    QVBoxLayout,
    QHBoxLayout,
    QSizePolicy,
)

from .background import analyze_background, decide_text_color, background_mess
from .config import AppConfig, ConfigManager
from .data_loader import load_random_word, get_first_list_value
from .settings_dialog import SettingsDialog

logger = logging.getLogger(__name__)

# 注：自动换词间隔 / 背景检测间隔 / 干净阈值已改为可配置项，见 selfword/config.py

# 背景分析：抓取窗口四周外扩区域，跳过窗口自身矩形及其投影，
# 用环形带估计窗口正下方的真实背景（直接抓窗口矩形会混入窗口内容）
SURROUND_EXPAND = 30
SURROUND_INSET = 8
# 候选位置需明显更干净才移动：best_mess < current_mess * MOVE_IMPROVE_FACTOR
# （0.8：只要候选明显更干净就移，即使整屏没有绝对干净区域）
MOVE_IMPROVE_FACTOR = 0.8
# 用户手动放置 / 自动移动后的冷却时间（秒）：期间不自动移动，
# 避免刚放下就被挪走或来回跳动
MOVE_COOLDOWN_S = 3
# 全屏搜索的冷却时间（秒），避免背景杂乱时每秒全屏扫描卡顿
SEARCH_COOLDOWN_S = 10


class DragOverlay(QWidget):
    """覆盖在整个窗口上的透明层，用于统一处理拖动事件。"""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.parent = parent
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setStyleSheet("background-color: transparent;")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.parent._handle_mouse_press(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.parent._handle_mouse_move(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self.parent._handle_mouse_release(event)

    def contextMenuEvent(self, event) -> None:
        # 右键菜单由主窗口统一提供（设置 / 换词 / 退出入口）
        self.parent._show_context_menu(event.globalPos())


class FlocatingWordWindows(QWidget):

    def __init__(self):
        super().__init__()
        # 配置管理器：启动即加载，保存后通过 apply_settings 立即生效
        self.config_manager = ConfigManager()
        self._config: AppConfig = self.config_manager.load()
        # 当前展示的单词记录（load_random_word 的返回值）
        self.current_word: dict = {}
        # 设置对话框懒创建、全局复用，避免重复创建与信号重复连接
        self._settings_dialog: SettingsDialog | None = None
        # 背景抓取持续失败时只完整记录一次堆栈，避免每 2 秒刷屏
        self._bg_error_logged = False
        self.setMinimumWidth(320)
        self.setMaximumWidth(420)
        self.drag_position = QPoint()
        self.press_pos = QPoint()
        self.drag_threshold = 8
        self._is_dragging = False
        self._move_animation = None
        self._text_color = "#555555"
        # 自动移位冷却：最近一次自动移动 / 用户手动放置的时间戳（time.monotonic）
        self._last_auto_move_time = 0.0
        # 全屏搜索冷却：最近一次搜索的时间戳，避免背景杂乱时每秒全屏扫描卡顿
        self._last_search_time = 0.0
        self.init_ui()
        self.init_timer()
        self._init_tray()
        # Ctrl+, 打开设置（与右键菜单等价）
        QShortcut(QKeySequence("Ctrl+,"), self, self._open_settings)

    # ---------------------------------------------------------------- UI

    def init_ui(self):
        self.setWindowTitle("WulingWords")
        self.resize(360, 180)

        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
        )

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.word_label = QLabel()
        self.word_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.phonetic_label = QLabel()
        self.phonetic_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.meaning_label = QLabel()
        self.meaning_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.phrases_label = QLabel()
        self.phrases_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.sentences_label = QLabel()
        self.sentences_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.sentences_label.setWordWrap(True)
        self.sentences_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        self.sentences_translation_label = QLabel()
        self.sentences_translation_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.sentences_translation_label.setWordWrap(True)
        self.sentences_translation_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        # 预留的“认识/不认识/下一个”按钮：已连接槽函数，但布局未加入主窗口，
        # 界面上不可见。如需启用，把 btn_layout 加入 layout 即可。
        know_btn = QPushButton("Know")
        unknow_btn = QPushButton("UnKnow")
        next_btn = QPushButton("Next")

        know_btn.clicked.connect(self.mark_know)
        unknow_btn.clicked.connect(self.mark_unknow)
        next_btn.clicked.connect(self.show_next_word)

        btn_layout = QHBoxLayout()
        btn_layout.addWidget(know_btn)
        btn_layout.addWidget(unknow_btn)
        btn_layout.addWidget(next_btn)

        layout = QVBoxLayout()
        layout.addWidget(self.word_label)
        layout.addWidget(self.phonetic_label)
        layout.addWidget(self.meaning_label)
        # layout.addWidget(self.phrases_label)
        layout.addWidget(self.sentences_label)
        layout.addWidget(self.sentences_translation_label)
        # layout.addLayout(btn_layout)

        self.setLayout(layout)

        self.setStyleSheet(
            """
            QWidget {
                background-color: rgba(255, 255, 255, 40);
                border-radius: 12px;
            }
            QPushButton {
                background-color: transparent;
                color: #333333;
                border: none;
                padding: 6px 12px;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: transparent;
                color: #1677ff;
            }
            QPushButton:pressed {
                background-color: transparent;
                color: #0958d9;
            }
            """
        )

        # 让 QLabel 不拦截鼠标事件，统一由父窗口处理拖动，
        # 解决窗口被文字占满后空白处拖不动的问题
        for child in self.findChildren(QLabel):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.setCursor(Qt.CursorShape.OpenHandCursor)

        # 添加透明拖动覆盖层，确保窗口任意位置（包括文字之间）都能拖动
        self.drag_overlay = DragOverlay(self)
        self.drag_overlay.setGeometry(self.rect())
        self.drag_overlay.show()

        self.show_current_word()
        # 初始显示后再根据背景调整颜色并尝试寻找合适位置
        QTimer.singleShot(100, self.update_appearance_by_background)
        QTimer.singleShot(200, self.find_better_position_if_needed)

    def _init_tray(self):
        """系统托盘图标。

        Qt.Tool 窗口没有任务栏按钮，托盘是用户找回/控制窗口的稳定入口。
        图标为程序化绘制的“W”徽标，避免引入二进制资源文件；
        系统无托盘时静默跳过，不影响主功能。
        """
        self._tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            logger.info("系统不支持托盘图标，跳过")
            return

        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor("#1677ff"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(0, 0, 32, 32, 8, 8)
        painter.setPen(QColor("#ffffff"))
        font = painter.font()
        font.setBold(True)
        font.setPixelSize(20)
        painter.setFont(font)
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "W")
        painter.end()

        self._tray = QSystemTrayIcon(QIcon(pixmap), self)
        self._tray.setToolTip(self.windowTitle())
        menu = QMenu()
        menu.addAction("显示 / 隐藏窗口", self._toggle_visibility)
        menu.addAction("下一单词\tSpace", self.show_next_word)
        menu.addSeparator()
        menu.addAction("设置…\tCtrl+,", self._open_settings)
        menu.addSeparator()
        menu.addAction("退出\tEsc", self.close)
        self._tray.setContextMenu(menu)
        # 左键单击托盘图标同样切换显示/隐藏
        self._tray.activated.connect(
            lambda reason: self._toggle_visibility()
            if reason == QSystemTrayIcon.ActivationReason.Trigger
            else None
        )
        self._tray.show()

    def _toggle_visibility(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.update_appearance_by_background()

    def init_timer(self):
        # 定时自动切换单词（间隔来自配置）
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.show_next_word)
        self.timer.start(self._config.auto_switch_minutes * 60 * 1000)

        # 定时根据背景调整字体颜色，并在背景过于杂乱时自动寻找更合适的位置
        self.auto_timer = QTimer(self)
        self.auto_timer.timeout.connect(self.auto_refresh)
        self.auto_timer.start(self._config.auto_refresh_seconds * 1000)

    def auto_refresh(self):
        """每个刷新周期的入口：先调整颜色，再检查是否需要移动。"""
        if self._is_dragging:
            # 拖动中跳过周期性抓屏（释放时会立即更新一次），避免卡顿
            return
        self.update_appearance_by_background()
        self.find_better_position_if_needed()

    # ------------------------------------------------------------ 单词展示

    def show_current_word(self):
        # 每次展示都重新随机取词；词库加载失败时给出可见提示而非静默崩溃
        try:
            current = load_random_word(self._config.vocab_dir or None)
        except (FileNotFoundError, ValueError) as exc:
            logger.error("词库加载失败: %s", exc)
            self.current_word = {}
            self.word_label.setText("词库加载失败")
            self.phonetic_label.setText("")
            self.meaning_label.setText(str(exc))
            self.sentences_label.setText("请检查 设置 → 自定义词库目录")
            self.sentences_translation_label.setText("")
            return
        self.current_word = current
        self.word_label.setText(current["word"])
        self.phonetic_label.setText(f"/{current['uk']}/")
        self.meaning_label.setText(
            get_first_list_value(current, "translations", "translation", "暂无释义")
        )
        self.sentences_label.setText(
            get_first_list_value(current, "sentences", "sentence", "")
        )
        self.sentences_translation_label.setText(
            get_first_list_value(current, "sentences", "translation", "")
        )

        # 让窗口贴合内容。仅在尺寸真正变化时才 resize：
        # Windows 端 setGeometry 协商受 DPI/最小尺寸约束影响，重复请求
        # 同一尺寸或请求与约束冲突的尺寸会触发 QWindowsWindow::setGeometry
        # 警告（无害，但属控制台噪音）
        target = (
            self.sizeHint()
            .expandedTo(self.minimumSizeHint())
            .boundedTo(self.maximumSize())
        )
        if self.size() != target:
            self.resize(target)
        if getattr(self, "_tray", None) is not None:
            meaning = get_first_list_value(current, "translations", "translation", "")
            self._tray.setToolTip(f"{current['word']}  {meaning}")
        self.update_appearance_by_background()

    def show_next_word(self):
        self.show_current_word()

    def mark_know(self):
        logger.info("Know: %s", self.current_word.get("word", ""))
        self.show_next_word()

    def mark_unknow(self):
        logger.info("UnKnow: %s", self.current_word.get("word", ""))
        self.show_next_word()

    # ------------------------------------------------------ 配置与右键菜单

    def _show_context_menu(self, global_pos) -> None:
        """右键菜单：无边框窗口的主要操作入口。"""
        menu = QMenu(self)
        menu.addAction("下一单词\tSpace", self.show_next_word)
        menu.addAction(
            "移到更干净的位置\tF",
            lambda: self.find_better_position_if_needed(force=True),
        )
        menu.addSeparator()
        menu.addAction("设置…\tCtrl+,", self._open_settings)
        menu.addSeparator()
        menu.addAction("退出\tEsc", self.close)
        menu.exec(global_pos)

    def _open_settings(self) -> None:
        """打开设置对话框（懒创建、复用同一实例）。"""
        if self._settings_dialog is None:
            self._settings_dialog = SettingsDialog(self.config_manager, self)
            self._settings_dialog.settings_saved.connect(self.apply_settings)
        else:
            # 重新打开时从磁盘同步最新配置，避免展示上次会话的旧值
            self._settings_dialog.reload()
        self._settings_dialog.exec()

    def apply_settings(self, config: AppConfig) -> None:
        """应用新保存的配置：所有项均立即生效，无需重启。"""
        self._config = config
        # 重启两个定时器以应用新的间隔
        self.timer.start(config.auto_switch_minutes * 60 * 1000)
        self.auto_timer.start(config.auto_refresh_seconds * 1000)
        # 词库目录可能变化，立即重新取词
        self.show_current_word()

    def closeEvent(self, event) -> None:
        # 显式停掉定时器并隐藏托盘，避免关闭后残留资源
        self.timer.stop()
        self.auto_timer.stop()
        if getattr(self, "_tray", None) is not None:
            self._tray.hide()
        super().closeEvent(event)

    # ---------------------------------------------------------- 背景自适应

    def get_screen(self) -> QScreen:
        screen = self.screen()
        if screen is None:
            screen = QApplication.primaryScreen()
        return screen

    def update_appearance_by_background(self):
        """根据窗口背后的背景亮度自动调整字体颜色。

        直接用窗口四周环形带的平均亮度（即窗口正下方背景的真实亮度）：
        白底黑字区域 mean 很高 → 黑字；深底浅字区域 mean 低 → 白字。
        环形带的 std/contrast（杂乱度）只用于判断是否需要移位，
        不应反过来改变颜色选择 —— 否则白底黑字会被屏幕整体偏暗
        的全屏均值拖成白字，反而看不清。
        """
        try:
            ring_image, window_rect = self._grab_surrounding()
            exclude = self._surrounding_exclude_rect(window_rect)
            ring_mean, _, _ = analyze_background(ring_image, exclude)
            mean = ring_mean
        except Exception:
            # 抓屏/分析异常时保持当前颜色，避免出现白底白字等不可读状态。
            # 完整堆栈只记录一次，成功后重置，避免持续失败时每 2 秒刷屏
            if not self._bg_error_logged:
                self._bg_error_logged = True
                logger.exception("背景抓取/分析失败，本轮保持现有字体颜色")
            return
        self._bg_error_logged = False
        self._text_color = decide_text_color(mean)
        self.apply_text_color()

    def _grab_surrounding(self) -> tuple:
        """抓取窗口四周外扩区域，返回 (图片, 窗口矩形在图片中的坐标)。

        环形带 = 外扩区域减去窗口自身矩形，是纯粹的屏幕内容，
        用于估计窗口正下方的真实背景亮度/杂乱度。

        注意：grabWindow 的坐标是相对“窗口所在屏幕左上角”的逻辑像素，
        而 frameGeometry() 是虚拟桌面坐标（多显示器副屏可为负值），
        必须先换算为相对屏幕的坐标，否则副屏上会抓到屏幕外区域。
        """
        screen = self.get_screen()
        dpr = screen.devicePixelRatio()
        origin = screen.geometry().topLeft()
        rect = self.frameGeometry()
        # 窗口相对屏幕原点的逻辑坐标
        rx = rect.x() - origin.x()
        ry = rect.y() - origin.y()
        left = max(0, rx - SURROUND_EXPAND)
        top = max(0, ry - SURROUND_EXPAND)
        right = min(screen.geometry().width(), rx + rect.width() + SURROUND_EXPAND)
        bottom = min(screen.geometry().height(), ry + rect.height() + SURROUND_EXPAND)
        # grabWindow 的参数是逻辑坐标，但返回的图片是物理尺寸（按 dpr 放大），
        # 因此图片内的窗口矩形必须换算为物理像素，否则排除区域会错位
        pixmap = screen.grabWindow(0, left, top, right - left, bottom - top)
        image = pixmap.toImage()
        window_rect = QRect(
            round((rx - left) * dpr),
            round((ry - top) * dpr),
            round(rect.width() * dpr),
            round(rect.height() * dpr),
        )
        return image, window_rect

    def _surrounding_exclude_rect(self, window_rect: QRect) -> list:
        """构造环形带分析时需排除的矩形：窗口矩形再外扩一圈。

        外扩一圈是为了跳过窗口边缘的 DWM 投影阴影，避免阴影被计入背景。
        """
        return [
            window_rect.adjusted(
                -SURROUND_INSET, -SURROUND_INSET, SURROUND_INSET, SURROUND_INSET
            )
        ]

    def _grab_screen_background(self) -> tuple:
        """抓取窗口所在屏幕的全图背景，返回 (图片, 排除矩形列表)。

        排除窗口自身矩形（含投影内缩一圈）后即为纯背景区域。
        全屏抓取从屏幕原点 (0,0) 开始，窗口矩形换算为相对屏幕的坐标
        （与 _grab_surrounding 相同的多屏/物理像素处理）。
        """
        screen = self.get_screen()
        dpr = screen.devicePixelRatio()
        origin = screen.geometry().topLeft()
        rect = self.frameGeometry()
        geo = screen.geometry()
        pixmap = screen.grabWindow(0, 0, 0, geo.width(), geo.height())
        image = pixmap.toImage()
        window_rect = QRect(
            round((rect.x() - origin.x()) * dpr),
            round((rect.y() - origin.y()) * dpr),
            round(rect.width() * dpr),
            round(rect.height() * dpr),
        )
        exclude = self._surrounding_exclude_rect(window_rect)
        return image, exclude

    def apply_text_color(self):
        """将当前字体颜色应用到所有标签。"""
        styles = {
            self.word_label: (24, True),
            self.phonetic_label: (16, False),
            self.meaning_label: (16, False),
            self.phrases_label: (16, False),
            self.sentences_label: (16, False),
            self.sentences_translation_label: (16, False),
        }
        for label, (font_size, bold) in styles.items():
            bold_rule = "font-weight: bold;" if bold else ""
            label.setStyleSheet(
                f"font-size: {font_size}px; {bold_rule} "
                f"color: {self._text_color}; background-color: transparent;"
            )

    # ------------------------------------------------------------ 自动移位

    def find_better_position_if_needed(self, force=False):
        """如果当前位置背景太杂乱，自动寻找并移动到一个更干净的位置。

        force=True 时跳过冷却（用于手动按键强制触发）。
        """
        if self._is_dragging:
            return

        # 自动移位被关闭时仅响应手动触发（F 键 / 右键菜单），不再周期性移动
        if not self._config.auto_move_enabled and not force:
            return

        now = time.monotonic()
        if not force:
            # 刚自动移动过或用户刚手动放置过：冷却期内不自动移动，尊重手动放置
            if now - self._last_auto_move_time < MOVE_COOLDOWN_S:
                return
            # 最近已扫描过（无论是否移动）：避免背景杂乱时每秒全屏扫描卡顿
            if now - self._last_search_time < SEARCH_COOLDOWN_S:
                return

        clean_threshold = self._config.clean_threshold
        try:
            image, window_rect = self._grab_surrounding()
            exclude = self._surrounding_exclude_rect(window_rect)
            _, current_std, current_contrast = analyze_background(image, exclude)
        except Exception:
            logger.exception("背景抓取失败，本轮跳过自动移位检查")
            return
        current_mess = background_mess(current_std, current_contrast)

        # 当前背景干净（std 与对比度都低），不需要移动
        if current_mess < clean_threshold:
            return

        try:
            best_pos, best_mess = self._search_best_position(self.get_screen())
        except Exception:
            logger.exception("全屏位置搜索失败，本轮跳过自动移位")
            return
        self._last_search_time = now
        if best_pos is None:
            return

        # 移动条件：候选位置真正干净（mess < 配置的干净阈值）优先；
        # 否则只要明显比当前位置好（相对改善）也移动，保证背景整体杂乱时
        # 也能逐步移到相对更好的位置，而不是找不到绝对干净区域就原地不动。
        # 当前位置干净时（current_mess < 阈值）不会走到这里，不会误移。
        if (
            best_mess < clean_threshold
            or best_mess < current_mess * MOVE_IMPROVE_FACTOR
        ):
            self._last_auto_move_time = now
            self.animate_move(best_pos)

    def _search_best_position(self, screen) -> tuple[QPoint | None, float]:
        """在屏幕上搜索一个背景最均匀的位置。"""
        available = screen.availableGeometry()
        origin = screen.geometry().topLeft()
        window_rect = self.frameGeometry()
        w = window_rect.width()
        h = window_rect.height()

        margin = 20
        usable_width = max(1, available.width() - 2 * margin - w)
        usable_height = max(1, available.height() - 2 * margin - h)

        # 以窗口一半尺寸为步长布点，比“整窗尺寸”网格更容易命中小块空白区域
        step_x = max(1, w // 2)
        step_y = max(1, h // 2)
        cols = max(2, min(usable_width // step_x + 1, 8))
        rows = max(2, min(usable_height // step_y + 1, 6))

        best_pos = None
        best_score = float("inf")
        best_mess = float("inf")
        cur = self.frameGeometry()

        for row in range(rows):
            for col in range(cols):
                x = available.left() + margin + col * usable_width // (cols - 1)
                y = available.top() + margin + row * usable_height // (rows - 1)

                # 候选点与当前窗口重叠时，截图会混入窗口自身内容，跳过
                if QRect(x, y, w, h).intersects(cur):
                    continue

                # grabWindow 坐标相对屏幕原点，且参数为逻辑坐标、返回物理尺寸
                # （候选点无排除矩形，无需换算物理像素）
                pixmap = screen.grabWindow(
                    0, x - origin.x(), y - origin.y(), w, h
                )
                image = pixmap.toImage()
                mean, std, contrast = analyze_background(image)
                mess = background_mess(std, contrast)

                # 亮度极亮或极暗的位置稍微减分，优先选择适中的干净区域
                # （减分只影响“选哪个点”，返回的 best_mess 仍用原始杂乱度，
                #   与调用方“干净标准”同口径）
                brightness_penalty = 0
                if mean < 40 or mean > 230:
                    brightness_penalty = 25

                score = mess + brightness_penalty
                if score < best_score:
                    best_score = score
                    best_mess = mess
                    best_pos = QPoint(x, y)

        return best_pos, best_mess

    def animate_move(self, target_pos: QPoint):
        """平滑移动窗口到目标位置。"""
        if self._move_animation is not None:
            self._move_animation.stop()

        self._move_animation = QPropertyAnimation(self, b"pos")
        self._move_animation.setDuration(600)
        self._move_animation.setStartValue(self.pos())
        self._move_animation.setEndValue(target_pos)
        self._move_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._move_animation.finished.connect(self.update_appearance_by_background)
        self._move_animation.start()

    # ------------------------------------------------------------ 事件处理

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "drag_overlay"):
            self.drag_overlay.setGeometry(self.rect())

    def _handle_mouse_press(self, event: QMouseEvent) -> None:
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.press_pos = event.globalPosition().toPoint()
            self.drag_position = self.press_pos - self.frameGeometry().topLeft()
            self._is_dragging = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def _handle_mouse_move(self, event: QMouseEvent) -> None:
        if event.buttons() == Qt.MouseButton.LeftButton:
            current_pos = event.globalPosition().toPoint()
            # 增加拖动阈值，避免轻微抖动被识别为拖动（减少误触）
            if not self._is_dragging:
                distance = (current_pos - self.press_pos).manhattanLength()
                if distance > self.drag_threshold:
                    self._is_dragging = True
            if self._is_dragging:
                self.move(current_pos - self.drag_position)

    def _handle_mouse_release(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if self._is_dragging:
                self._is_dragging = False
                # 用户刚手动放置：冷却期内不让自动移位把窗口挪走
                self._last_auto_move_time = time.monotonic()
                self.update_appearance_by_background()
            self.press_pos = QPoint()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._handle_mouse_press(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._handle_mouse_move(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._handle_mouse_release(event)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            app = QApplication.instance()
            if app:
                app.quit()
        elif event.key() == Qt.Key.Key_Space:
            self.show_next_word()
        elif event.key() == Qt.Key.Key_F:
            # 按 F 手动强制触发寻找合适位置（跳过冷却）
            self.find_better_position_if_needed(force=True)
        elif event.key() == Qt.Key.Key_D:
            # 按 D 打印背景分析诊断（排查字体颜色问题）
            ring_image, window_rect = self._grab_surrounding()
            ring_exclude = self._surrounding_exclude_rect(window_rect)
            ring_mean, ring_std, ring_contrast = analyze_background(
                ring_image, ring_exclude
            )
            screen_image, screen_exclude = self._grab_screen_background()
            dpr = self.get_screen().devicePixelRatio()
            screen_mean, screen_std, screen_contrast = analyze_background(
                screen_image, screen_exclude, step=max(1, round(8 * dpr))
            )
            logger.info(
                "[diag] geometry=%s ring_mean=%.1f ring_std=%.1f "
                "ring_contrast=%.1f screen_mean=%.1f screen_std=%.1f "
                "screen_contrast=%.1f -> %s",
                self.frameGeometry(), ring_mean, ring_std, ring_contrast,
                screen_mean, screen_std, screen_contrast,
                decide_text_color(ring_mean),
            )
