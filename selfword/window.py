"""主窗口与拖动覆盖层。

- ``DragOverlay``：覆盖在整个窗口上的透明层，统一处理拖动事件
- ``FlocatingWordWindows``：悬浮单词窗口本体
"""

from PySide6.QtCore import Qt, QPoint, QRect, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QMouseEvent, QKeyEvent, QScreen
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QSizePolicy,
)

from .background import analyze_background, decide_text_color
from .data_loader import load_random_word, get_first_list_value

# 每 3 分钟自动切换一次单词
AUTO_SWITCH_INTERVAL_MS = 3 * 60 * 1000
# 每 1 秒根据背景调整字体颜色，并在背景杂乱时寻找更合适的位置
AUTO_REFRESH_INTERVAL_MS = 1000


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


class FlocatingWordWindows(QWidget):

    def __init__(self):
        super().__init__()
        self.words = {}
        self.setMinimumWidth(320)
        self.setMaximumWidth(420)
        self.drag_position = QPoint()
        self.press_pos = QPoint()
        self.drag_threshold = 8
        self._is_dragging = False
        self._move_animation = None
        self._text_color = "#555555"
        self.init_ui()
        self.init_timer()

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

    def init_timer(self):
        # 定时自动切换单词
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.show_next_word)
        self.timer.start(AUTO_SWITCH_INTERVAL_MS)

        # 定时根据背景调整字体颜色，并在背景过于杂乱时自动寻找更合适的位置
        self.auto_timer = QTimer(self)
        self.auto_timer.timeout.connect(self.auto_refresh)
        self.auto_timer.start(AUTO_REFRESH_INTERVAL_MS)

    def auto_refresh(self):
        """每个刷新周期的入口：先调整颜色，再检查是否需要移动。"""
        self.update_appearance_by_background()
        self.find_better_position_if_needed()

    # ------------------------------------------------------------ 单词展示

    def show_current_word(self):
        # 每次展示都重新随机取词
        current = self.words = load_random_word()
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

        # 让窗口贴合内容，但保证不小于布局要求的最小尺寸，
        # 避免 Windows 端 geometry 被 clamp 时打印 QWindowsWindow 警告
        self.resize(self.sizeHint().expandedTo(self.minimumSizeHint()))
        self.update_appearance_by_background()

    def show_next_word(self):
        self.show_current_word()

    def mark_know(self):
        print(f"Know: {self.words['word']}")
        self.show_next_word()

    def mark_unknow(self):
        print(f"UnKnow: {self.words['word']}")
        self.show_next_word()

    # ---------------------------------------------------------- 背景自适应

    def get_screen(self) -> QScreen:
        screen = self.screen()
        if screen is None:
            screen = QApplication.primaryScreen()
        return screen

    def update_appearance_by_background(self):
        """根据窗口背后的背景亮度自动调整字体颜色。

        分析时跳过文字标签所占区域，避免窗口自身文字干扰判断
        （否则背景亮度在阈值附近时，文字颜色会白黑来回振荡）。
        """
        screen = self.get_screen()
        rect = self.frameGeometry()
        pixmap = screen.grabWindow(0, rect.x(), rect.y(), rect.width(), rect.height())
        image = pixmap.toImage()

        exclude = self._label_rects_in_image(QPoint(rect.x(), rect.y()))
        mean, _ = analyze_background(image, exclude)
        self._text_color = decide_text_color(mean)
        self.apply_text_color()

    def _label_rects_in_image(self, image_origin: QPoint) -> list:
        """返回各文字标签在截图（以 image_origin 为原点的图片坐标）中的矩形。"""
        rects = []
        for label in self.findChildren(QLabel):
            top_left = self.mapToGlobal(label.geometry().topLeft())
            rects.append(
                QRect(
                    top_left.x() - image_origin.x(),
                    top_left.y() - image_origin.y(),
                    label.width(),
                    label.height(),
                )
            )
        return rects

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

    def find_better_position_if_needed(self):
        """如果当前位置背景太杂乱，自动寻找并移动到一个更干净的位置。"""
        if self._is_dragging:
            return

        screen = self.get_screen()
        rect = self.frameGeometry()
        pixmap = screen.grabWindow(0, rect.x(), rect.y(), rect.width(), rect.height())
        image = pixmap.toImage()
        # 跳过文字标签区域：窗口自身文字不属于“背景”，不能计入杂乱度
        exclude = self._label_rects_in_image(QPoint(rect.x(), rect.y()))
        _, current_std = analyze_background(image, exclude)

        # 当前背景不算乱，不需要移动
        if current_std < 55:
            return

        best_pos, best_std = self._search_best_position(screen)
        if best_pos is None:
            return

        # 新位置明显更好才移动，避免频繁小幅度移动
        if best_std < current_std * 0.65:
            self.animate_move(best_pos)

    def _search_best_position(self, screen) -> tuple[QPoint | None, float]:
        """在屏幕上搜索一个背景最均匀的位置。"""
        available = screen.availableGeometry()
        window_rect = self.frameGeometry()
        w = window_rect.width()
        h = window_rect.height()

        margin = 20
        usable_width = max(1, available.width() - 2 * margin - w)
        usable_height = max(1, available.height() - 2 * margin - h)

        cols = max(2, min(usable_width // w, 6))
        rows = max(2, min(usable_height // h, 4))

        best_pos = None
        best_score = float("inf")

        for row in range(rows):
            for col in range(cols):
                x = available.left() + margin + col * usable_width // (cols - 1)
                y = available.top() + margin + row * usable_height // (rows - 1)

                pixmap = screen.grabWindow(0, x, y, w, h)
                image = pixmap.toImage()
                mean, std = analyze_background(image)

                # 亮度极亮或极暗的位置稍微减分，优先选择适中的干净区域
                brightness_penalty = 0
                if mean < 40 or mean > 230:
                    brightness_penalty = 25

                score = std + brightness_penalty
                if score < best_score:
                    best_score = score
                    best_pos = QPoint(x, y)

        return best_pos, best_score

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
            # 按 F 手动触发寻找合适位置
            self.find_better_position_if_needed()
