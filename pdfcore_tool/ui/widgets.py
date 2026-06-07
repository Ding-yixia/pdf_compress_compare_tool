from __future__ import annotations
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import Qt, QRectF, QPoint, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QFont, QFontMetrics
from PySide6.QtWidgets import (
    QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QDialog, QScrollArea, QSizePolicy, QToolTip, QGridLayout,
    QTableWidget, QTableWidgetItem, QHeaderView, QTabWidget,
)
from .formatting import human_bytes
from .theme import ICONS

COLORS = [
    QColor("#6366f1"), QColor("#10b981"), QColor("#f59e0b"), QColor("#ef4444"),
    QColor("#8b5cf6"), QColor("#06b6d4"), QColor("#d97706"), QColor("#ec4899"),
    QColor("#14b8a6"), QColor("#f97316"),
]

TAG_COLORS = {
    "压缩有效": ("#f0fdf4", "#16a34a"),
    "优于竞品": ("#f0fdf4", "#16a34a"),
    "历史最佳": ("#f0fdf4", "#16a34a"),
    "较上次进步": ("#f0fdf4", "#16a34a"),
    "追平历史最佳": ("#eff6ff", "#2563eb"),
    "较上次持平": ("#f8fafc", "#64748b"),
    "与竞品持平": ("#f8fafc", "#64748b"),
    "与原文件持平": ("#f8fafc", "#64748b"),
    "压缩后变大": ("#fef2f2", "#dc2626"),
    "落后竞品": ("#fef2f2", "#dc2626"),
    "历史记录更好": ("#fef2f2", "#dc2626"),
    "较上次倒退": ("#fef2f2", "#dc2626"),
}


@dataclass
class Slice:
    label: str
    value: float


