import sys
import json
import random
import math
from pathlib import Path

from PySide6.QtCore import Qt, QPoint, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QMouseEvent, QKeyEvent, QScreen, QColor
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel,
    QPushButton, QVBoxLayout, QHBoxLayout,
    QSizePolicy
)


def load_random_word() -> dict:
    json_dir = Path("data/CET4")

    json_files = list(json_dir.glob("*.json"))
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
    items = data.get(list_key) or []

    if not isinstance(items, list) or not items:
        return default

    first_item = items[0] or {}

    if not isinstance(first_item, dict):
        return default

    return str(first_item.get(value_key) or default)


def analyze_background(image) -> tuple[float, float]:
    """分析图片背景，返回 (平均亮度, 亮度标准差)。"""
    width = image.width()
    height = image.height()
    if width == 0 or height == 0:
        return 128.0, 0.0

    total_brightness = 0.0
    brightness_values = []
    count = 0

    # 隔行采样，减少计算量
    for y in range(0, height, 2):
        for x in range(0, width, 2):
            color = QColor(image.pixel(x, y))
            brightness = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
            total_brightness += brightness
            brightness_values.append(brightness)
            count += 1

    if count == 0:
        return 128.0, 0.0

    mean = total_brightness / count
    variance = sum((b - mean) ** 2 for b in brightness_values) / count
    std_dev = math.sqrt(variance)

    return mean, std_dev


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
        self.index = 0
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

    def init_ui(self):
        self.setWindowTitle("WulingWords")
        self.resize(360, 180)

        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool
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
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred
        )

        self.sentences_translation_label = QLabel()
        self.sentences_translation_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.sentences_translation_label.setWordWrap(True)
        self.sentences_translation_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred
        )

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

        self.setStyleSheet("""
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
        """)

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
        # 每 3 分钟自动切换单词
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.show_next_word)
        self.timer.start(3 * 60 * 1000)

        # 定时根据背景调整字体颜色
        self.color_timer = QTimer(self)
        self.color_timer.timeout.connect(self.update_appearance_by_background)
        self.color_timer.start(1000)

        # 定时检查当前位置是否过于杂乱，必要时自动寻找更合适的位置
        self.position_timer = QTimer(self)
        self.position_timer.timeout.connect(self.find_better_position_if_needed)
        self.position_timer.start(1 * 1000)

    def show_current_word(self):
        current = self.words = load_random_word()
        self.word_label.setText(current["word"])
        self.phonetic_label.setText(f"/{current['uk']}/")
        self.meaning_label.setText(get_first_list_value(current, "translations", "translation", "暂无释义"))
        self.sentences_label.setText(get_first_list_value(current, "sentences", "sentence", ""))
        self.sentences_translation_label.setText(get_first_list_value(current, "sentences", "translation", ''))

        self.adjustSize()
        self.update_appearance_by_background()

    def show_next_word(self):
        self.index = (self.index + 1) % len(self.words)
        self.show_current_word()

    def mark_know(self):
        print(f"Know: {self.words['word']}")
        self.show_next_word()

    def mark_unknow(self):
        print(f"UnKnow: {self.words['word']}")
        self.show_next_word()

    def get_screen(self) -> QScreen:
        screen = self.screen()
        if screen is None:
            screen = QApplication.primaryScreen()
        return screen

    def update_appearance_by_background(self):
        """根据窗口背后的背景亮度自动调整字体颜色。"""
        screen = self.get_screen()
        rect = self.frameGeometry()
        pixmap = screen.grabWindow(0, rect.x(), rect.y(), rect.width(), rect.height())
        image = pixmap.toImage()

        mean, _ = analyze_background(image)

        # 窗口本身是半透明白色，会让实测亮度偏亮，阈值适当提高
        if mean < 140:
            self._text_color = "#FFFFFF"
        else:
            self._text_color = "#000000"

        self.apply_text_color()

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
                f"font-size: {font_size}px; {bold_rule} color: {self._text_color}; background-color: transparent;"
            )

    def find_better_position_if_needed(self):
        """如果当前位置背景太杂乱，自动寻找并移动到一个更干净的位置。"""
        if self._is_dragging:
            return

        screen = self.get_screen()
        rect = self.frameGeometry()
        current_pixmap = screen.grabWindow(0, rect.x(), rect.y(), rect.width(), rect.height())
        current_image = current_pixmap.toImage()
        _, current_std = analyze_background(current_image)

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
        best_score = float('inf')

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


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = FlocatingWordWindows()
    window.show()
    sys.exit(app.exec())
