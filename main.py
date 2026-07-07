import sys
import json
import random
from pathlib import Path

from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtGui import QMouseEvent, QKeyEvent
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


class FlocatingWordWindows(QWidget):
    
    def __init__(self):
        super().__init__()
        self.words = {}
        self.index = 0
        self.setMinimumWidth(320)
        self.setMaximumWidth(420)
        self.drag_position = QPoint()
        self.init_ui()
        self.init_timer()
    
    def init_ui(self):
        self.setWindowTitle("WulingWords")
        # self.setFixedSize(260, 150)
        self.resize(360, 180)
        
        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool
        )
        
        # 调整整体透明度
        # self.setWindowOpacity(0.92)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.word_label = QLabel()
        self.word_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.word_label.setStyleSheet("font-size: 24px; font-weight: bold; color: #555; background-color: transparent;")

        self.phonetic_label = QLabel()
        self.phonetic_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.phonetic_label.setStyleSheet("font-size: 16px; color: #555; background-color: transparent;")
        
        self.meaning_label = QLabel()
        self.meaning_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.meaning_label.setStyleSheet("font-size: 16px; color: #555; background-color: transparent;")
        
        self.phrases_label = QLabel()
        self.phrases_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.phrases_label.setStyleSheet("font-size: 16px; color: #555; background-color: transparent;")
        
        self.sentences_label = QLabel()
        self.sentences_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.sentences_label.setStyleSheet("font-size: 16px; color: #555; background-color: transparent;")
        self.sentences_label.setWordWrap(True)
        self.sentences_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred
        )
        
        self.sentences_translation_label = QLabel()
        self.sentences_translation_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.sentences_translation_label.setStyleSheet("font-size: 16px; color: #555; background-color: transparent;")
        self.sentences_translation_label.setWordWrap(True)
        self.sentences_translation_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred
        )
        
        
        know_btn = QPushButton("Know")
        unknow_btn = QPushButton("UnKnow")
        next_btn = QPushButton("Next")
        
        # click btn
        know_btn.clicked.connect(self.mark_know)
        unknow_btn.clicked.connect(self.mark_unknow)
        next_btn.clicked.connect(self.show_next_word)
        
        # Assembly interface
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
        
        self.show_current_word()
        
    
    def init_timer(self):
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.show_next_word)
        self.timer.start(3 * 60 * 1000)
    
    def show_current_word(self):
        current = self.words = load_random_word()
        self.word_label.setText(current["word"])
        self.phonetic_label.setText(f"/{current['uk']}/")
        self.meaning_label.setText(get_first_list_value(current, "translations", "translation", "暂无释义"))
        # self.phrases_label.setText(get_first_list_value(current, "phrases", "phrase", ""))
        self.sentences_label.setText(get_first_list_value(current, "sentences", "sentence", ""))
        self.sentences_translation_label.setText(get_first_list_value(current, "sentences", "translation", ''))
        
        self.adjustSize()
    
    def show_next_word(self):
        self.index = (self.index + 1) % len(self.words)
        self.show_current_word()
    
    def mark_know(self):
        print(f"Know: {self.words['word']}")
        self.show_next_word()
    
    def mark_unknow(self):
        print(f"UnKnow: {self.words['word']}")
        self.show_next_word()
    
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
    
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_position)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            app = QApplication.instance()
            if app:
                app.quit()
        elif event.key() == Qt.Key.Key_Space:
            self.show_current_word()
    

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = FlocatingWordWindows()
    window.show()
    sys.exit(app.exec())
    
