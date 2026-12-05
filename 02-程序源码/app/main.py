"""计算机人员专业工具箱神器 Beta v0.3 —— 程序入口。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon

from app.main_window import MainWindow
from core.logger import get_logger


def find_icon():
    """定位应用图标：安装后 exe 同目录；源码运行时在 ../03-资源文件/。"""
    base = os.path.dirname(os.path.abspath(sys.argv[0]))
    candidates = [
        os.path.join(base, "toolbox.ico"),
        os.path.join(base, "..", "03-资源文件", "toolbox.ico"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return ""


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("计算机人员专业工具箱神器")
    app.setOrganizationName("ToolboxAlpha")
    icon_path = find_icon()
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))
    logger = get_logger("toolbox.main")
    logger.info("=== 计算机人员专业工具箱神器 Beta v0.3 启动 ===")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
