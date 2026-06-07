from __future__ import annotations
from pathlib import Path
import sqlite3
from typing import Any
from .utils import utc_now_text, json_dumps

DOCUMENT_METRIC_EXTRA_COLUMNS = {
    "resource_dict_count": "INTEGER NOT NULL DEFAULT 0",
    "page_tree_count": "INTEGER NOT NULL DEFAULT 0",
    "catalog_count": "INTEGER NOT NULL DEFAULT 0",
    "outline_count": "INTEGER NOT NULL DEFAULT 0",
    "annotation_count": "INTEGER NOT NULL DEFAULT 0",
    "form_xobject_count": "INTEGER NOT NULL DEFAULT 0",
    "image_xobject_count": "INTEGER NOT NULL DEFAULT 0",
    "font_descriptor_count": "INTEGER NOT NULL DEFAULT 0",
    "embedded_file_count": "INTEGER NOT NULL DEFAULT 0",
    "xref_count": "INTEGER NOT NULL DEFAULT 0",
    "trailer_count": "INTEGER NOT NULL DEFAULT 0",
    "objstm_count": "INTEGER NOT NULL DEFAULT 0",
    "is_linearized": "INTEGER NOT NULL DEFAULT 0",
    "is_encrypted": "INTEGER NOT NULL DEFAULT 0",
    "stream_raw_bytes_total": "INTEGER NOT NULL DEFAULT 0",
    "declared_stream_length_total": "INTEGER NOT NULL DEFAULT 0",
    "estimated_uncompressed_stream_bytes": "INTEGER NOT NULL DEFAULT 0",
    "duplicate_stream_groups": "INTEGER NOT NULL DEFAULT 0",
    "duplicate_stream_waste_bytes": "INTEGER NOT NULL DEFAULT 0",
    "filters_json": "TEXT NOT NULL DEFAULT '{}'",
    "object_categories_json": "TEXT NOT NULL DEFAULT '{}'",
    "risk_flags_json": "TEXT NOT NULL DEFAULT '[]'",
    "per_page_metrics_json": "TEXT NOT NULL DEFAULT '[]'",
}

