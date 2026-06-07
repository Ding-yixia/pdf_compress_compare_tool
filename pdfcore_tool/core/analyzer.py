from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from .database import Database
from .pdf_metrics import extract_pdf_metrics
from .utils import file_size, percent

ProgressCallback = Callable[[str, int, int], None]

MODE_SIMPLE = "simple"
MODE_ANALYSIS = "analysis"

@dataclass
class AnalyzeConfig:
    source_dir: str
    pdfcore_dir: str
    pdfelement_dir: str = ""
    name: str = "PDFCore 自动化测试"
    label: str = ""
    mode: str = MODE_SIMPLE
    notes: str = ""
    max_files: int = 0

    @property
    def normalized_mode(self) -> str:
        return self.mode if self.mode in {MODE_SIMPLE, MODE_ANALYSIS} else MODE_SIMPLE


class Analyzer:
    def __init__(self, db: Database):
        self.db = db
        self._abort = False

    def abort(self):
        """请求中止正在运行的分析。"""
        self._abort = True

    def analyze(self, config: AnalyzeConfig, progress: ProgressCallback | None = None) -> int:
        source_dir = Path(config.source_dir)
        pdfcore_dir = Path(config.pdfcore_dir)
        pdfelement_dir = Path(config.pdfelement_dir) if config.pdfelement_dir else None
        mode = config.normalized_mode
        run_id = self.db.create_run(config.name, config.label, mode, str(source_dir), str(pdfcore_dir), str(pdfelement_dir or ""), config.notes)
        try:
            sources = sorted(source_dir.rglob("*.pdf"))
            if config.max_files and config.max_files > 0:
                sources = sources[:config.max_files]
            total = len(sources)
            self.db.add_event(run_id, f"发现 {total} 个源 PDF 文件。模式：{mode}")
            for i, source in enumerate(sources, start=1):
                if self._abort:
                    self.db.add_event(run_id, "用户中止分析", "warning")
                    self.db.finish_run(run_id, "aborted")
                    return run_id
                if progress:
                    progress(source.name, i, total)
                rel = source.relative_to(source_dir)
                core = _find(pdfcore_dir, rel, source.name)
                elem = _find(pdfelement_dir, rel, source.name) if pdfelement_dir else None
                self._one(run_id, source, core, elem, mode, rel_path=str(rel))
            self.db.finish_run(run_id, "completed" if total else "empty")
            return run_id
        except Exception as exc:
            self.db.add_event(run_id, f"分析失败：{exc}", "error")
            self.db.finish_run(run_id, "failed")
            raise

    def _one(self, run_id: int, source: Path, core: Path | None, elem: Path | None, mode: str, rel_path: str = ""):
        source_size = file_size(source)
        core_size = file_size(core)
        elem_size = file_size(elem)
        saved = source_size - core_size if source_size and core_size else 0
        comp_delta = core_size - elem_size if core_size and elem_size else 0
        hist = self.db.historical_pdfcore_sizes(source.name, before_run_id=run_id)
        best = min(hist) if hist else 0
        latest = hist[-1] if hist else 0
        conclusion = _conclusion(source_size, core_size, elem_size, best, latest)
        # 使用相对路径作为 filename，确保同一批次内文件名唯一（不同子目录的同名文件不会冲突）
        store_name = rel_path or source.name
        fid = self.db.insert_file_result(run_id, {
            "filename": store_name,
            "source_path": str(source), "pdfcore_path": str(core or ""), "pdfelement_path": str(elem or ""),
            "source_size": source_size, "pdfcore_size": core_size, "pdfelement_size": elem_size,
            "pdfcore_saved_bytes": saved, "pdfcore_compression_rate": percent(saved, source_size),
            "pdfcore_vs_pdfelement_bytes": comp_delta, "pdfcore_vs_pdfelement_rate": percent(comp_delta, elem_size),
            "history_best_size": best, "history_latest_size": latest,
            "history_best_delta": core_size - best if best and core_size else 0,
            "history_latest_delta": core_size - latest if latest and core_size else 0,
            "status": "ok" if core_size else "missing_pdfcore",
            "conclusion": conclusion,
        })
        if mode == MODE_ANALYSIS:
            self.db.insert_document_metrics(fid, "原始PDF", extract_pdf_metrics(source))
            if core:
                self.db.insert_document_metrics(fid, "PDFCore", extract_pdf_metrics(core))
            if elem:
                self.db.insert_document_metrics(fid, "PDFelement", extract_pdf_metrics(elem))

    def run_summary(self, run_id: int) -> dict:
        rows = self.db.file_results(run_id)
        src = sum(int(r["source_size"] or 0) for r in rows)
        core = sum(int(r["pdfcore_size"] or 0) for r in rows)
        elem = sum(int(r["pdfelement_size"] or 0) for r in rows)
        return {
            "run_id": run_id,
            "file_count": len(rows),
            "source_total": src,
            "pdfcore_total": core,
            "pdfelement_total": elem,
            "saved_total": src-core,
            "compression_rate": percent(src-core, src),
            "competitor_delta": core-elem if elem else 0,
            "competitor_rate": percent(core-elem, elem) if elem else 0,
        }

def _find(base: Path | None, rel: Path, name: str):
    if not base:
        return None
    p = base / rel
    if p.exists():
        return p
    found = list(base.rglob(name))
    return found[0] if found else None

def _conclusion(src: int, core: int, elem: int, best: int, latest: int) -> str:
    if not core:
        return "缺少 PDFCore 输出"
    parts = []
    if src:
        parts.append("压缩有效" if core < src else "压缩后变大" if core > src else "与原文件持平")
    if elem:
        parts.append("优于竞品" if core < elem else "落后竞品" if core > elem else "与竞品持平")
    if best:
        parts.append("历史最佳" if core < best else "历史记录更好" if core > best else "追平历史最佳")
    if latest:
        parts.append("较上次进步" if core < latest else "较上次倒退" if core > latest else "较上次持平")
    return " / ".join(parts)
