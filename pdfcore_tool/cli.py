from __future__ import annotations

import argparse
import json

from .core.database import Database
from .core.analyzer import Analyzer, AnalyzeConfig, MODE_SIMPLE, MODE_ANALYSIS
from .core.config import load_config


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="pdfcore-tool")
    parser.add_argument("--config", default="", help="YAML 配置文件路径，默认 config/app.yaml")
    parser.add_argument("--db", default="", help="覆盖 YAML 中的数据库路径")
    sub = parser.add_subparsers(dest="command", required=True)

    analyze = sub.add_parser("analyze")
    analyze.add_argument("--source", default="", help="源 PDF 目录；不填则读取 YAML defaults.source_dir")
    analyze.add_argument("--pdfcore", default="", help="PDFCore 输出目录；不填则读取 YAML defaults.pdfcore_dir")
    analyze.add_argument("--pdfelement", default="", help="PDFelement 输出目录；不填则读取 YAML defaults.pdfelement_dir")
    analyze.add_argument("--name", default="", help="批次名称")
    analyze.add_argument("--label", default="", help="实验标签")
    analyze.add_argument("--mode", choices=[MODE_SIMPLE, MODE_ANALYSIS], default="", help="simple 或 analysis；不填则读取 YAML analysis.default_mode")
    analyze.add_argument("--max-files", type=int, default=-1, help="最大文件数；-1 表示读取 YAML，0 表示不限制")
    analyze.add_argument("--notes", default="")

    summary = sub.add_parser("summary")
    summary.add_argument("--run-id", type=int, default=0)
    summary.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    config = load_config(args.config or None)
    db_path = args.db or str(config.database_path)
    db = Database(db_path)

    try:
        if args.command == "analyze":
            source = args.source or config.defaults.source_dir
            pdfcore = args.pdfcore or config.defaults.pdfcore_dir
            pdfelement = args.pdfelement if args.pdfelement else config.defaults.pdfelement_dir
            mode = args.mode or config.analysis.default_mode
            max_files = config.analysis.max_files if args.max_files < 0 else args.max_files
            name = args.name or config.defaults.run_name or "PDFCore 自动化测试"
            label = args.label or config.defaults.run_label
            if not source or not pdfcore:
                raise SystemExit("缺少 source/pdfcore 目录。请通过命令行参数传入，或写入 config/app.yaml。")
            analyze_config = AnalyzeConfig(
                source_dir=source,
                pdfcore_dir=pdfcore,
                pdfelement_dir=pdfelement,
                name=name,
                label=label,
                mode=mode,
                notes=args.notes,
                max_files=max_files,
            )
            run_id = Analyzer(db).analyze(analyze_config, progress=lambda name, i, total: print(f"[{i}/{total}] {name}"))
            print(f"run_id={run_id}")
            return 0

        if args.command == "summary":
            run_id = args.run_id or db.latest_run_id()
            if not run_id:
                print("No runs")
                return 1
            data = Analyzer(db).run_summary(run_id)
            print(json.dumps(data, ensure_ascii=False, indent=2) if args.json else data)
            return 0
    finally:
        db.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
