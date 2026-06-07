# PDFCore 压缩效果对比工作台（PySide6）

这是一个完全桌面化、现代化的 PDFCore 自动化测试工具。  
项目不再使用 Django Web、HTTP 通信、浏览器前端、CSV 或静态图片。

核心目标：

- **简单模式**：只基于文件大小，快速判断 PDFCore 压缩效果、竞品差距、历史退步/进步。
- **分析模式**：在简单模式基础上，额外提取 PDF 结构估算指标，用于定位为什么变大/变小。
- **SQLite 数据库**：所有测试结果、历史记录、结构指标都落库。
- **YAML 配置**：路径、数据库、默认运行模式、UI 参数统一写入 `config/app.yaml`。
- **PySide6 原生 UI**：不走 Web，不走 HTTP，图表用 QPainter 原生绘制。

## 安装

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 配置

主配置文件：

```text
config/app.yaml
```

示例：

```yaml
storage:
  database_path: data/pdfcore_desktop.sqlite

defaults:
  source_dir: D:/pdfs/source
  pdfcore_dir: D:/pdfs/pdfcore
  pdfelement_dir: D:/pdfs/pdfelement
  run_name: PDFCore nightly
  run_label: v1.0.0

analysis:
  default_mode: simple
  max_files: 0
```

模式：

```yaml
analysis:
  default_mode: simple
```

可选值：

- `simple`：只做文件大小、压缩率、竞品、历史记录对比。
- `analysis`：额外提取 PDF 结构估算指标，包括页、对象、流、图片、字体、XObject 等轻量指标。

## 启动桌面端

```bash
python run_desktop.py
```

桌面端支持：

- 新建测试批次
- 选择源 PDF、PDFCore 输出、PDFelement 输出目录
- 选择简单模式 / 分析模式
- 保存默认配置到 YAML
- 查看批次结果
- 搜索文件
- 查看历史记录
- 放大交互式环图
- 分析模式下查看结构估算详情

## 命令行自动化

读取 `config/app.yaml`：

```bash
python -m pdfcore_tool.cli analyze
```

覆盖模式：

```bash
python -m pdfcore_tool.cli analyze --mode analysis
```

指定配置文件：

```bash
python -m pdfcore_tool.cli --config config/app.yaml analyze
```

直接传目录：

```bash
python -m pdfcore_tool.cli analyze ^
  --source D:\pdfs\source ^
  --pdfcore D:\pdfs\pdfcore ^
  --pdfelement D:\pdfs\pdfelement ^
  --mode simple ^
  --name "PDFCore nightly"
```

查看摘要：

```bash
python -m pdfcore_tool.cli summary --json
```

## 验证

```bash
python scripts/verify_project.py
```

验证内容：

- Python 文件可编译
- YAML 配置可加载
- 简单模式可运行
- 分析模式可运行
- SQLite 持久化正常
- CLI 摘要输出正常

## 项目结构

```text
pdfcore_tool/
  core/
    config.py        YAML 配置加载/保存
    database.py      SQLite schema + repository
    analyzer.py      简单模式/分析模式执行
    pdf_metrics.py   轻量 PDF 结构指标提取
    reporting.py     UI 图表数据转换
  ui/
    widgets.py       原生环图、卡片、滚动列表
    pages.py         总览、新建测试、批次结果、历史记录、配置页
    theme.py         全局样式
  app.py             PySide6 主窗口
  cli.py             自动化命令行入口
config/
  app.yaml           项目配置
```

## 后续扩展

如果 PDFCore 后续能输出更深入的结构诊断数据，可以直接替换或扩展：

```text
pdfcore_tool/core/pdf_metrics.py
```

UI、SQLite、CLI 不需要推倒重写。
