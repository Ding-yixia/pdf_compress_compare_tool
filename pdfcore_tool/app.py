from __future__ import annotations

import sys

from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QEvent
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QPushButton, QLabel, QStackedWidget, QFrame,
)

from .core.database import Database
from .core.config import load_config, AppYamlConfig
from .ui.pages import DashboardPage, NewRunPage, RunsPage, RunResultsPage, HistoryPage, SettingsPage
from .ui.theme import APP_STYLE, ICONS

# 导航配置：(显示文本, 图标key, tooltip, 页面索引)
NAV_ITEMS = [
    ("总览",           "dashboard", "回到总览面板", 0),
    ("新建测试",       "new_run",   "创建新的压缩对比测试", 1),
    ("历史批次",       "runs",      "查看所有历史批次", 2),
    ("批次结果",       "results",   "查看选定批次的详细结果", 3),
    ("历史记录",       "history",   "按文件名搜索历史记录", 4),
    ("配置",           "settings",  "应用设置", 5),
]


class MainWindow(QMainWindow):
    def __init__(self, app_config: AppYamlConfig):
        super().__init__()
        self.app_config = app_config
        self.db_path = app_config.database_path
        self.db = Database(self.db_path)
        self.setWindowTitle(app_config.app.get("name", "PDFCore Lab"))
        self.resize(1400, 920)
        self.setMinimumSize(1100, 700)

        # Root
        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ---- Sidebar ----
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        # Brand
        brand = QLabel("🚀 PDFCore Lab")
        brand.setObjectName("Brand")
        sidebar_layout.addWidget(brand)
        brand_sub = QLabel("压缩效果对比工作台 v0.1")
        brand_sub.setObjectName("BrandSub")
        sidebar_layout.addWidget(brand_sub)

        # Nav section
        nav_label = QLabel("导航菜单")
        nav_label.setObjectName("NavSection")
        sidebar_layout.addWidget(nav_label)

        # Navigation buttons with icons
        self.nav_buttons = []
        self.stack = QStackedWidget()
        self.pages = self._create_pages()

        for page in self.pages:
            self.stack.addWidget(page)

        for text, icon_key, tooltip, idx in NAV_ITEMS:
            icon = ICONS.get(icon_key, "")
            btn = QPushButton(f"{icon}  {text}")
            btn.setToolTip(tooltip)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, i=idx: self.navigate_to(i))
            self.nav_buttons.append(btn)
            sidebar_layout.addWidget(btn)

        sidebar_layout.addStretch(1)

        # Version
        ver = QLabel("⚡ v0.1.0 | PySide6")
        ver.setObjectName("Muted")
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ver.setStyleSheet("padding: 14px; color: #475569; font-size: 11px;")
        sidebar_layout.addWidget(ver)

        layout.addWidget(sidebar, 0)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        # Start page
        self.navigate_to(self._start_page_index())

    def _create_pages(self):
        return [
            DashboardPage(self.db, self.app_config, self.open_run),
            NewRunPage(self.db, str(self.db_path), self.app_config, self.on_run_created),
            RunsPage(self.db, self.open_run),
            RunResultsPage(self.db),
            HistoryPage(self.db),
            SettingsPage(self.app_config, self.db, on_data_cleared=self.refresh_all),
        ]

    def _start_page_index(self) -> int:
        sp = self.app_config.ui.start_page
        mapping = {"new_run": 1, "results": 3, "dashboard": 0}
        return mapping.get(sp, 0)

    def navigate_to(self, idx: int):
        """导航到指定页面，更新侧边栏活跃状态。"""
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == idx)

    def on_run_created(self, run_id: int):
        self.refresh_all()
        self.open_run(run_id)

    def open_run(self, run_id: int, file_result_id=None):
        self.results().open_run(run_id, file_result_id)
        self.navigate_to(3)

    # 便捷访问 pages
    def results(self):
        return self.pages[3]

    def refresh_all(self):
        self.pages[0].refresh()  # dashboard
        self.pages[2].refresh()  # runs
        self.pages[3].reload_runs()  # results


def main(argv=None) -> int:
    app_config = load_config()
    app = QApplication(argv or sys.argv)
    app.setStyleSheet(APP_STYLE)
    win = MainWindow(app_config)
    win.show()
    return app.exec()
