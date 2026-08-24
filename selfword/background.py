"""屏幕背景分析与字体颜色决策。"""

import math

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor

_DARK_TEXT_COLOR = "#FFFFFF"
_LIGHT_TEXT_COLOR = "#000000"
# 默认黑白字切换阈值，可在设置中调整（经 AppConfig 传入）
DEFAULT_TEXT_COLOR_THRESHOLD = 140


def analyze_background(image, exclude_rects=None, step=4) -> tuple[float, float, float]:
    """分析图片背景，返回 (平均亮度, 亮度标准差, 相邻采样点对比度)。

    exclude_rects: 图片坐标的 QRect 列表，采样时跳过这些区域。
    用于排除窗口自身文字等已知干扰，避免误判背景。
    step: 采样步长，越大越快；全屏分析建议用 8。

    contrast 衡量相邻采样点亮度的平均跳变幅度，用于识别“白底黑字”这类
    std 不大但结构细碎、实际很杂乱的背景（文字/细纹），
    避免把压在文字上的区域误判为“干净”。
    """
    width = image.width()
    height = image.height()
    if width == 0 or height == 0:
        return 128.0, 0.0, 0.0

    rects = [r for r in (exclude_rects or []) if r.width() > 0 and r.height() > 0]

    total_brightness = 0.0
    brightness_values = []
    total_contrast = 0.0
    contrast_count = 0
    count = 0

    # 隔行采样，减少计算量（步长越大越快，对均值/标准差的估计仍足够精确）
    for y in range(0, height, step):
        prev_brightness = None
        for x in range(0, width, step):
            if any(r.contains(x, y) for r in rects):
                # 跳过排除区域时断开相邻比较，避免跨区域计算对比度
                prev_brightness = None
                continue
            color = QColor(image.pixel(x, y))
            brightness = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
            total_brightness += brightness
            brightness_values.append(brightness)
            count += 1
            if prev_brightness is not None:
                total_contrast += abs(brightness - prev_brightness)
                contrast_count += 1
            prev_brightness = brightness

    if count == 0:
        return 128.0, 0.0, 0.0

    mean = total_brightness / count
    variance = sum((b - mean) ** 2 for b in brightness_values) / count
    std_dev = math.sqrt(variance)
    contrast = total_contrast / contrast_count if contrast_count else 0.0

    return mean, std_dev, contrast


def background_mess(std_dev: float, contrast: float) -> float:
    """综合背景杂乱度：标准差与相邻对比度的加权组合。

    单项取最大值（max(std, contrast)）对“深底浅字/文字”这类两项都中等偏上、
    但单项都不突出的背景不敏感；加权和能更早识别文字/细纹背景。
    """
    return std_dev + 0.5 * contrast


def decide_text_color(
    mean_brightness: float,
    threshold: float = DEFAULT_TEXT_COLOR_THRESHOLD,
) -> str:
    """根据背景平均亮度决定字体颜色：暗背景用白字，亮背景用黑字。

    背景采样已避开窗口自身（环形带），此处为纯背景亮度的判定标准。
    """
    if mean_brightness < threshold:
        return _DARK_TEXT_COLOR
    return _LIGHT_TEXT_COLOR