class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.initialize()

    def close(self):
        self.conn.close()

    def initialize(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS runs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            mode TEXT NOT NULL DEFAULT '三方综合对比',
            status TEXT NOT NULL DEFAULT 'created',
            source_dir TEXT NOT NULL DEFAULT '',
            pdfcore_dir TEXT NOT NULL DEFAULT '',
            pdfelement_dir TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            finished_at TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS file_results(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
            filename TEXT NOT NULL,
            source_path TEXT NOT NULL DEFAULT '',
            pdfcore_path TEXT NOT NULL DEFAULT '',
            pdfelement_path TEXT NOT NULL DEFAULT '',
            source_size INTEGER NOT NULL DEFAULT 0,
            pdfcore_size INTEGER NOT NULL DEFAULT 0,
            pdfelement_size INTEGER NOT NULL DEFAULT 0,
            pdfcore_saved_bytes INTEGER NOT NULL DEFAULT 0,
            pdfcore_compression_rate REAL NOT NULL DEFAULT 0,
            pdfcore_vs_pdfelement_bytes INTEGER NOT NULL DEFAULT 0,
            pdfcore_vs_pdfelement_rate REAL NOT NULL DEFAULT 0,
            history_best_size INTEGER NOT NULL DEFAULT 0,
            history_latest_size INTEGER NOT NULL DEFAULT 0,
            history_best_delta INTEGER NOT NULL DEFAULT 0,
            history_latest_delta INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'ok',
            conclusion TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(run_id, filename)
        );
        CREATE INDEX IF NOT EXISTS idx_file_results_run ON file_results(run_id);
        CREATE INDEX IF NOT EXISTS idx_file_results_filename ON file_results(filename);
        CREATE TABLE IF NOT EXISTS document_metrics(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_result_id INTEGER NOT NULL REFERENCES file_results(id) ON DELETE CASCADE,
            role TEXT NOT NULL,
            path TEXT NOT NULL,
            size_bytes INTEGER NOT NULL DEFAULT 0,
            sha256 TEXT NOT NULL DEFAULT '',
            page_count INTEGER NOT NULL DEFAULT 0,
            object_count INTEGER NOT NULL DEFAULT 0,
            stream_count INTEGER NOT NULL DEFAULT 0,
            image_count INTEGER NOT NULL DEFAULT 0,
            font_count INTEGER NOT NULL DEFAULT 0,
            xobject_count INTEGER NOT NULL DEFAULT 0,
            metadata_count INTEGER NOT NULL DEFAULT 0,
            content_stream_count INTEGER NOT NULL DEFAULT 0,
            estimated_categories_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            UNIQUE(file_result_id, role)
        );
        CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER REFERENCES runs(id) ON DELETE CASCADE,
            level TEXT NOT NULL DEFAULT 'info',
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
        self._migrate_document_metrics()
        self.conn.commit()

    def _migrate_document_metrics(self):
        existing = {row["name"] for row in self.conn.execute("PRAGMA table_info(document_metrics)").fetchall()}
        for name, decl in DOCUMENT_METRIC_EXTRA_COLUMNS.items():
            if name not in existing:
                self.conn.execute(f"ALTER TABLE document_metrics ADD COLUMN {name} {decl}")

    def create_run(self, name, label="", mode="三方综合对比", source_dir="", pdfcore_dir="", pdfelement_dir="", notes="") -> int:
        cur = self.conn.execute(
            "INSERT INTO runs(name,label,mode,status,source_dir,pdfcore_dir,pdfelement_dir,notes,created_at) VALUES(?,?,?,'running',?,?,?,?,?)",
            (name, label, mode, source_dir, pdfcore_dir, pdfelement_dir, notes, utc_now_text()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def finish_run(self, run_id: int, status="completed"):
        self.conn.execute("UPDATE runs SET status=?, finished_at=? WHERE id=?", (status, utc_now_text(), run_id))
        self.conn.commit()

    def add_event(self, run_id, message, level="info"):
        self.conn.execute("INSERT INTO events(run_id,level,message,created_at) VALUES(?,?,?,?)", (run_id, level, message, utc_now_text()))
        self.conn.commit()

    def insert_file_result(self, run_id: int, row: dict[str, Any]) -> int:
        row = {**row, "run_id": run_id, "created_at": utc_now_text()}
        keys = [
            "run_id","filename","source_path","pdfcore_path","pdfelement_path","source_size","pdfcore_size","pdfelement_size",
            "pdfcore_saved_bytes","pdfcore_compression_rate","pdfcore_vs_pdfelement_bytes","pdfcore_vs_pdfelement_rate",
            "history_best_size","history_latest_size","history_best_delta","history_latest_delta","status","conclusion","created_at"
        ]
        vals = [row.get(k, "") for k in keys]
        # 使用 UPSERT 替代 INSERT OR REPLACE，避免 CASCADE 级联删除关联的 document_metrics
        # 当 (run_id, filename) 冲突时，更新现有行而不是删除重建
        placeholders = ",".join("?" for _ in keys)
        update_set = ",".join(f"{k}=excluded.{k}" for k in keys)
        sql = f"""INSERT INTO file_results({','.join(keys)}) VALUES({placeholders})
                  ON CONFLICT(run_id, filename) DO UPDATE SET {update_set}"""
        cur = self.conn.execute(sql, vals)
        self.conn.commit()
        # 获取实际行 ID：冲突时返回原有行的 rowid，无冲突时返回新插入行的 rowid
        row_id = int(cur.lastrowid)
        if row_id == 0:
            # fallback: 查询刚写入的行
            existing = self.conn.execute(
                "SELECT id FROM file_results WHERE run_id=? AND filename=?",
                (run_id, row.get("filename", "")),
            ).fetchone()
            if existing:
                row_id = int(existing["id"])
        return row_id

    def insert_document_metrics(self, file_result_id: int, role: str, metrics: dict[str, Any]):
        metrics = dict(metrics)
        metrics["file_result_id"] = file_result_id
        metrics["role"] = role
        metrics["created_at"] = utc_now_text()
        metrics["estimated_categories_json"] = json_dumps(metrics.get("estimated_categories", {}))
        metrics["filters_json"] = json_dumps(metrics.get("filters", {}))
        metrics["object_categories_json"] = json_dumps(metrics.get("object_categories", {}))
        metrics["risk_flags_json"] = json_dumps(metrics.get("risk_flags", []))
        metrics["per_page_metrics_json"] = json_dumps(metrics.get("per_page_metrics", []))

        keys = [
            "file_result_id","role","path","size_bytes","sha256","page_count","object_count","stream_count","image_count",
            "font_count","xobject_count","metadata_count","content_stream_count","estimated_categories_json",
            "resource_dict_count","page_tree_count","catalog_count","outline_count","annotation_count","form_xobject_count",
            "image_xobject_count","font_descriptor_count","embedded_file_count","xref_count","trailer_count","objstm_count",
            "is_linearized","is_encrypted","stream_raw_bytes_total","declared_stream_length_total",
            "estimated_uncompressed_stream_bytes","duplicate_stream_groups","duplicate_stream_waste_bytes",
            "filters_json","object_categories_json","risk_flags_json","per_page_metrics_json","created_at"
        ]
        int_keys = {
            "size_bytes","page_count","object_count","stream_count","image_count","font_count","xobject_count","metadata_count",
            "content_stream_count","resource_dict_count","page_tree_count","catalog_count","outline_count","annotation_count",
            "form_xobject_count","image_xobject_count","font_descriptor_count","embedded_file_count","xref_count","trailer_count",
            "objstm_count","is_linearized","is_encrypted","stream_raw_bytes_total","declared_stream_length_total",
            "estimated_uncompressed_stream_bytes","duplicate_stream_groups","duplicate_stream_waste_bytes"
        }
        self.conn.execute(
            f"INSERT OR REPLACE INTO document_metrics({','.join(keys)}) VALUES({','.join('?' for _ in keys)})",
            [metrics.get(k, 0 if k in int_keys else "") for k in keys],
        )
        self.conn.commit()

    def runs(self):
        return list(self.conn.execute("SELECT * FROM runs ORDER BY id DESC"))

    def run(self, run_id):
        return self.conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()

    def latest_run_id(self):
        row = self.conn.execute("SELECT id FROM runs ORDER BY id DESC LIMIT 1").fetchone()
        return int(row["id"]) if row else None

    def file_results(self, run_id: int, limit: int = 5000):
        return list(self.conn.execute("SELECT * FROM file_results WHERE run_id=? ORDER BY filename LIMIT ?", (run_id, limit)))

    def metrics_for_file(self, file_result_id: int):
        return list(self.conn.execute("SELECT * FROM document_metrics WHERE file_result_id=? ORDER BY role", (file_result_id,)))

    def history_for_filename(self, filename: str):
        """支持精确匹配和 LIKE 模糊匹配（兼容新旧两种 filename 存储方式）。"""
        rows = self.conn.execute("""
            SELECT fr.*, r.name AS run_name, r.label AS run_label, r.created_at AS run_created_at
            FROM file_results fr JOIN runs r ON r.id=fr.run_id
            WHERE fr.filename=? OR fr.filename LIKE ? ORDER BY r.created_at, fr.id
        """, (filename, f"%/{filename}")).fetchall()
        if rows:
            return list(rows)
        # fallback: 如果没找到，尝试 LIKE 模糊搜索
        rows = self.conn.execute("""
            SELECT fr.*, r.name AS run_name, r.label AS run_label, r.created_at AS run_created_at
            FROM file_results fr JOIN runs r ON r.id=fr.run_id
            WHERE fr.filename LIKE ? ORDER BY r.created_at, fr.id
        """, (f"%{filename}%",)).fetchall()
        return list(rows)

    def historical_pdfcore_sizes(self, filename: str, before_run_id: int | None = None):
        params = [filename, f"%/{filename}"]
        where = "(filename=? OR filename LIKE ?) AND pdfcore_size>0"
        if before_run_id is not None:
            where += " AND run_id<>?"
            params.append(before_run_id)
        return [int(r["pdfcore_size"]) for r in self.conn.execute(f"SELECT pdfcore_size FROM file_results WHERE {where} ORDER BY id", params)]

    def file_count_for_run(self, run_id: int) -> int:
        row = self.conn.execute("SELECT COUNT(*) n FROM file_results WHERE run_id=?", (run_id,)).fetchone()
        return int(row["n"]) if row else 0

    def delete_run(self, run_id: int):
        """删除指定批次及其关联的所有数据（CASCADE 会自动删除 file_results 和 document_metrics）。"""
        self.conn.execute("DELETE FROM events WHERE run_id=?", (run_id,))
        self.conn.execute("DELETE FROM runs WHERE id=?", (run_id,))
        self.conn.commit()

    def delete_all_runs(self):
        """清空所有数据。"""
        self.conn.execute("DELETE FROM events")
        self.conn.execute("DELETE FROM document_metrics")
        self.conn.execute("DELETE FROM file_results")
        self.conn.execute("DELETE FROM runs")
        self.conn.commit()

    def dashboard_summary(self):
        return {
            "run_count": self.conn.execute("SELECT COUNT(*) n FROM runs").fetchone()["n"],
            "file_count": self.conn.execute("SELECT COUNT(*) n FROM file_results").fetchone()["n"],
            "latest": self.conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone(),
        }
