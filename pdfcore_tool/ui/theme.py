"""
专业级 PySide6 主题
配色方案：靛蓝主色 + 面板灰背景 + 白卡
支持矢量图标（Unicode）和 Material Design 风格
"""

APP_STYLE = """
/* ===== 全局 ===== */
QMainWindow, QWidget {
    background: #f1f5f9;
    color: #0f172a;
    font-family: "Microsoft YaHei", "Segoe UI", "PingFang SC", -apple-system, sans-serif;
    font-size: 13px;
}
QMainWindow::separator {
    width: 0px;
}

/* ===== 侧边栏 ===== */
QFrame#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0c1222, stop:0.5 #111827, stop:1 #1e293b);
    border: none;
    min-width: 220px;
    max-width: 220px;
}
QFrame#Sidebar QLabel#Brand {
    color: #ffffff;
    font-size: 20px;
    font-weight: 700;
    padding: 22px 18px 2px 18px;
    letter-spacing: 0.3px;
}
QFrame#Sidebar QLabel#BrandSub {
    color: #64748b;
    font-size: 11px;
    padding: 0 18px 18px 18px;
    border-bottom: 1px solid #1e293b;
}
QFrame#Sidebar QLabel#NavSection {
    color: #475569;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    padding: 18px 18px 6px 18px;
    letter-spacing: 1.8px;
}

/* ===== 导航按钮 ===== */
QPushButton#NavButton {
    text-align: left;
    background: transparent;
    color: #94a3b8;
    border-radius: 8px;
    padding: 11px 16px;
    margin: 2px 10px;
    font-size: 13px;
    font-weight: 500;
    border: none;
    border-left: 3px solid transparent;
}
QPushButton#NavButton:hover {
    background: rgba(99, 102, 241, 0.08);
    color: #e2e8f0;
    border-left: 3px solid rgba(99, 102, 241, 0.4);
}
QPushButton#NavButton:checked {
    background: rgba(99, 102, 241, 0.15);
    color: #ffffff;
    font-weight: 600;
    border-left: 3px solid #818cf8;
}
QPushButton#NavButton:pressed {
    background: rgba(99, 102, 241, 0.2);
}

/* ===== 卡片 ===== */
QFrame#Card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}
QFrame#Card:hover {
    border-color: #cbd5e1;
}
QFrame#CardStats {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 20px;
    border-top: 3px solid #6366f1;
}
QFrame#CardStats:hover {
    border-color: #a5b4fc;
}

/* ===== 通用按钮 ===== */
QPushButton {
    border: none;
    border-radius: 8px;
    padding: 9px 20px;
    background: #6366f1;
    color: #ffffff;
    font-size: 13px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton:hover {
    background: #4f46e5;
}
QPushButton:pressed {
    background: #4338ca;
}
QPushButton:disabled {
    background: #e2e8f0;
    color: #94a3b8;
    font-weight: 500;
}
QPushButton#DangerButton {
    background: #ef4444;
}
QPushButton#DangerButton:hover {
    background: #dc2626;
}
QPushButton#DangerButton:pressed {
    background: #b91c1c;
}
QPushButton#SecondaryButton {
    background: #ffffff;
    color: #334155;
    border: 1px solid #e2e8f0;
    font-weight: 500;
}
QPushButton#SecondaryButton:hover {
    background: #f8fafc;
    border-color: #6366f1;
    color: #6366f1;
}
QPushButton#GhostButton {
    background: transparent;
    color: #64748b;
    padding: 6px 12px;
    font-weight: 500;
}
QPushButton#GhostButton:hover {
    background: #f1f5f9;
    color: #0f172a;
}
QPushButton#IconButton {
    background: transparent;
    color: #64748b;
    padding: 6px 10px;
    font-size: 16px;
    border-radius: 8px;
    min-height: 16px;
}
QPushButton#IconButton:hover {
    background: #f1f5f9;
    color: #6366f1;
}

/* ===== 输入框 ===== */
QLineEdit, QTextEdit, QSpinBox {
    border: 1.5px solid #e2e8f0;
    border-radius: 8px;
    padding: 9px 14px;
    background: #ffffff;
    color: #0f172a;
    font-size: 13px;
    selection-background-color: #e0e7ff;
    selection-color: #3730a3;
}
QLineEdit:focus, QTextEdit:focus, QSpinBox:focus {
    border-color: #6366f1;
    background: #ffffff;
}
QLineEdit:hover, QTextEdit:hover, QSpinBox:hover {
    border-color: #a5b4fc;
}
QLineEdit::placeholder, QTextEdit::placeholder {
    color: #94a3b8;
    font-style: italic;
}

/* ===== ComboBox ===== */
QComboBox {
    border: 1.5px solid #e2e8f0;
    border-radius: 8px;
    padding: 9px 14px;
    background: #ffffff;
    color: #0f172a;
    font-size: 13px;
    min-height: 20px;
}
QComboBox:hover {
    border-color: #a5b4fc;
}
QComboBox:focus {
    border-color: #6366f1;
}
QComboBox::drop-down {
    border: none;
    width: 34px;
}
QComboBox::down-arrow {
    width: 10px;
    height: 10px;
}
QComboBox QAbstractItemView {
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    background: #ffffff;
    selection-background-color: #eef2ff;
    selection-color: #4338ca;
    padding: 6px;
    outline: none;
}
QComboBox QAbstractItemView::item {
    min-height: 34px;
    padding: 6px 14px;
    border-radius: 6px;
}
QComboBox QAbstractItemView::item:hover {
    background: #f1f5f9;
}

/* ===== 滚动条 ===== */
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #cbd5e1;
    border-radius: 3px;
    min-height: 40px;
}
QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
    background: none;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}

/* ===== 标签 ===== */
QLabel#Title {
    font-size: 24px;
    font-weight: 700;
    color: #0f172a;
    letter-spacing: -0.3px;
}
QLabel#SectionTitle {
    font-size: 15px;
    font-weight: 600;
    color: #0f172a;
}
QLabel#Muted {
    color: #64748b;
    font-size: 12px;
    font-weight: 400;
}
QLabel#StatValue {
    font-size: 30px;
    font-weight: 800;
    color: #0f172a;
    letter-spacing: -0.5px;
}
QLabel#StatLabel {
    font-size: 12px;
    color: #64748b;
    font-weight: 500;
    letter-spacing: 0.3px;
}
QLabel#Icon {
    font-size: 20px;
    font-weight: 400;
    color: #64748b;
}

/* ===== Tags / Badges ===== */
QLabel#Tag {
    background: #eef2ff;
    color: #4338ca;
    padding: 3px 12px;
    border-radius: 12px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#TagSuccess {
    background: #ecfdf5;
    color: #059669;
    padding: 3px 12px;
    border-radius: 12px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#TagWarning {
    background: #fffbeb;
    color: #d97706;
    padding: 3px 12px;
    border-radius: 12px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#TagDanger {
    background: #fef2f2;
    color: #dc2626;
    padding: 3px 12px;
    border-radius: 12px;
    font-size: 11px;
    font-weight: 600;
}

/* ===== 进度条 ===== */
QProgressBar {
    border: none;
    border-radius: 8px;
    text-align: center;
    background: #e2e8f0;
    height: 22px;
    font-size: 12px;
    font-weight: 600;
    color: #475569;
}
QProgressBar::chunk {
    border-radius: 8px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6366f1, stop:1 #818cf8);
}

/* ===== Dialog ===== */
QDialog {
    background: #f1f5f9;
}
QDialog QLabel#Title {
    font-size: 20px;
}

/* ===== CheckBox ===== */
QCheckBox {
    spacing: 10px;
    color: #334155;
    font-weight: 500;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 2px solid #cbd5e1;
    border-radius: 5px;
    background: #ffffff;
}
QCheckBox::indicator:hover {
    border-color: #6366f1;
}
QCheckBox::indicator:checked {
    background: #6366f1;
    border-color: #6366f1;
}

/* ===== ToolTip ===== */
QToolTip {
    background: #0f172a;
    color: #f1f5f9;
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    font-size: 12px;
}

/* ===== Separator ===== */
QFrame#HSeparator {
    border: none;
    border-top: 1px solid #e2e8f0;
    margin: 4px 0;
}
QFrame#VSeparator {
    border: none;
    border-left: 1px solid #e2e8f0;
}
"""

# Unicode 图标映射
ICONS = {
    "dashboard":    "📊",
    "new_run":      "➕",
    "runs":         "📋",
    "results":      "📈",
    "history":      "🕐",
    "settings":     "⚙️",
    "stop":         "⏹",
    "delete":       "🗑",
    "search":       "🔍",
    "save":         "💾",
    "diagnose":     "🔬",
    "details":      "📄",
    "enlarge":      "🔍",
    "close":        "✕",
    "warning":      "⚠️",
    "success":      "✓",
    "error":        "✗",
    "file":         "📄",
    "folder":       "📁",
    "compress":     "📦",
    "chart":        "📊",
    "back":         "◀",
    "forward":      "▶",
}
