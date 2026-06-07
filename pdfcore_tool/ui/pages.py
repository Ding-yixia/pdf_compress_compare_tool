from __future__ import annotations

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFileDialog,
    QLineEdit, QTextEdit, QComboBox, QProgressBar, QMessageBox, QDialog,
    QSpinBox, QCheckBox, QGridLayout, QFrame,
)

from pdfcore_tool.core.database import Database
from pdfcore_tool.core.analyzer import Analyzer, AnalyzeConfig, MODE_SIMPLE, MODE_ANALYSIS
from pdfcore_tool.core.reporting import run_chart_rows, metric_chart_rows, structural_delta_rows, per_page_comparison_rows, deep_page_comparison_data, resource_category_comparison_rows
from pdfcore_tool.core.config import AppYamlConfig, save_config
from .widgets import Card, StatCard, ChartRow, ScrollColumn, Tag, MetricsGrid, DeepComparisonDialog
from .formatting import human_bytes, pct
from .theme import ICONS


# ──────────────────────────────────────────────
# Analyze Worker
# ──────────────────────────────────────────────

class AnalyzeWorker(QThread):
    progress = Signal(str, int, int)
    finishedRun = Signal(int)
    failed = Signal(str)

    def __init__(self, db_path: str, config: AnalyzeConfig):
        super().__init__()
        self.db_path = db_path
        self.config = config
        self._analyzer = None

    def run(self):
        db = Database(self.db_path)
        try:
            analyzer = Analyzer(db)
            self._analyzer = analyzer
            run_id = analyzer.analyze(self.config, progress=lambda name, i, total: self.progress.emit(name, i, total))
            if not analyzer._abort:
                self.finishedRun.emit(run_id)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self._analyzer = None
            db.close()

    def request_abort(self):
        if self._analyzer:
            self._analyzer.abort()


# ──────────────────────────────────────────────
# Dashboard Page
# ──────────────────────────────────────────────

class DashboardPage(QWidget):
    def __init__(self, db: Database, app_config: AppYamlConfig, open_run):
        super().__init__()
        self.db = db
        self.app_config = app_config
        self.open_run = open_run
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Header
        header = QVBoxLayout()
        header.setSpacing(4)
        title = QLabel("PDFCore 压缩效果对比工作台")
        title.setObjectName("Title")
        header.addWidget(title)
        subtitle = QLabel(f"{ICONS['compress']} 简单模式快速判断体积收益 · 分析模式深入定位 PDF 结构差异")
        subtitle.setObjectName("Muted")
        header.addWidget(subtitle)
        layout.addLayout(header)

        self.stats_grid = QWidget()
        self.stats_layout = QHBoxLayout(self.stats_grid)
        self.stats_layout.setSpacing(12)
        self.stats_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stats_grid)

        self.content = ScrollColumn()
        layout.addWidget(self.content, 1)
        self.refresh()

    def refresh(self):
        self._rebuild_stats()
        self.content.clear()
        summary = self.db.dashboard_summary()
        latest = summary["latest"]
        if latest:
            run_id = int(latest["id"])
            # 总览页只显示最新批次，检查是否为分析模式以决定是否允许点击查看结构
            latest_run = self.db.run(run_id)
            is_analysis = latest_run and str(latest_run["mode"]) == MODE_ANALYSIS
            page_size = int(self.app_config.ui.page_size or 120)
            for row in run_chart_rows(self.db, run_id)[:page_size]:
                details = [
                    f"PDFCore 节省：{human_bytes(row['metrics']['saved_bytes'])}",
                    f"压缩率：{pct(row['metrics']['compression_rate'])}",
                    f"相对竞品差值：{human_bytes(row['metrics']['competitor_delta'])}",
                    f"历史最佳差值：{human_bytes(row['metrics']['history_best_delta'])}",
                ]
                if is_analysis:
                    details.append("点击查看结构诊断")
                self.content.add(ChartRow(
                    row["title"], row["subtitle"], row["slices"],
                    details=details,
                    # 点击后跳转到批次结果页，由 open_run 判断是否打开结构诊断
                    on_open=lambda _, rid=row["id"], r=run_id: self.open_run(r, rid),
                ))
        else:
            card = Card()
            card.add_widget(QLabel("还没有分析批次。请先在左侧导航中点击「新建测试」开始。"))
            self.content.add(card)
        self.content.finish()

    def _rebuild_stats(self):
        # Clear existing
        while self.stats_layout.count():
            item = self.stats_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        summary = self.db.dashboard_summary()
        latest = summary["latest"]
        latest_text = f"#{latest['id']} {latest['name']}" if latest else "暂无"

        cards_data = [
            (str(summary["run_count"]), "总批次数", None, None),
            (str(summary["file_count"]), "累计文件数", None, None),
            (latest_text, "最近批次", None, None),
        ]
        for value, label, trend, color in cards_data:
            self.stats_layout.addWidget(StatCard(value, label, trend, color))


