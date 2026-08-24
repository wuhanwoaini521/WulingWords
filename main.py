"""程序入口：初始化日志，创建 QApplication 并展示悬浮单词窗口。"""

import logging
import sys

from PySide6.QtWidgets import QApplication

from selfword.window import FlocatingWordWindows


def _setup_logging() -> None:
    """把日志输出到 stderr；打包成 windowed exe 后无控制台，静默忽略。"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    _setup_logging()
    app = QApplication(sys.argv)
    window = FlocatingWordWindows()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
