from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any
import os
import yaml


@dataclass
class StorageConfig:
    database_path: str = "data/pdfcore_desktop.sqlite"


@dataclass
class DefaultsConfig:
    source_dir: str = ""
    pdfcore_dir: str = ""
    pdfelement_dir: str = ""
    run_name: str = "PDFCore 自动化测试"
    run_label: str = ""


@dataclass
class AnalysisConfigFile:
    default_mode: str = "simple"
    max_files: int = 0
    match_strategy: str = "same_relative_path_then_filename"
    include_pdfelement: bool = True


@dataclass
class UIConfig:
    start_page: str = "dashboard"
    compact_chart_size: int = 148
    page_size: int = 120
    show_analysis_details_by_default: bool = False


@dataclass
class AppYamlConfig:
    app: dict[str, Any] = field(default_factory=lambda: {"name": "PDFCore Desktop Compression Lab", "language": "zh_CN"})
    storage: StorageConfig = field(default_factory=StorageConfig)
    defaults: DefaultsConfig = field(default_factory=DefaultsConfig)
    analysis: AnalysisConfigFile = field(default_factory=AnalysisConfigFile)
    ui: UIConfig = field(default_factory=UIConfig)
    config_path: str = ""

    @property
    def project_root(self) -> Path:
        if self.config_path:
            return Path(self.config_path).resolve().parents[1]
        return Path.cwd()

    @property
    def database_path(self) -> Path:
        path = Path(self.storage.database_path)
        return path if path.is_absolute() else self.project_root / path


def default_config_path() -> Path:
    env = os.environ.get("PDFCORE_TOOL_CONFIG", "").strip()
    if env:
        return Path(env)
    return Path.cwd() / "config" / "app.yaml"


def load_config(path: str | Path | None = None) -> AppYamlConfig:
    config_path = Path(path) if path else default_config_path()
    if not config_path.exists():
        config = AppYamlConfig(config_path=str(config_path))
        save_config(config, config_path)
        return config

    with config_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    config = AppYamlConfig(
        app=dict(raw.get("app") or {}),
        storage=StorageConfig(**_section(raw, "storage")),
        defaults=DefaultsConfig(**_section(raw, "defaults")),
        analysis=AnalysisConfigFile(**_section(raw, "analysis")),
        ui=UIConfig(**_section(raw, "ui")),
        config_path=str(config_path),
    )
    if config.analysis.default_mode not in {"simple", "analysis"}:
        config.analysis.default_mode = "simple"
    return config


def save_config(config: AppYamlConfig, path: str | Path | None = None) -> None:
    config_path = Path(path or config.config_path or default_config_path())
    config_path.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(config)
    data.pop("config_path", None)
    with config_path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def _section(raw: dict[str, Any], key: str) -> dict[str, Any]:
    value = raw.get(key) or {}
    return value if isinstance(value, dict) else {}