class Card(QFrame):
    def __init__(self, title: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(16, 14, 16, 14)
        self.layout.setSpacing(10)

        if title:
            title_label = QLabel(title)
            title_label.setObjectName("SectionTitle")
            self.layout.addWidget(title_label)

    def add_widget(self, widget):
        self.layout.addWidget(widget)

    def add_layout(self, layout):
        self.layout.addLayout(layout)

    def add_stretch(self):
        self.layout.addStretch()


class StatCard(QFrame):
    """A metric display card with a value, label, and optional trend indicator."""

    def __init__(self, value: str, label: str, trend: str | None = None,
                 trend_color: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("CardStats")
        accent_color = trend_color or "#6366f1"
        self.setStyleSheet(f"QFrame#CardStats {{ background: #ffffff; border: 1px solid #e2e8f0; "
                           f"border-radius: 12px; padding: 20px; border-top: 3px solid {accent_color}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(4)

        val = QLabel(value)
        val.setObjectName("StatValue")
        layout.addWidget(val)

        lbl = QLabel(label)
        lbl.setObjectName("StatLabel")
        layout.addWidget(lbl)

        if trend:
            trend_lbl = QLabel(trend)
            trend_lbl.setObjectName("StatLabel")
            if trend_color:
                trend_lbl.setStyleSheet(f"color: {trend_color}; font-weight: 600;")
            else:
                trend_lbl.setStyleSheet("color: #64748b;")
            layout.addWidget(trend_lbl)


class Tag(QLabel):
    def __init__(self, text: str, color_type: str = "default", parent=None):
        super().__init__(text, parent)
        obj_name = {
            "default": "Tag", "success": "TagSuccess",
            "warning": "TagWarning", "danger": "TagDanger",
        }.get(color_type, "Tag")
        self.setObjectName(obj_name)
        self.setWordWrap(False)

    @classmethod
    def from_conclusion(cls, text: str, parent=None):
        for keyword, (bg, fg) in TAG_COLORS.items():
            if keyword in text:
                tag = cls("", parent)
                tag.setText(text)
                tag.setStyleSheet(
                    f"background: {bg}; color: {fg}; padding: 2px 10px; "
                    f"border-radius: 10px; font-size: 11px; font-weight: 500;"
                )
                return tag
        return cls(text, "default", parent)


class DonutChart(QWidget):
    sliceClicked = Signal(str)

    def __init__(self, slices=None, compact=True, parent=None):
        super().__init__(parent)
        self.slices = [Slice(str(s.get("label", "")), float(s.get("value") or 0)) for s in (slices or [])]
        self.compact = compact
        self.hover_index = -1
        self.selected_index = -1
        self.setMouseTracking(True)
        self.setMinimumSize(120 if compact else 340, 120 if compact else 340)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(8, 8, min(self.width(), self.height()) - 16, min(self.width(), self.height()) - 16)
        rect.moveCenter(self.rect().center())
        total = sum(max(0, s.value) for s in self.slices)
        if total <= 0:
            painter.setPen(QColor("#94a3b8"))
            font = QFont()
            font.setPointSize(11)
            painter.setFont(font)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "暂无数据")
            return
        start = 90 * 16
        for i, s in enumerate(self.slices):
            span = -int((max(0, s.value) / total) * 360 * 16)
            color = COLORS[i % len(COLORS)]
            if i == self.hover_index or i == self.selected_index:
                color = color.lighter(118)
            painter.setPen(QPen(QColor("white"), 2))
            painter.setBrush(QBrush(color))
            painter.drawPie(rect, start, span)
            start += span
        hole = QRectF(rect)
        hole.adjust(rect.width() * 0.26, rect.height() * 0.26, -rect.width() * 0.26, -rect.height() * 0.26)
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(hole)
        painter.setPen(QColor("#0f172a"))
        font = QFont()
        font.setBold(True)
        font.setPointSize(9 if self.compact else 13)
        painter.setFont(font)
        fm = QFontMetrics(font)
        total_text = human_bytes(total)
        text_rect = fm.boundingRect(total_text)
        text_rect.moveCenter(hole.center().toPoint())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, total_text)

    def mouseMoveEvent(self, event):
        idx = self._slice_at(event.position().toPoint())
        if idx != self.hover_index:
            self.hover_index = idx
            self.update()
        if idx >= 0:
            s = self.slices[idx]
            total = sum(max(0, item.value) for item in self.slices) or 1
            QToolTip.showText(
                event.globalPosition().toPoint(),
                f"{s.label}: {human_bytes(s.value)} ({s.value / total * 100:.1f}%)",
            )

    def mousePressEvent(self, event):
        idx = self._slice_at(event.position().toPoint())
        if idx >= 0:
            self.selected_index = idx
            self.sliceClicked.emit(self.slices[idx].label)
            self.update()

    def _slice_at(self, point: QPoint) -> int:
        cx, cy = self.width() / 2, self.height() / 2
        dx, dy = point.x() - cx, cy - point.y()
        radius = (min(self.width(), self.height()) - 16) / 2
        dist = (dx * dx + dy * dy) ** 0.5
        if dist < radius * 0.48 or dist > radius:
            return -1
        import math
        angle = (math.degrees(math.atan2(dy, dx)) + 360) % 360
        pos = (90 - angle + 360) % 360
        total = sum(max(0, s.value) for s in self.slices)
        acc = 0.0
        for i, s in enumerate(self.slices):
            span = max(0, s.value) / total * 360 if total else 0
            if acc <= pos <= acc + span:
                return i
            acc += span
        return -1


class ChartDialog(QDialog):
    def __init__(self, title, slices, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, 680)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        title_label = QLabel(title)
        title_label.setObjectName("Title")
        layout.addWidget(title_label)
        chart = DonutChart(slices, compact=False)
        layout.addWidget(chart, 1)
        layout.addWidget(_legend_widget(slices))
        close_btn = QPushButton(f"{ICONS['close']} 关闭")
        close_btn.setObjectName("SecondaryButton")
        close_btn.clicked.connect(self.accept)
        close_layout = QHBoxLayout()
        close_layout.addStretch()
        close_layout.addWidget(close_btn)
        layout.addLayout(close_layout)


class ChartRow(Card):
    def __init__(self, title, subtitle, slices, details=None, on_open: Callable[[], None] | None = None, parent=None):
        super().__init__(parent=parent)
        self.title = title
        self.slices = slices
        head = QHBoxLayout()
        texts = QVBoxLayout()
        texts.setSpacing(2)
        title_label = QLabel(title)
        title_label.setObjectName("SectionTitle")
        title_label.setWordWrap(True)
        subtitle_label = QLabel(subtitle or "")
        subtitle_label.setObjectName("Muted")
        subtitle_label.setWordWrap(True)
        texts.addWidget(title_label)
        if subtitle:
            texts.addWidget(subtitle_label)
        head.addLayout(texts, 1)

        btn_group = QHBoxLayout()
        btn_group.setSpacing(6)
        enlarge = QPushButton(f"{ICONS['enlarge']} 放大")
        enlarge.setObjectName("SecondaryButton")
        enlarge.clicked.connect(self.open_dialog)
        btn_group.addWidget(enlarge)
        if on_open:
            open_btn = QPushButton(f"{ICONS['details']} 详情")
            open_btn.clicked.connect(on_open)
            btn_group.addWidget(open_btn)
        head.addLayout(btn_group)
        self.layout.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(16)
        chart = DonutChart(slices, compact=True)
        chart.setFixedSize(140, 140)
        body.addWidget(chart)

        right = QVBoxLayout()
        right.setSpacing(6)
        right.addWidget(_legend_widget(slices))
        right.addSpacing(4)
        for line in details or []:
            label = QLabel(line)
            label.setObjectName("Muted")
            label.setWordWrap(True)
            right.addWidget(label)
        body.addLayout(right, 1)
        self.layout.addLayout(body)

    def open_dialog(self):
        ChartDialog(self.title, self.slices, self).exec()


class MetricsGrid(QWidget):
    def __init__(self, metrics: list[tuple[str, str]], cols: int = 3, parent=None):
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        for i, (key, value) in enumerate(metrics):
            row, col = divmod(i, cols)
            cell = QFrame()
            cell.setObjectName("Card")
            cell_layout = QVBoxLayout(cell)
            cell_layout.setContentsMargins(12, 10, 12, 10)
            cell_layout.setSpacing(2)

            val_label = QLabel(value)
            val_label.setObjectName("StatValue")
            val_label.setStyleSheet("font-size: 18px;")
            cell_layout.addWidget(val_label)

            key_label = QLabel(key)
            key_label.setObjectName("Muted")
            cell_layout.addWidget(key_label)

            layout.addWidget(cell, row, col)


def _legend_widget(slices):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    total = sum(float(s.get("value") or 0) for s in slices) or 1
    for i, s in enumerate(slices):
        row = QHBoxLayout()
        row.setSpacing(6)
        dot = QLabel("\u25cf")
        dot.setStyleSheet(f"color: {COLORS[i % len(COLORS)].name()}; font-size: 14px;")
        row.addWidget(dot)
        pct_val = float(s.get('value') or 0) / total * 100
        text = QLabel(f"{s.get('label', '')}: {human_bytes(s.get('value', 0))} ({pct_val:.1f}%)")
        text.setObjectName("Muted")
        text.setWordWrap(True)
        row.addWidget(text, 1)
        layout.addLayout(row)
    return widget


class ScrollColumn(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.vbox = QVBoxLayout(self.container)
        self.vbox.setContentsMargins(0, 0, 0, 0)
        self.vbox.setSpacing(12)
        self.setWidget(self.container)

    def clear(self):
        while self.vbox.count():
            item = self.vbox.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def add(self, widget):
        self.vbox.addWidget(widget)

    def add_layout(self, layout):
        self.vbox.addLayout(layout)

    def finish(self):
        self.vbox.addStretch(1)


class DeepComparisonDialog(QDialog):
    """深度页面对象对比对话框：字节级 + 全类别 + 颜色编码。"""

    COLORS = {
        "increase": QColor("#fee2e2"),
        "decrease": QColor("#dcfce7"),
        "neutral": QColor("#f8fafc"),
    }
    TEXT_INC = QColor("#dc2626")
    TEXT_DEC = QColor("#16a34a")

    # 字节字段列表（用于表格列）
    BYTE_COLUMNS = [
        ("font_bytes", "字体"),
        ("image_bytes", "图片"),
        ("xobj_bytes", "XObject"),
        ("stream_bytes", "内容流"),
        ("meta_bytes", "元数据"),
        ("annot_bytes", "注释"),
        ("objstm_bytes", "对象流"),
        ("other_bytes", "其他"),
    ]

    def __init__(self, title: str, comparison_data: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(1200, 820)
        self.data = comparison_data

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        head = QLabel(f"{ICONS['chart']} {title}")
        head.setObjectName("Title")
        layout.addWidget(head)

        tabs = QTabWidget()
        tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #e2e8f0; border-radius: 8px; background: #fff; padding: 8px; }
            QTabBar::tab { padding: 8px 20px; font-weight: 500; border: none; }
            QTabBar::tab:selected { color: #6366f1; border-bottom: 2px solid #6366f1; }
            QTabBar::tab:hover { color: #4f46e5; }
        """)
        if "vs_original" in self.data and self.data["vs_original"]:
            tabs.addTab(self._build_tab(self.data["vs_original"]), f"{ICONS['file']} PDFCore vs 原始PDF")
        if "vs_competitor" in self.data and self.data["vs_competitor"]:
            tabs.addTab(self._build_tab(self.data["vs_competitor"]), f"{ICONS['compress']} PDFCore vs PDFelement")
        layout.addWidget(tabs, 1)

        close_btn = QPushButton(f"{ICONS['close']} 关闭")
        close_btn.setObjectName("SecondaryButton")
        close_btn.clicked.connect(self.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _build_tab(self, data: dict) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)

        # ---- 资源贡献度排名（字节级） ----
        ranking = data.get("resource_ranking", [])
        if ranking:
            rank_card = Card(f"{ICONS['chart']} 资源贡献度排名（按字节差异总量降序）")
            for item in ranking:
                row = QHBoxLayout()
                row.setSpacing(10)
                lbl = QLabel(item["resource"])
                lbl.setObjectName("SectionTitle")
                lbl.setMinimumWidth(80)
                row.addWidget(lbl)

                bar = QFrame()
                bar.setMinimumHeight(22)
                bar.setMaximumHeight(22)
                pct = max(item["contribution_pct"], 2)
                bar.setStyleSheet(
                    f"background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                    f"stop:0 #6366f1, stop:1 #818cf8); "
                    f"border-radius: 4px; min-width: {int(pct * 2.5)}px; max-width: {int(pct * 2.5)}px;"
                )
                row.addWidget(bar)

                byte_str = human_bytes(item["total_diff"])
                pct_str = item["contribution_pct"]
                row.addWidget(QLabel(f"{byte_str}  ({pct_str}%)"))
                row.addStretch()
                rank_card.add_layout(row)
            layout.addWidget(rank_card)

        # ---- 净变化汇总（字节级） ----
        net = data.get("net_change", {})
        net_card = Card(f"{ICONS['details']} 净变化汇总（正=增加 负=减少，红色=增大 绿色=减小）")
        net_grid = QGridLayout()
        net_grid.setSpacing(16)
        col = 0
        for key in ["font_bytes", "image_bytes", "xobj_bytes", "stream_bytes",
                     "meta_bytes", "annot_bytes", "objstm_bytes", "other_bytes"]:
            val = net.get(key, 0)
            if val == 0:
                continue
            color = "#dc2626" if val > 0 else "#16a34a"
            sign = "+" if val > 0 else ""
            label_lookup = dict(self.BYTE_COLUMNS)
            name = label_lookup.get(key, key)
            lbl = QLabel(f"{name}: {sign}{human_bytes(val)}")
            lbl.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {color};")
            net_grid.addWidget(lbl, 0, col)
            col += 1
        net_grid.setColumnStretch(col, 1)
        net_card.add_layout(net_grid)
        layout.addWidget(net_card)

        # ---- 页面差异排序表（字节级） ----
        page_deltas = data.get("page_deltas", [])
        table_card = Card(f"{ICONS['file']} 页面差异排序（按总字节差异降序，红色=增加 绿色=减少）")
        layout.addWidget(table_card)

        if page_deltas:
            # 列定义: (字段名, 列标题)
            columns = [("page", "页面"), ("total_bytes", "总差异")] + self.BYTE_COLUMNS
            table = QTableWidget()
            table.setColumnCount(len(columns))
            table.setHorizontalHeaderLabels([c[1] for c in columns])
            table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            table.verticalHeader().setVisible(False)
            table.setAlternatingRowColors(True)
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            table.horizontalHeader().setStretchLastSection(True)
            table.setStyleSheet("""
                QTableWidget { border: none; background: white; }
                QTableWidget::item { padding: 4px 8px; font-size: 12px; }
                QHeaderView::section { background: #f8fafc; font-weight: 600; padding: 6px 8px;
                                       border: none; border-bottom: 2px solid #e2e8f0; color: #475569; }
                QTableWidget::item:alternate { background: #f8fafc; }
            """)

            for rank, d in enumerate(page_deltas, 1):
                row_idx = table.rowCount()
                table.insertRow(row_idx)

                items = []
                items.append(QTableWidgetItem(f"#{rank}"))
                items.append(QTableWidgetItem(f"第{d.get('page', '?')}页"))

                # 总差异列（始终显示）
                total_item = self._diff_item(d.get("total_bytes", 0), show_abs=True)
                items.append(total_item)

                # 各资源字节列
                for field, _ in self.BYTE_COLUMNS:
                    items.append(self._diff_item(d.get(field, 0)))

                for col, item in enumerate(items):
                    table.setItem(row_idx, col, item)

            table_card.add_widget(table)
        else:
            table_card.add_widget(QLabel("未检测到页面级差异数据。"))

        return widget

    def _diff_item(self, value: int, show_abs=False) -> QTableWidgetItem:
        """创建带颜色编码的表格单元（字节级）。"""
        if value == 0:
            text = "0"
        elif show_abs:
            text = human_bytes(abs(value))
        else:
            text = f"{'+' if value > 0 else ''}{human_bytes(value)}"
        item = QTableWidgetItem(text)
        if value > 0:
            item.setBackground(self.COLORS["increase"])
            item.setForeground(self.TEXT_INC)
        elif value < 0:
            item.setBackground(self.COLORS["decrease"])
            item.setForeground(self.TEXT_DEC)
        else:
            item.setBackground(self.COLORS["neutral"])
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return item