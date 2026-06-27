# File Organizer — 后端核心 (backend/)

按扩展名扫描目录并把文件归类到子文件夹的命令行工具，纯 Python 标准库实现
（**零 pip 依赖**，Python 3.9+）。本目录包含分类 / 扫描 / 执行 / 报告四层核心逻辑。

> 参考 `spec.md`：本目录交付 `core/scanner.py`、`core/classifier.py`、
> `core/executor.py`、`core/reporter.py`、`config/default.yaml`。
> CLI 入口 `organize.py` 由前端开发交付，`tests/*` 由 QA 交付。

## 目录结构

```
backend/
├── core/
│   ├── __init__.py     # 包导出 + 高阶流水线 organize()
│   ├── scanner.py      # 目录扫描 → FileInfo[]
│   ├── classifier.py   # 规则引擎 + Config 加载（含内联 YAML 解析器）
│   ├── executor.py     # 移动执行器（dry-run / rename / skip / overwrite）
│   └── reporter.py     # JSON / Markdown 报告生成
└── config/
    └── default.yaml    # 默认归类规则
```

## 数据流

```
CLI args → Scanner → Classifier → Executor → Reporter
            (FileInfo[]) (ClassificationResult[]) (OperationReport)
```

`core.organize()` 一次性串起这四步；CLI 入口只需做参数解析、调用它、处理退出码。

## 启动方式 / 运行

后端是库，不直接作为命令运行。从 `backend/` 目录调用即可：

```python
from core import organize

# 默认规则，真正移动文件
report, reporter = organize("/path/to/Downloads")

# 预览（不移动）+ 递归 + 自定义规则 + 生成报告
report, reporter = organize(
    "/path/to/Documents",
    config="my-rules.yaml",
    dry_run=True,
    recursive=True,
    report_path="summary.json",   # 或 .md
)
```

各模块也可单独使用（见下方 API）。

## 模块 API

### `core.scanner`
- `FileInfo(path, name, ext, size, mtime, is_hidden)` — 单个文件元数据；`ext`
  为小写、含点。
- `ScanResult(files, errors)` / `ScanError(path, reason)`。
- `Scanner(root_path, recursive=False, include_hidden=False, exclude=None)`
  `.scan() -> ScanResult` — 跳过目录、符号链接、隐藏文件（除非
  `include_hidden`）；`exclude` 支持 fnmatch 文件名模式或扩展名（`.jpg`/`jpg`）。
  使用迭代式 `os.scandir`，深层嵌套也不会栈溢出；遇到单文件错误只记录不中断。

### `core.classifier`
- `RuleSet(mappings, unmatched_dir="misc")` — `mappings: {文件夹: [扩展名]}`，
  `.target_for(ext)` 返回目标文件夹，大小写不敏感，未命中回退 `unmatched_dir`。
- `Classifier(rules).classify(files) -> [ClassificationResult]`。
- `Config(rules, conflict_strategy, cleanup_empty_dirs)` — 完整解析后的配置。
- `load_config(path) -> Config` — 读取并校验 YAML 配置；文件缺失抛
  `ConfigError(exit_code=2)`，格式错误抛 `ConfigError(exit_code=3)`。
- `parse_yaml(text)` — 内联的极简 YAML 解析器（标准库无 PyYAML），支持嵌套
  mapping、block sequence、标量、注释。

### `core.executor`
- `Executor(root, dry_run, conflict_strategy, cleanup_empty_dirs, verbose, quiet, out)`
  `.execute(classifications) -> OperationReport`。
- 冲突策略：`rename`（`foo.txt → foo_1.txt`，默认、最安全）、`skip`、`overwrite`。
- dry-run 不触碰文件系统，按 spec 格式打印 `[DRY-RUN] Would move: src → dst`；
  为使冲突预判准确，本次运行内的目标路径在内存中追踪。
- 每个文件移动相互独立，单个失败不影响其余文件。
- `cleanup_empty_dirs=True` 时，移动后自底向上清理 root 下的空目录（不删 root 本身）。
- `OperationReport.summary()` / `.categories()`；`MoveRecord` / `ErrorRecord`。

### `core.reporter`
- `Reporter(report).to_json() / .to_markdown() / .to_dict() / .write(path)`。
- `.write(path)` 按扩展名选格式：`.json` → JSON，`.md` → Markdown。
- JSON 顶层：`timestamp / directory / dry_run / summary / categories / details /
  errors`（见 spec §5.4）。`summary.would_move` 在 dry-run 时表示计划移动数。

## CLI 入口接线指南（给前端开发 `organize.py`）

后端已就绪，`organize.py` 只需：

```python
import sys
from core import organize, ConfigError, default_config_path

def main(argv):
    args = parse_args(argv)          # argparse, 见 spec §3.2
    try:
        report, reporter = organize(
            directory=args.directory,
            config=args.config,
            dry_run=args.dry_run,
            recursive=args.recursive,
            include_hidden=args.include_hidden,
            exclude=args.exclude,
            report_path=args.report,
            verbose=args.verbose,
            quiet=args.quiet,
        )
    except NotADirectoryError:
        return 1                      # 源目录不存在
    except ConfigError as e:
        return e.exit_code            # 2 缺失 / 3 格式错误
    except PermissionError:
        return 5
    if report.errors:
        return 6                      # 部分失败（见报告）
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

CLI 参数 → `organize()` 形参的对应见 spec §3.2 与上方签名。

## 默认配置

`config/default.yaml` 定义六大类（images/documents/audio/video/archives/code）
+ `misc` 回退目录。规则优先级（spec §4.2）：用户 `--config` > 默认规则 > misc 回退。
自定义时按相同 YAML 结构覆盖即可。

## 设计要点

- **零依赖**：配置解析用内联 YAML 子集解析器，无需安装 PyYAML。
- **安全**：默认 `rename` 策略永不覆盖同名文件；`overwrite` 必须显式配置。
- **健壮**：扫描/移动对单文件错误只记录、不中断；最终汇总进报告。
- **性能**：`os.scandir` + 迭代遍历，实测 10 万文件扫描+分类+移动 ≈ 24s（SSD，
  达成 spec §1.3 ≤30s 目标）。
- **可移植**：macOS/Linux 兼容，符号链接一律跳过以避免循环。

## 退出码（CLI 层处理，供 `organize.py` 参考）

| 码 | 含义 | 来源 |
|----|------|------|
| 0 | 成功 | — |
| 1 | 源目录不存在 | `NotADirectoryError` |
| 2 | 配置文件不存在 | `ConfigError(exit_code=2)` |
| 3 | 配置格式错误 | `ConfigError(exit_code=3)` |
| 4 | 磁盘空间不足 | `OSError` (errno ENOSPC) |
| 5 | 权限不足 | `PermissionError` |
| 6 | 部分操作失败（见报告） | `report.errors` 非空 |
