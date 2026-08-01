"""程序入口：创建 QApplication 并展示悬浮单词窗口。"""

import sys

from PySide6.QtWidgets import QApplication

from selfword.window import FlocatingWordWindows


def main() -> int:
    app = QApplication(sys.argv)
    window = FlocatingWordWindows()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
