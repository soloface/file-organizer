# File Organizer — 前端 CLI (`frontend/`)

按扩展名把目录里的文件归类到子文件夹的命令行工具。本目录是面向用户的
**交互层**：参数解析 (`argparse`)、彩色输出、进度反馈、退出码。核心流水线
（扫描 / 分类 / 执行 / 报告）由后端 [`backend/core`](../backend/) 提供。

- **零依赖**：仅使用 Python 标准库（spec §1.3），无需 `pip install`。
- **可移植**：macOS / Linux，Python 3.9+。
- **安全**：默认 `rename` 冲突策略，永不覆盖同名文件；`overwrite` 必须显式配置。

## 目录结构

```
frontend/
├── organize.py        # CLI 入口：argparse + 阶段编排 + 退出码
├── cli/
│   ├── __init__.py    # 包导出
│   ├── colors.py      # ANSI 彩色 / 样式（TTY / NO_COLOR 感知）
│   ├── progress.py    # 线程化进度 spinner（阻塞阶段期间的实时反馈）
│   └── summary.py     # 把 OperationReport 渲染成彩色终端摘要
└── README.md          # 本文档
```

## 安装

无需安装。直接克隆仓库即可运行。`organize.py` 启动时会自动把同级的
`backend/` 加入 `sys.path`，所以**任意工作目录**下都能跑：

```bash
python3 frontend/organize.py <目录> [选项]
```

## 运行

```bash
# 整理当前目录（默认规则，真正移动文件）
python3 frontend/organize.py .

# 预览模式：只生成计划，不移动文件
python3 frontend/organize.py ~/Downloads --dry-run

# 自定义规则 + 递归 + 生成报告
python3 frontend/organize.py ~/Documents -c my-rules.yaml --recursive -o summary.json

# 排除指定文件 / 扩展名
python3 frontend/organize.py . --exclude .DS_Store --exclude "*.tmp"
```

## 参数（spec §3.2）

| 参数 | 简写 | 默认 | 说明 |
|------|------|------|------|
| `directory` | — | 必填 | 要整理的目录 |
| `--config` | `-c` | 内置规则 | 自定义归类规则 YAML |
| `--dry-run` | `-n` | 关 | 预览模式，不移动文件 |
| `--recursive` | `-r` | 关 | 递归扫描子目录 |
| `--report` | `-o` | 无 | 报告输出路径（`.json` / `.md`） |
| `--verbose` | `-v` | 关 | 详细输出（显示每个文件的操作） |
| `--quiet` | `-q` | 关 | 静默模式（除致命错误外不输出） |
| `--include-hidden` | — | 关 | 包含 `.` 开头的隐藏文件 |
| `--exclude` | `-e` | `[]` | 排除的扩展名 / 文件名模式（可重复） |
| `--no-color` | — | 关 | 禁用彩色输出（亦可通过 `NO_COLOR` 环境变量） |
| `--version` | — | — | 显示版本号 |

> `--verbose` 与 `--quiet` 同时给出时，`--quiet` 生效。

## 退出码（spec §7）

| 码 | 含义 |
|----|------|
| 0 | 成功 |
| 1 | 源目录不存在 |
| 2 | 配置文件不存在 |
| 3 | 配置文件格式错误 |
| 4 | 磁盘空间不足 |
| 5 | 权限不足 |
| 6 | 部分操作失败（详见报告） |

## 彩色输出

ANSI 彩色输出由 `cli/colors.py` 负责，自动在以下情况**关闭**：输出不是 TTY、
设置了 [`NO_COLOR`](https://no-color.org) 环境变量、`$TERM=dumb`，或传了
`--no-color`。可用 `CLICOLOR_FORCE=1` / `FORCE_COLOR=1` 强制开启。

语义配色：成功 = 绿色、警告/跳过 = 黄色、错误 = 红色、阶段标题/计数 = 青色加粗、
次要信息 = 灰色暗色。

## 进度反馈

后端各阶段（扫描 / 分类 / 执行）是单次阻塞调用、不流式回调，因此中途无法显示
确定性进度条。`cli/progress.py` 提供一个**线程化 spinner**，在每个阶段执行期间
显示动画帧 + 已用时间 + 任务标签（如 `Moving 142 files…`），给出诚实的实时反馈。
spinner 写到 **stderr**，不污染 stdout（便于 `--report` 输出 / 管道）。非 TTY 或
`--quiet` 时自动禁用。

## 报告

带 `--report PATH` 时，额外写一份机器可读 / 人类可读的报告文件（格式按扩展名：
`.json` → JSON，`.md` → Markdown），由后端 `Reporter` 生成。终端仍照常打印彩色
摘要（除非 `--quiet`）。

JSON 顶层结构（见 spec §5.4）：`timestamp / directory / dry_run / summary /
categories / details / errors`。

## 构建 / 分发

本项目是单脚本式分发（spec §2.1），无需打包。把 `frontend/` 与 `backend/` 保留在
同一项目根目录下，直接 `python3 frontend/organize.py …` 即可。也可做一个软链：

```bash
ln -s "$PWD/frontend/organize.py" /usr/local/bin/organize
organize ~/Downloads --dry-run
```

## 与后端的契约

CLI 只消费后端导出的公开 API（`core` 包的 `Scanner / Classifier / Executor /
Reporter / load_config / default_config_path / ConfigError` 等）。阶段编排与
`core.organize()` 一致，仅在本层拆开调用以便插入进度反馈，并忠实复刻了
"把扫描期错误汇入 `OperationReport.errors`" 这一步（决定退出码 6）。

测试由 QA 工程师在 `tests/` 交付。