# ──────────────────────────────────────────────
# New Run Page
# ──────────────────────────────────────────────

class NewRunPage(QWidget):
    def __init__(self, db: Database, db_path: str, app_config: AppYamlConfig, on_done):
        super().__init__()
        self.db = db
        self.db_path = db_path
        self.app_config = app_config
        self.on_done = on_done
        self.worker = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Header
        header = QVBoxLayout()
        header.setSpacing(4)
        title = QLabel("新建压缩效果对比")
        title.setObjectName("Title")
        header.addWidget(title)
        subtitle = QLabel(f"{ICONS['settings']} 配置源目录和压缩输出目录，选择运行模式后开始分析")
        subtitle.setObjectName("Muted")
        header.addWidget(subtitle)
        layout.addLayout(header)

        # Form
        form = Card()
        form_layout = QGridLayout()
        form_layout.setContentsMargins(0, 0, 0, 0)
        form_layout.setVerticalSpacing(12)
        form_layout.setHorizontalSpacing(16)

        self.name_edit = QLineEdit(app_config.defaults.run_name)
        self.name_edit.setPlaceholderText("例如：PDFCore 159 份对比")

        self.label_edit = QLineEdit(app_config.defaults.run_label)
        self.label_edit.setPlaceholderText("例如：local_159_files")

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("简单模式：只看文件大小、竞品对比、历史记录", MODE_SIMPLE)
        self.mode_combo.addItem("分析模式：额外提取 PDF 结构指标", MODE_ANALYSIS)
        default_mode = app_config.analysis.default_mode
        self.mode_combo.setCurrentIndex(1 if default_mode == MODE_ANALYSIS else 0)

        self.max_files = QSpinBox()
        self.max_files.setRange(0, 1000000)
        self.max_files.setValue(int(app_config.analysis.max_files or 0))
        self.max_files.setSpecialValueText("不限制")
        self.max_files.setToolTip("0 表示不限制文件数量")

        self.source_edit = QLineEdit(app_config.defaults.source_dir)
        self.source_edit.setPlaceholderText("选择源 PDF 文件目录")
        self.core_edit = QLineEdit(app_config.defaults.pdfcore_dir)
        self.core_edit.setPlaceholderText("选择 PDFCore 输出目录")
        self.element_edit = QLineEdit(app_config.defaults.pdfelement_dir)
        self.element_edit.setPlaceholderText("选择 PDFelement 输出目录（可选）")

        self.notes_edit = QTextEdit("")
        self.notes_edit.setPlaceholderText("可添加备注信息...")
        self.notes_edit.setMaximumHeight(80)

        row = 0
        for label_text, widget in [
            ("批次名称", self.name_edit),
            ("实验标签", self.label_edit),
            ("运行模式", self.mode_combo),
            ("最大文件数", self.max_files),
        ]:
            lbl = QLabel(label_text)
            lbl.setObjectName("Muted")
            lbl.setStyleSheet("font-weight: 600;")
            form_layout.addWidget(lbl, row, 0, Qt.AlignmentFlag.AlignTop)
            form_layout.addWidget(widget, row, 1)
            row += 1

        form_layout.addWidget(QLabel("源 PDF 目录"), row, 0, Qt.AlignmentFlag.AlignTop)
        form_layout.addWidget(_path_row(self.source_edit, self), row, 1)
        row += 1
        form_layout.addWidget(QLabel("PDFCore 输出目录"), row, 0, Qt.AlignmentFlag.AlignTop)
        form_layout.addWidget(_path_row(self.core_edit, self), row, 1)
        row += 1
        form_layout.addWidget(QLabel("PDFelement 输出（可选）"), row, 0, Qt.AlignmentFlag.AlignTop)
        form_layout.addWidget(_path_row(self.element_edit, self), row, 1)
        row += 1

        form_layout.addWidget(QLabel("备注"), row, 0, Qt.AlignmentFlag.AlignTop)
        form_layout.addWidget(self.notes_edit, row, 1)
        row += 1

        form.add_layout(form_layout)

        # Progress area
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.status = QLabel("")
        self.status.setObjectName("Muted")

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.start_btn = QPushButton(f"{ICONS['compress']} 开始分析")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self.start)
        self.stop_btn = QPushButton(f"{ICONS['stop']} 终止")
        self.stop_btn.setObjectName("DangerButton")
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.setVisible(False)
        self.stop_btn.clicked.connect(self.stop_analysis)
        save_btn = QPushButton(f"{ICONS['save']} 保存为默认配置")
        save_btn.setObjectName("SecondaryButton")
        save_btn.clicked.connect(self.save_defaults)
        btn_row.addWidget(self.start_btn)
        btn_row.addWidget(self.stop_btn)
        btn_row.addWidget(save_btn)
        btn_row.addStretch()

        form.add_layout(btn_row)
        form.add_widget(self.progress)
        form.add_widget(self.status)
        layout.addWidget(form)
        layout.addStretch(1)

    def pick_dir(self, target):
        path = QFileDialog.getExistingDirectory(self, "选择目录")
        if path:
            target.setText(path)

    def save_defaults(self):
        self.app_config.defaults.source_dir = self.source_edit.text().strip()
        self.app_config.defaults.pdfcore_dir = self.core_edit.text().strip()
        self.app_config.defaults.pdfelement_dir = self.element_edit.text().strip()
        self.app_config.defaults.run_name = self.name_edit.text().strip() or "PDFCore 自动化测试"
        self.app_config.defaults.run_label = self.label_edit.text().strip()
        self.app_config.analysis.default_mode = self.mode_combo.currentData()
        self.app_config.analysis.max_files = int(self.max_files.value())
        save_config(self.app_config)
        QMessageBox.information(self, "已保存", "默认目录、模式和批次信息已经写入 config/app.yaml。")

    def start(self):
        if not self.source_edit.text().strip() or not self.core_edit.text().strip():
            QMessageBox.warning(self, "目录缺失", "请至少选择源 PDF 目录和 PDFCore 输出目录。")
            return
        mode = self.mode_combo.currentData()
        config = AnalyzeConfig(
            source_dir=self.source_edit.text().strip(),
            pdfcore_dir=self.core_edit.text().strip(),
            pdfelement_dir=self.element_edit.text().strip(),
            name=self.name_edit.text().strip() or "PDFCore 自动化测试",
            label=self.label_edit.text().strip(),
            mode=mode,
            notes=self.notes_edit.toPlainText().strip(),
            max_files=int(self.max_files.value()),
        )
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.status.setText(f"正在分析：{mode}")
        self.start_btn.setVisible(False)
        self.stop_btn.setVisible(True)
        self.stop_btn.setEnabled(True)
        self.worker = AnalyzeWorker(self.db_path, config)
        self.worker.progress.connect(self.on_progress)
        self.worker.finishedRun.connect(self.on_finished)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

    def on_progress(self, name, index, total):
        self.status.setText(f"正在处理 {index}/{total}：{name}")
        self.progress.setValue(int(index / max(1, total) * 100))

    def on_finished(self, run_id):
        self.start_btn.setVisible(True)
        self.stop_btn.setVisible(False)
        QMessageBox.information(self, "完成", f"分析完成，批次 #{run_id}")
        self.on_done(run_id)

    def on_failed(self, message):
        self.start_btn.setVisible(True)
        self.stop_btn.setVisible(False)
        self.progress.setVisible(False)
        QMessageBox.critical(self, "分析失败", message)

    def stop_analysis(self):
        self.stop_btn.setEnabled(False)
        self.status.setText("正在中止...")
        if self.worker:
            self.worker.request_abort()


