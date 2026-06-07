# 架构说明

## 总体原则

这个项目现在是本地桌面测试工具，不再是 Web 平台。

```text
PySide6 UI
   ↓ 直接读取
SQLite 数据库
   ↑ 写入
Analyzer / CLI
   ↑ 扫描
源 PDF / PDFCore 输出 / PDFelement 输出
```

## 模式

### 简单模式：simple

只计算：

- 原始 PDF 大小
- PDFCore 输出大小
- PDFelement 输出大小
- PDFCore 相对原始文件节省字节数
- PDFCore 压缩率
- PDFCore 相对 PDFelement 差值
- PDFCore 相对历史最佳差值
- PDFCore 相对上一次差值

适合自动化回归和 CI。

### 分析模式：analysis

在简单模式基础上，额外写入 `document_metrics`：

- 页数
- 间接对象数量
- stream 数量
- image/font/XObject/metadata 标记数量
- 内容流标记数量
- 结构分类估算体积

适合人工定位问题。

## 配置

所有项目级配置写入：

```text
config/app.yaml
```

CLI 与桌面端统一读取该文件。

## 为什么使用 YAML

- 路径、模式、数据库位置、UI 默认值都可版本化。
- 自动化环境可以直接替换配置文件。
- 桌面端“保存默认配置”会直接写回 YAML。
- CLI 可以通过 `--config` 指定不同配置。

## 数据库

SQLite 表：

- `runs`
- `file_results`
- `document_metrics`
- `events`

数据库路径由 YAML 指定：

```yaml
storage:
  database_path: data/pdfcore_desktop.sqlite
```

## UI

UI 设计原则：

- 不使用 WebView。
- 不使用 HTTP。
- 不使用静态图。
- 图表由 QPainter 原生绘制。
- 结果列表保持紧凑，一行一个文件。
- 点击“放大”查看完整图。
- 分析模式点击“详情”查看三方结构估算。
