"""屏幕背景分析与字体颜色决策。"""

import math

from PySide6.QtGui import QColor

# 窗口本身是半透明白色，会让实测亮度偏亮，阈值适当提高
_TEXT_COLOR_THRESHOLD = 140
_DARK_TEXT_COLOR = "#FFFFFF"
_LIGHT_TEXT_COLOR = "#000000"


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


def decide_text_color(mean_brightness: float) -> str:
    """根据背景平均亮度决定字体颜色：暗背景用白字，亮背景用黑字。"""
    if mean_brightness < _TEXT_COLOR_THRESHOLD:
        return _DARK_TEXT_COLOR
    return _LIGHT_TEXT_COLOR