# ──────────────────────────────────────────────
# Runs Page (History Batches)
# ──────────────────────────────────────────────

class RunsPage(QWidget):
    def __init__(self, db: Database, open_run):
        super().__init__()
        self.db = db
        self.open_run = open_run

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QVBoxLayout()
        header.setSpacing(4)
        title = QLabel("历史批次")
        title.setObjectName("Title")
        header.addWidget(title)
        subtitle = QLabel(f"{ICONS['runs']} 所有已执行的分析批次列表")
        subtitle.setObjectName("Muted")
        header.addWidget(subtitle)
        layout.addLayout(header)

        self.content = ScrollColumn()
        layout.addWidget(self.content, 1)
        self.refresh()

    def refresh(self):
        self.content.clear()
        runs = self.db.runs()
        if not runs:
            card = Card()
            card.add_widget(QLabel("暂无历史批次。请先新建测试。"))
            self.content.add(card)
        for run in runs:
            card = Card()
            row = QHBoxLayout()
            texts = QVBoxLayout()
            texts.setSpacing(4)

            title_row = QHBoxLayout()
            title_row.setSpacing(8)
            title_lbl = QLabel(f"#{run['id']} {run['name']}")
            title_lbl.setObjectName("SectionTitle")
            title_row.addWidget(title_lbl)

            # Status tag
            status = run["status"]
            if status == "completed":
                status_tag = Tag("已完成", "success")
            elif status == "running":
                status_tag = Tag("运行中", "warning")
            elif status == "failed":
                status_tag = Tag("失败", "danger")
            else:
                status_tag = Tag(status, "default")
            title_row.addWidget(status_tag)
            title_row.addStretch()
            texts.addLayout(title_row)

            meta = QLabel(
                f"{run['mode']} · {run['label']} · {run['created_at']}"
                + (f" ｜ {run['source_dir']}" if run['source_dir'] else "")
            )
            meta.setObjectName("Muted")
            meta.setWordWrap(True)
            texts.addWidget(meta)

            row.addLayout(texts, 1)
            open_btn = QPushButton(f"{ICONS['details']} 打开")
            open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            open_btn.clicked.connect(lambda _, rid=int(run["id"]): self.open_run(rid, None))
            row.addWidget(open_btn)
            delete_btn = QPushButton(f"{ICONS['delete']} 删除")
            delete_btn.setObjectName("DangerButton")
            delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            delete_btn.clicked.connect(lambda _, rid=int(run["id"]): self.delete_run(rid))
            row.addWidget(delete_btn)
            card.add_layout(row)
            self.content.add(card)

        self.content.finish()

    def delete_run(self, rid: int):
        reply = QMessageBox.warning(
            self, "确认删除",
            f"确定要删除批次 #{rid} 及其所有文件数据吗？\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.delete_run(rid)
            self.refresh()


# ──────────────────────────────────────────────
# Run Results Page
# ──────────────────────────────────────────────

class RunResultsPage(QWidget):
    def __init__(self, db: Database):
        super().__init__()
        self.db = db

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QVBoxLayout()
        header.setSpacing(4)
        title = QLabel("批次结果")
        title.setObjectName("Title")
        header.addWidget(title)
        subtitle = QLabel(f"{ICONS['chart']} 选择批次查看每个文件的详细压缩对比结果")
        subtitle.setObjectName("Muted")
        header.addWidget(subtitle)
        layout.addLayout(header)

        # Filters
        filters_card = Card()
        filters_layout = QGridLayout()
        filters_layout.setContentsMargins(0, 0, 0, 0)
        filters_layout.setVerticalSpacing(8)
        filters_layout.setHorizontalSpacing(12)

        self.run_combo = QComboBox()
        self.run_combo.setMinimumWidth(300)

        self.view_combo = QComboBox()
        self.view_combo.addItem("简单模式视图", MODE_SIMPLE)
        self.view_combo.addItem("分析模式视图", MODE_ANALYSIS)

        self.search = QLineEdit()
        self.search.setPlaceholderText(f"{ICONS['search']} 按文件名过滤...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.render)

        self.view_combo.currentIndexChanged.connect(self.render)
        filters_layout.addWidget(QLabel("选择批次"), 0, 0)
        filters_layout.addWidget(self.run_combo, 0, 1)
        filters_layout.addWidget(QLabel("视图模式"), 0, 2)
        filters_layout.addWidget(self.view_combo, 0, 3)
        filters_layout.addWidget(QLabel("搜索文件"), 1, 0)
        filters_layout.addWidget(self.search, 1, 1, 1, 3)

        filters_card.add_layout(filters_layout)
        layout.addWidget(filters_card)

        # Toolbar
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.summary_bar = QLabel("")
        self.summary_bar.setObjectName("Muted")
        self.summary_bar.setStyleSheet("padding: 4px 0;")
        toolbar.addWidget(self.summary_bar, 1)
        diag_btn = QPushButton(f"{ICONS['diagnose']} 诊断数据")
        diag_btn.setObjectName("SecondaryButton")
        diag_btn.setToolTip("检查当前批次在数据库中的实际数据状态")
        diag_btn.clicked.connect(self.run_diagnostic)
        toolbar.addWidget(diag_btn)
        layout.addLayout(toolbar)

        # ---- 批次汇总看板 ----
        self.summary_card = Card()
        self.summary_card.setVisible(False)
        self.summary_layout = QHBoxLayout()
        self.summary_layout.setContentsMargins(0, 0, 0, 0)
        self.summary_layout.setSpacing(12)
        self.summary_card.add_layout(self.summary_layout)
        layout.addWidget(self.summary_card)

        self.content = ScrollColumn()
        layout.addWidget(self.content, 1)
        self.reload_runs()

    def reload_runs(self):
        self.run_combo.blockSignals(True)
        self.run_combo.clear()
        for run in self.db.runs():
            self.run_combo.addItem(f"#{run['id']} {run['name']} [{run['mode']}]", int(run["id"]))
        self.run_combo.blockSignals(False)
        try:
            self.run_combo.currentIndexChanged.disconnect()
        except Exception:
            pass
        self.run_combo.currentIndexChanged.connect(self.render)
        self.render()

    def open_run(self, run_id: int, file_result_id=None):
        self.reload_runs()
        for i in range(self.run_combo.count()):
            if self.run_combo.itemData(i) == run_id:
                self.run_combo.setCurrentIndex(i)
                break
        self.render()
        # 只有 analysis 模式的批次才打开结构诊断对话框
        if file_result_id:
            run = self.db.run(run_id)
            if run and str(run["mode"]) == MODE_ANALYSIS:
                self.show_file_detail(file_result_id)

    def render(self, *args):
        run_id = self.run_combo.currentData()
        self.content.clear()
        if not run_id:
            self.summary_bar.setText("请选择一个批次")
            self.content.finish()
            return

        view_mode = self.view_combo.currentData()
        # 检查批次实际运行模式，避免简单模式运行的批次在"分析模式视图"下误显示「详情」按钮
        run = self.db.run(int(run_id))
        actual_mode = str(run["mode"]) if run else ""
        is_analysis_run = actual_mode == MODE_ANALYSIS

        keyword = self.search.text().strip().lower()
        rows = run_chart_rows(self.db, int(run_id))

        # Filter
        if keyword:
            rows = [r for r in rows if keyword in r["title"].lower()]

        mode_hint = ""
        if view_mode == MODE_ANALYSIS and not is_analysis_run:
            mode_hint = "（该批次为简单模式运行，无结构数据）"
        elif view_mode == MODE_ANALYSIS:
            mode_hint = "（点击「详情」查看 PDF 结构诊断）"
        self.summary_bar.setText(f"共 {len(rows)} 个文件 {mode_hint}".strip())

        # 构建批次汇总看板
        self._build_summary(run_id, rows)

        for row in rows:
            details = [
                f"PDFCore: {human_bytes(row['metrics']['pdfcore_size'])}",
                f"相对原文件节省: {human_bytes(row['metrics']['saved_bytes'])} / {pct(row['metrics']['compression_rate'])}",
                f"相对 PDFelement: {human_bytes(row['metrics']['competitor_delta'])}",
                f"历史最佳差值: {human_bytes(row['metrics']['history_best_delta'])}",
            ]
            if view_mode == MODE_ANALYSIS:
                if is_analysis_run:
                    details.append("点击「详情」查看三方 PDF 结构估算数据")
                else:
                    details.append("该批次为简单模式运行，无结构指标数据")
            self.content.add(ChartRow(
                row["title"], row["subtitle"], row["slices"],
                details=details,
                # 只有批次实际是 analysis 模式才显示「详情」按钮
                on_open=(lambda _, fid=row["id"]: self.show_file_detail(fid)) if view_mode == MODE_ANALYSIS and is_analysis_run else None,
            ))
        self.content.finish()

    def _build_summary(self, run_id, rows):
        """构建批次级别的汇总统计看板。"""
        # 清空旧的 summary 卡片
        while self.summary_layout.count():
            item = self.summary_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        if not rows:
            self.summary_card.setVisible(False)
            return

        # 计算汇总数据
        total_src = sum(r["metrics"]["source_size"] for r in rows)
        total_core = sum(r["metrics"]["pdfcore_size"] for r in rows)
        total_elem = sum(r["metrics"]["pdfelement_size"] for r in rows)
        total_saved = total_src - total_core
        compression_rate = (total_saved / total_src * 100) if total_src else 0
        n_compressed = sum(1 for r in rows if r["metrics"]["pdfcore_size"] < r["metrics"]["source_size"])
        n_enlarged = sum(1 for r in rows if r["metrics"]["pdfcore_size"] > r["metrics"]["source_size"])
        n_ok = sum(1 for r in rows if r["metrics"]["pdfcore_size"] > 0)
        n_missing = sum(1 for r in rows if r["metrics"]["pdfcore_size"] == 0)
        competitor_delta = total_core - total_elem if total_elem else 0

        # 统计卡片
        stats = [
            ("总原始大小", human_bytes(total_src), None, None),
            ("PDFCore 总大小", human_bytes(total_core), None, None),
            ("总节省空间", human_bytes(total_saved),
             f"{compression_rate:.1f}% 压缩率", "#059669"),
            ("竞品总大小", human_bytes(total_elem) if total_elem else "—",
             f"差值: {human_bytes(abs(competitor_delta))}" if total_elem else "无竞品数据",
             "#dc2626" if competitor_delta > 0 else "#059669"),
            ("有效压缩", f"{n_compressed}/{len(rows)} 个文件",
             f"{n_enlarged} 个变大, {n_missing} 个缺失", "#059669" if n_compressed > 0 else "#dc2626"),
            ("批次操作", f"{n_ok} 个成功",
             f"run_id={run_id}", "#64748b"),
        ]

        for value, label, trend, color in stats:
            card = StatCard(str(value), str(label), trend, color)
            self.summary_layout.addWidget(card)

        self.summary_card.setVisible(True)

    def run_diagnostic(self):
        """诊断按钮：直接查询数据库中当前批次的数据状态。"""
        run_id = self.run_combo.currentData()
        if not run_id:
            QMessageBox.information(self, "诊断", "请先选择一个批次。")
            return
        run = self.db.run(int(run_id))
        if not run:
            QMessageBox.information(self, "诊断", "批次不存在。")
            return
        # 直接 SQL 查询 document_metrics 记录数
        total_metrics = self.db.conn.execute(
            "SELECT COUNT(*) n FROM document_metrics dm "
            "JOIN file_results fr ON fr.id=dm.file_result_id "
            "WHERE fr.run_id=?", (run_id,)
        ).fetchone()
        total = int(total_metrics["n"]) if total_metrics else 0
        file_count = self.db.file_count_for_run(int(run_id))
        # 检查当前视图下展示的前几个文件
        sample = list(self.db.conn.execute(
            "SELECT fr.id, fr.filename, "
            "(SELECT COUNT(*) FROM document_metrics dm WHERE dm.file_result_id=fr.id) AS mcount "
            "FROM file_results fr WHERE fr.run_id=? ORDER BY fr.filename LIMIT 5",
            (run_id,)
        ))
        lines = [f"批次 #{run['id']} mode={run['mode']} status={run['status']}",
                 f"文件总数: {file_count}",
                 f"document_metrics 记录数: {total}",
                 f"",
                 f"前5个文件的指标状态:"]
        for s in sample:
            fid = int(s["id"])
            fn = s["filename"]
            mc = int(s["mcount"])
            mark = "✓" if mc > 0 else "✗"
            lines.append(f"  [{mark}] id={fid} {fn} → {mc} 条指标")
        msg = "\n".join(lines)
        QMessageBox.information(self, "数据库诊断结果", msg)

    def _open_deep_comparison(self, file_result_id: int):
        """打开深度页面对象对比对话框。"""
        data = deep_page_comparison_data(self.db, file_result_id)
        if not data:
            QMessageBox.information(self, "提示", "该文件没有足够的页面级数据进行分析。\n请使用「分析模式」重新运行。")
            return
        dialog = DeepComparisonDialog("页面对象深度对比", data, self)
        dialog.exec()

    def show_file_detail(self, file_result_id: int):
        rows = metric_chart_rows(self.db, file_result_id)
        deltas = structural_delta_rows(self.db, file_result_id)
        # 调试输出
        run_info_debug = self.db.conn.execute(
            "SELECT r.id, r.mode, r.status, fr.filename FROM runs r "
            "JOIN file_results fr ON fr.run_id=r.id WHERE fr.id=?",
            (file_result_id,)
        ).fetchone()
        metrics_count = self.db.conn.execute(
            "SELECT COUNT(*) n FROM document_metrics WHERE file_result_id=?",
            (file_result_id,)
        ).fetchone()
        print(f"[DEBUG] show_file_detail(fid={file_result_id}) "
              f"run=#{run_info_debug['id'] if run_info_debug else '?'} "
              f"file={run_info_debug['filename'] if run_info_debug else '?'} "
              f"mode={run_info_debug['mode'] if run_info_debug else '?'} "
              f"metric_chart_rows={len(rows)} "
              f"document_metrics_count={int(metrics_count['n']) if metrics_count else 0}")
        dialog = QDialog(self)
        dialog.setWindowTitle("PDF 结构诊断详情")
        dialog.resize(1020, 860)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        title = QLabel("分析模式：PDF 结构诊断")
        title.setObjectName("Title")
        layout.addWidget(title)

        scroll = ScrollColumn()
        layout.addWidget(scroll, 1)

        if not rows:
            card = Card()
            # 检查 document_metrics 表中是否有任何数据，帮助诊断
            count_all = self.db.conn.execute("SELECT COUNT(*) n FROM document_metrics").fetchone()
            total_doc_metrics = int(count_all["n"]) if count_all else 0
            run_info = self.db.conn.execute(
                "SELECT r.id, r.mode, r.status FROM runs r "
                "JOIN file_results fr ON fr.run_id=r.id "
                "WHERE fr.id=?", (file_result_id,)
            ).fetchone()
            parts = ["⚠ 当前文件没有结构指标"]
            if run_info:
                parts.append(f"批次 #{run_info['id']} → 模式: {run_info['mode']}  状态: {run_info['status']}")
            parts.append(f"库中 document_metrics 总记录数: {total_doc_metrics}")
            if run_info and run_info['mode'] == MODE_SIMPLE:
                parts.append("→ 该批次为简单模式运行，需用「分析模式」重新运行才能获取结构数据。")
            else:
                parts.append("→ 技术详情已记录，如有疑问请联系开发人员。")
            msg = QLabel("\n".join(parts))
            msg.setWordWrap(True)
            msg.setStyleSheet("line-height: 1.6; padding: 8px;")
            card.add_widget(msg)
            scroll.add(card)

        # Structural deltas
        for delta in deltas:
            scroll.add(ChartRow(
                delta["title"],
                delta["subtitle"],
                delta["slices"],
                details=delta["details"][:12],
            ))

        # 页面级对象对比分析
        page_comparisons = per_page_comparison_rows(self.db, file_result_id)
        for comp in page_comparisons:
            scroll.add(ChartRow(
                comp["title"],
                comp["subtitle"],
                comp["slices"],
                details=comp["details"],
            ))

        # 对象分类分布变化对比
        cat_comparisons = resource_category_comparison_rows(self.db, file_result_id)
        for cc in cat_comparisons:
            scroll.add(ChartRow(
                cc["title"],
                cc["subtitle"],
                cc["slices"],
                details=cc["details"],
            ))

        # Metrics rows
        for row in rows:
            metrics = row["metrics"]
            risk_flags = metrics.get("risk_flags") or []

            # Key metrics grid
            grid_metrics = [
                ("文件大小", human_bytes(metrics["size_bytes"])),
                ("页数", str(metrics["page_count"])),
                ("间接对象", str(metrics["object_count"])),
                ("流对象", str(metrics["stream_count"])),
                ("图片", str(metrics["image_count"])),
                ("字体", str(metrics["font_count"])),
            ]
            scroll.add(MetricsGrid(grid_metrics, cols=3))

            details = [
                f"内容流 / 资源字典 / 注释: {metrics['content_stream_count']} / {metrics['resource_dict_count']} / {metrics['annotation_count']}",
                f"对象流 / xref / trailer: {metrics['objstm_count']} / {metrics['xref_count']} / {metrics['trailer_count']}",
                f"重复流组 / 可疑浪费: {metrics['duplicate_stream_groups']} / {human_bytes(metrics['duplicate_stream_waste_bytes'])}",
                f"流原始字节 / 估算解压字节: {human_bytes(metrics['stream_raw_bytes_total'])} / {human_bytes(metrics['estimated_uncompressed_stream_bytes'])}",
            ]
            if risk_flags:
                flag_text = "风险提示: " + "；".join(risk_flags[:4])
                tag = Tag(flag_text, "warning")
                details.append(flag_text)

            scroll.add(ChartRow(
                row["title"],
                row.get("subtitle", ""),
                row["slices"],
                details=details,
            ))

        scroll.finish()

        # Close button
        btn_row = QHBoxLayout()
        deep_btn = QPushButton(f"{ICONS['chart']} 深度页面对象对比")
        deep_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        deep_btn.clicked.connect(lambda: self._open_deep_comparison(file_result_id))
        btn_row.addWidget(deep_btn)
        btn_row.addStretch()
        close_btn = QPushButton(f"{ICONS['close']} 关闭")
        close_btn.setObjectName("SecondaryButton")
        close_btn.clicked.connect(dialog.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        dialog.exec()


# ──────────────────────────────────────────────
# History Page
# ──────────────────────────────────────────────

class HistoryPage(QWidget):
    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        self._all_files: list[str] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QVBoxLayout()
        header.setSpacing(4)
        title = QLabel("历史记录查询")
        title.setObjectName("Title")
        header.addWidget(title)
        subtitle = QLabel(f"{ICONS['history']} 输入 PDF 文件名查看该文件在所有批次中的体积变化趋势")
        subtitle.setObjectName("Muted")
        header.addWidget(subtitle)
        layout.addLayout(header)

        # Search area
        search_card = Card()
        search_layout = QHBoxLayout()
        search_layout.setContentsMargins(0, 0, 0, 0)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(f"{ICONS['search']} 输入文件名搜索，例如：report.pdf")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.returnPressed.connect(self.render)
        search_layout.addWidget(self.search_input, 1)
        search_btn = QPushButton(f"{ICONS['search']} 搜索")
        search_btn.clicked.connect(self.render)
        search_layout.addWidget(search_btn)
        search_card.add_layout(search_layout)
        layout.addWidget(search_card)

        self.content = ScrollColumn()
        layout.addWidget(self.content, 1)

    def render(self):
        filename = self.search_input.text().strip()
        self.content.clear()
        if not filename:
            self.content.finish()
            return
        rows = self.db.history_for_filename(filename)
        if not rows:
            card = Card()
            card.add_widget(QLabel(f"未找到文件「{filename}」的历史记录。"))
            self.content.add(card)
            self.content.finish()
            return

        # Chart
        slices = [{"label": f"#{r['run_id']}", "value": int(r["pdfcore_size"] or 0)} for r in rows]
        self.content.add(ChartRow(
            filename,
            "PDFCore 历史体积分布（每个扇区代表一次运行的输出大小）",
            slices,
        ))

        # Detail rows
        for r in rows:
            card = Card()
            header_row = QHBoxLayout()
            header_row.setSpacing(8)
            header_row.addWidget(QLabel(f"#{r['run_id']} {r['run_name']}"))
            conclusion = r["conclusion"] or ""
            if conclusion:
                header_row.addWidget(Tag.from_conclusion(conclusion))
            header_row.addStretch()
            card.add_layout(header_row)

            metrics = [
                f"PDFCore: {human_bytes(r['pdfcore_size'])}",
                f"原始: {human_bytes(r['source_size'])}",
            ]
            if r["pdfelement_size"]:
                metrics.append(f"竞品: {human_bytes(r['pdfelement_size'])}")
            metrics.append(r["created_at"])

            meta = QLabel(" · ".join(metrics))
            meta.setObjectName("Muted")
            meta.setWordWrap(True)
            card.add_widget(meta)
            self.content.add(card)

        self.content.finish()


# ──────────────────────────────────────────────
# Settings Page
# ──────────────────────────────────────────────

class SettingsPage(QWidget):
    def __init__(self, app_config: AppYamlConfig, db: Database | None = None,
                 on_data_cleared=None):
        super().__init__()
        self.app_config = app_config
        self.db = db
        self.on_data_cleared = on_data_cleared

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QVBoxLayout()
        header.setSpacing(4)
        title = QLabel("项目配置")
        title.setObjectName("Title")
        header.addWidget(title)
        subtitle = QLabel(f"{ICONS['settings']} 配置文件：{app_config.config_path}")
        subtitle.setObjectName("Muted")
        header.addWidget(subtitle)
        layout.addLayout(header)

        form = Card()
        form_layout = QGridLayout()
        form_layout.setContentsMargins(0, 0, 0, 0)
        form_layout.setVerticalSpacing(12)
        form_layout.setHorizontalSpacing(16)

        self.db_path = QLineEdit(app_config.storage.database_path)
        self.db_path.setPlaceholderText("数据库路径，例如 data/pdfcore_desktop.sqlite")

        self.default_mode = QComboBox()
        self.default_mode.addItem("简单模式", MODE_SIMPLE)
        self.default_mode.addItem("分析模式", MODE_ANALYSIS)
        self.default_mode.setCurrentIndex(1 if app_config.analysis.default_mode == MODE_ANALYSIS else 0)

        self.page_size = QSpinBox()
        self.page_size.setRange(10, 10000)
        self.page_size.setValue(int(app_config.ui.page_size or 120))
        self.page_size.setToolTip("结果页面每次最多展示的文件数量")

        self.max_files = QSpinBox()
        self.max_files.setRange(0, 1000000)
        self.max_files.setSpecialValueText("不限制")
        self.max_files.setValue(int(app_config.analysis.max_files or 0))

        self.include_pdfelement = QCheckBox("包含 PDFelement 竞品路径")
        self.include_pdfelement.setChecked(bool(app_config.analysis.include_pdfelement))

        row = 0
        for label_text, widget in [
            ("数据库路径", self.db_path),
            ("默认运行模式", self.default_mode),
            ("结果页每次展示数量", self.page_size),
            ("默认最大文件数", self.max_files),
        ]:
            lbl = QLabel(label_text)
            lbl.setObjectName("Muted")
            lbl.setStyleSheet("font-weight: 600;")
            form_layout.addWidget(lbl, row, 0)
            form_layout.addWidget(widget, row, 1)
            row += 1

        form_layout.addWidget(self.include_pdfelement, row, 1)
        row += 1

        form.add_layout(form_layout)

        btn = QPushButton(f"{ICONS['save']} 保存到 config/app.yaml")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.save)
        form.add_widget(btn)

        # Danger zone
        danger_sep = QFrame()
        danger_sep.setFrameShape(QFrame.Shape.HLine)
        danger_sep.setStyleSheet("border: none; border-top: 1px solid #fecaca; margin: 8px 0;")
        form.add_widget(danger_sep)

        btn_clear = QPushButton(f"{ICONS['delete']} 清空所有分析数据")
        btn_clear.setObjectName("DangerButton")
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear.clicked.connect(self.clear_all_data)
        form.add_widget(btn_clear)

        layout.addWidget(form)
        layout.addStretch(1)

    def clear_all_data(self):
        if not self.db:
            QMessageBox.warning(self, "无法操作", "数据库未连接，无法执行清空操作。")
            return
        reply = QMessageBox.warning(
            self, "确认清空",
            "确定要删除所有批次和文件结果吗？\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.delete_all_runs()
            if self.on_data_cleared:
                self.on_data_cleared()
            QMessageBox.information(self, "已清空", "所有分析数据已删除。")

    def save(self):
        self.app_config.storage.database_path = self.db_path.text().strip() or "data/pdfcore_desktop.sqlite"
        self.app_config.analysis.default_mode = self.default_mode.currentData()
        self.app_config.analysis.max_files = int(self.max_files.value())
        self.app_config.analysis.include_pdfelement = bool(self.include_pdfelement.isChecked())
        self.app_config.ui.page_size = int(self.page_size.value())
        save_config(self.app_config)
        QMessageBox.information(self, "已保存", "配置已经写入 config/app.yaml。\n重启后数据库路径变更会生效。")


# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────

def _path_row(edit, page):
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(8)
    row.addWidget(edit, 1)
    btn = QPushButton("浏览...")
    btn.setObjectName("SecondaryButton")
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.clicked.connect(lambda: page.pick_dir(edit))
    row.addWidget(btn)
    return box