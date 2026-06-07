from __future__ import annotations

from pathlib import Path
import py_compile
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def make_pdf(path: Path, pages: int = 1, payload: bytes = b"", with_extra: bool = True):
    objects = []
    for i in range(1, pages + 1):
        objects.append(f"{i} 0 obj << /Type /Page /Resources << /Font << /F1 50 0 R >> /XObject << /Im1 99 0 R >> >> /Contents {i+10} 0 R >> endobj\n".encode())
        stream = b"q 1 0 0 1 0 0 cm /Im1 Do Q\n" + payload
        objects.append(f"{i+10} 0 obj << /Length {len(stream)} /Filter /FlateDecode >> stream\n".encode() + stream + b"\nendstream endobj\n")
    objects.append(b"50 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n")
    objects.append(b"99 0 obj << /Type /XObject /Subtype /Image /Width 1 /Height 1 /Filter /DCTDecode /Length 3 >> stream\nabc\nendstream endobj\n")
    if with_extra:
        objects.append(b"100 0 obj << /Type /Metadata /Subtype /XML /Length 20 >> stream\n<xml>demo</xml>\nendstream endobj\n")
    path.write_bytes(b"%PDF-1.7\n" + b"".join(objects) + b"xref\ntrailer << /Root 1 0 R >>\n%%EOF\n")


def run_cmd(args: list[str], cwd: Path = ROOT) -> str:
    return subprocess.check_output(args, cwd=cwd, text=True, stderr=subprocess.STDOUT)


def posix_text(path: Path) -> str:
    return str(path).replace("\\", "/")


def main() -> int:
    for py in (ROOT / "pdfcore_tool").rglob("*.py"):
        py_compile.compile(str(py), doraise=True)

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        src, core, elem = base / "src", base / "core", base / "elem"
        for d in (src, core, elem):
            d.mkdir()

        make_pdf(src / "a.pdf", pages=2, payload=b"A" * 2000)
        make_pdf(core / "a.pdf", pages=2, payload=b"A" * 900)
        make_pdf(elem / "a.pdf", pages=2, payload=b"A" * 1200)
        make_pdf(src / "b.pdf", pages=1, payload=b"B" * 1400)
        make_pdf(core / "b.pdf", pages=1, payload=b"B" * 1600)
        make_pdf(elem / "b.pdf", pages=1, payload=b"B" * 1100)

        config = base / "app.yaml"
        db_path = base / "verify.sqlite"
        config.write_text(f"""
app:
  name: verify
storage:
  database_path: {posix_text(db_path)}
defaults:
  source_dir: {posix_text(src)}
  pdfcore_dir: {posix_text(core)}
  pdfelement_dir: {posix_text(elem)}
  run_name: verify
  run_label: test
analysis:
  default_mode: analysis
  max_files: 0
  include_pdfelement: true
ui:
  start_page: dashboard
  compact_chart_size: 148
  page_size: 120
  show_analysis_details_by_default: true
""", encoding="utf-8")

        out1 = run_cmd([sys.executable, "-m", "pdfcore_tool.cli", "--config", str(config), "analyze", "--mode", "simple"])
        assert "run_id=" in out1, out1

        out2 = run_cmd([sys.executable, "-m", "pdfcore_tool.cli", "--config", str(config), "analyze", "--mode", "analysis"])
        assert "run_id=" in out2, out2

        summary = run_cmd([sys.executable, "-m", "pdfcore_tool.cli", "--config", str(config), "summary", "--json"])
        assert '"file_count": 2' in summary, summary
        assert '"pdfcore_total"' in summary, summary

        con = sqlite3.connect(str(db_path))
        con.row_factory = sqlite3.Row
        metrics = con.execute("SELECT * FROM document_metrics").fetchall()
        assert metrics, "analysis mode did not write document_metrics"
        assert any(int(m["object_count"] or 0) > 0 for m in metrics), "object_count missing"
        assert any(int(m["stream_count"] or 0) > 0 for m in metrics), "stream_count missing"
        assert any((m["object_categories_json"] or "{}") != "{}" for m in metrics), "object categories missing"
        assert any((m["filters_json"] or "{}") != "{}" for m in metrics), "filters missing"
        columns = {row["name"] for row in con.execute("PRAGMA table_info(document_metrics)").fetchall()}
        for required in ["duplicate_stream_waste_bytes", "object_categories_json", "filters_json", "risk_flags_json"]:
            assert required in columns, f"missing migrated column {required}"
        con.close()

    print("[SUCCESS] Structural metrics verification passed: YAML config, simple mode, analysis mode, schema migration, object/filter metrics.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
