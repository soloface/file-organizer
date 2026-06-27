# File Organizer CLI — 架构规格说明书

> **项目 slug**: `file-organizer`
> **工作目录**: `~/Desktop/CodingWorkspace/file-organizer/`
> **创建日期**: 2026-06-27
> **Issue**: SOL-72

---

## 1. 项目概述

### 1.1 目标

构建一个命令行文件整理工具，扫描指定目录，根据文件扩展名自动归类到子文件夹中。支持预览模式、自定义规则和操作报告。

### 1.2 核心功能

| # | 功能 | 优先级 | 说明 |
|---|------|--------|------|
| F1 | 按扩展名归类 | P0 | 扫描目录，将文件按扩展名移入对应子文件夹 |
| F2 | Dry-run 模式 | P0 | 仅预览操作，不执行实际移动 |
| F3 | 自定义归类规则 | P1 | YAML 配置文件，定义扩展名→文件夹映射 |
| F4 | 操作摘要报告 | P1 | 生成操作前后对比报告（JSON/Markdown） |

### 1.3 非功能需求

- **性能**: 10万文件目录扫描 + 移动 ≤ 30秒（SSD）
- **安全**: 不覆盖已存在同名文件（冲突时添加数字后缀 `_1`, `_2`…）
- **可移植**: macOS/Linux 兼容，Python 3.9+
- **零依赖**: 标准库实现，无需 pip install

---

## 2. 技术架构

### 2.1 技术栈

| 层面 | 选型 | 理由 |
|------|------|------|
| 语言 | Python 3.9+ | 跨平台，标准库丰富 |
| CLI 框架 | `argparse`（标准库） | 零依赖，满足需求 |
| 配置格式 | YAML（标准库/内联解析器） | 可读性强 |
| 测试 | `unittest`（标准库） | 零依赖 |
| 分发包 | 单文件脚本 | 简单部署 |

### 2.2 模块划分

```
file-organizer/
├── organize.py          # 入口 + CLI 解析
├── core/
│   ├── __init__.py
│   ├── scanner.py       # 目录扫描模块
│   ├── classifier.py    # 文件分类 + 规则引擎
│   ├── executor.py      # 移动执行器（含 dry-run）
│   └── reporter.py      # 报告生成器
├── config/
│   └── default.yaml     # 默认归类规则
├── tests/
│   ├── __init__.py
│   ├── test_scanner.py
│   ├── test_classifier.py
│   ├── test_executor.py
│   └── test_integration.py
└── spec.md              # 本文档
```

### 2.3 数据流

```
用户输入 (CLI args)
       │
       ▼
[CLI Parser] ─── 解析参数，加载配置
       │
       ▼
[Scanner]    ─── 递归/非递归遍历目录，收集文件信息 (path, ext, size, mtime)
       │
       ▼
[Classifier] ─── 按规则映射 ext → target_dir，处理未匹配文件
       │
       ▼
[Executor]   ─── dry-run: 只生成计划 / 正常: 执行 mv 操作
       │
       ▼
[Reporter]   ─── 生成操作摘要，输出到 stdout 或文件
```

---

## 3. CLI 接口设计

### 3.1 命令格式

```
organize.py <目录路径> [选项]
```

### 3.2 参数表

| 参数 | 简写 | 类型 | 默认值 | 说明 |
|------|------|------|--------|------|
| `directory` | — | positional | 必填 | 要整理的目录路径 |
| `--config` | `-c` | path | `config/default.yaml` | 自定义归类规则文件 |
| `--dry-run` | `-n` | flag | `false` | 预览模式，不实际移动文件 |
| `--recursive` | `-r` | flag | `false` | 递归扫描子目录 |
| `--report` | `-o` | path | stdout | 报告输出路径（支持 .json / .md） |
| `--verbose` | `-v` | flag | `false` | 详细输出 |
| `--quiet` | `-q` | flag | `false` | 静默模式 |
| `--include-hidden` | - | flag | `false` | 包含隐藏文件（`.`开头） |
| `--exclude` | `-e` | list | `[]` | 排除的扩展名/文件名模式 |

### 3.3 使用示例

```bash
# 基础用法：整理当前目录
python3 organize.py .

# 预览模式
python3 organize.py ~/Downloads --dry-run

# 自定义规则 + 递归 + 生成报告
python3 organize.py ~/Documents --config my-rules.yaml --recursive --report summary.md

# 排除某些文件
python3 organize.py . --exclude .gitkeep --exclude .DS_Store
```

---

## 4. 配置文件格式

### 4.1 YAML 结构

```yaml
# 归类规则
rules:
  images:
    - .jpg
    - .jpeg
    - .png
    - .gif
    - .bmp
    - .webp
    - .svg
    - .heic
  documents:
    - .pdf
    - .doc
    - .docx
    - .xls
    - .xlsx
    - .ppt
    - .pptx
    - .csv
    - .txt
    - .md
  audio:
    - .mp3
    - .wav
    - .flac
    - .aac
    - .ogg
    - .m4a
  video:
    - .mp4
    - .mov
    - .avi
    - .mkv
    - .wmv
    - .flv
  archives:
    - .zip
    - .tar
    - .gz
    - .rar
    - .7z
    - .bz2
  code:
    - .py
    - .js
    - .ts
    - .html
    - .css
    - .json
    - .yaml
    - .yml
    - .sh
    - .bash
    - .java
    - .go
    - .rs
    - .c
    - .cpp

# 未匹配文件的处理方式
unmatched: misc

# 文件冲突时处理策略: rename | skip | overwrite
conflict_strategy: rename

# 是否保留空子目录
cleanup_empty_dirs: true
```

### 4.2 规则优先级

1. 用户提供的 `--config` 文件（最高）
2. 内置默认规则（`config/default.yaml`）
3. 回退：无匹配的扩展名归入 `misc/` 目录

---

## 5. 核心模块设计

### 5.1 Scanner（扫描器）

**职责**: 遍历目录，收集文件元数据。

```
输入: root_path, recursive(bool), include_hidden(bool), exclude(list)
输出: List[FileInfo]

FileInfo {
    path: str           # 绝对路径
    name: str           # 文件名
    ext: str            # 扩展名（小写，含点）
    size: int           # 字节数
    mtime: float        # 修改时间戳
    is_hidden: bool     # 是否隐藏文件
}
```

**关键行为**:
- 跳过目录，只收集文件
- 跳过符号链接（避免循环）
- 排除 `--exclude` 指定的模式（支持 `fnmatch`）
- 出错时不中断，收集错误列表，最终报告

### 5.2 Classifier（分类器）

**职责**: 根据规则将文件映射到目标目录。

```
输入: files(List[FileInfo]), rules(RuleSet)
输出: List[ClassificationResult]

ClassificationResult {
    file: FileInfo
    target_dir: str    # 目标子目录名
    action: str        # "move" | "skip"
    reason: str        # 跳过原因（如有）
}

RuleSet {
    mappings: dict[str, list[str]]  # 文件夹名 → [扩展名列表]
    unmatched_dir: str              # 未匹配文件的目标目录
}
```

**分类逻辑**:
1. 遍历 files
2. 对每个 file.ext 查找第一个匹配的规则
3. 匹配到 → target_dir = 对应文件夹名
4. 未匹配 → target_dir = `unmatched_dir`（默认 `misc`）

### 5.3 Executor（执行器）

**职责**: 执行文件移动（或模拟）。

```
输入: classifications(List[ClassificationResult]), dry_run(bool), conflict_strategy(str)
输出: OperationReport
```

**冲突处理**:
- `rename`: `foo.txt` → `foo_1.txt`, `foo_2.txt` …
- `skip`: 跳过已存在的目标（记录 warning）
- `overwrite`: 覆盖（危险，默认不启用，需显式配置）

**Dry-run 模式**:
- 不调用 `shutil.move` / `os.rename`
- 打印每个文件的「将执行」操作
- 输出格式: `[DRY-RUN] Would move: /src/file.txt → /dst/documents/file.txt`

**原子性**: 每个文件移动是独立操作。一个文件移动失败不影响其他文件。

### 5.4 Reporter（报告器）

**职责**: 生成操作摘要。

```
OperationReport {
    summary: {
        total_files: int
        moved: int
        skipped: int
        errors: int
        categories: {目录名: 文件数}
    }
    details: List[MoveRecord]
    errors: List[ErrorRecord]
}
```

**输出格式**:

#### JSON 输出（`--report report.json`）
```json
{
  "timestamp": "2026-06-27T12:00:00Z",
  "directory": "/Users/xxx/Downloads",
  "dry_run": false,
  "summary": {
    "total_files": 142,
    "moved": 135,
    "skipped": 5,
    "errors": 2
  },
  "categories": {
    "images": 42,
    "documents": 38,
    "audio": 15,
    "video": 8,
    "archives": 12,
    "code": 20,
    "misc": 7
  },
  "details": [
    {"file": "photo.jpg", "from": "~/Downloads", "to": "~/Downloads/images", "status": "moved"},
    {"file": "readme.md", "from": "~/Downloads", "to": "~/Downloads/documents", "status": "moved"}
  ],
  "errors": [
    {"file": "locked.pdf", "reason": "Permission denied"}
  ]
}
```

#### Markdown 输出（`--report report.md`）
人类可读的表格格式，包含统计摘要和分类明细。

---

## 6. 错误处理策略

| 错误类型 | 处理方式 |
|----------|----------|
| 目录不存在 | 立即退出，返回码 1 |
| 配置文件不存在 | 立即退出，返回码 2 |
| 配置文件 YAML 格式错误 | 立即退出，返回码 3 |
| 单个文件读取失败 | 跳过该文件，继续处理，记录到 errors |
| 单个文件移动失败 | 跳过该文件，继续处理，记录到 errors |
| 目标目录创建失败 | 跳过该分类的所有文件，记录到 errors |
| 磁盘空间不足 | 终止，返回码 4 |
| 权限不足 | 终止，返回码 5 |

---

## 7. 退出码

| 码 | 含义 |
|----|------|
| 0 | 成功 |
| 1 | 源目录不存在 |
| 2 | 配置文件不存在 |
| 3 | 配置文件格式错误 |
| 4 | 磁盘空间不足 |
| 5 | 权限不足 |
| 6 | 部分操作失败（见报告） |

---

## 8. 测试策略

### 8.1 单元测试

| 模块 | 测试重点 |
|------|----------|
| Scanner | 空目录、单级目录、递归、隐藏文件、排除模式、符号链接 |
| Classifier | 精确匹配、大小写、无匹配回退、空规则集、重复扩展名 |
| Executor | dry-run、rename/skip/overwrite 策略、空目录清理 |
| Reporter | JSON 输出格式、Markdown 输出、空结果、错误结果的报告 |

### 8.2 集成测试

- 端到端：创建临时目录 → 放入各类文件 → 执行整理 → 验证结果
- 参数组合：`--dry-run --recursive --config custom.yaml --report out.json`
- 边界条件：0 文件、超大目录（10 万文件）、深层嵌套（深度 100）

---

## 9. 交付物清单

| 文件 | 说明 | 负责人 |
|------|------|--------|
| `organize.py` | CLI 入口 | 🎨 前端开发 |
| `core/scanner.py` | 目录扫描 | ⚙️ 后端开发 |
| `core/classifier.py` | 文件分类 + 规则引擎 | ⚙️ 后端开发 |
| `core/executor.py` | 移动执行器 + dry-run | ⚙️ 后端开发 |
| `core/reporter.py` | 报告生成 | ⚙️ 后端开发 |
| `config/default.yaml` | 默认归类规则 | ⚙️ 后端开发 |
| `tests/*` | 全部测试 | 🔍 QA 工程师 |
| `README.md` | 使用说明 | 🚀 DevOps |

---

## 10. 设计决策记录

| 决策 | 选项 A | 选项 B | 选择 | 理由 |
|------|--------|--------|------|------|
| 核心语言 | Python | Go | Python | 零依赖、跨平台、Mac 预装 |
| CLI 框架 | argparse | click | argparse | 标准库，零额外依赖 |
| 配置格式 | YAML | JSON/TOML | YAML | 可读性最优，手动编写友好 |
| 报告格式 | JSON + MD | 仅 JSON | JSON + MD | MD 方便人类阅读，JSON 方便程序消费 |
| 冲突处理默认 | rename | skip | rename | 最安全，不丢数据 |
| 递归默认 | false | true | false | 安全优先，防止意外大规模迁移 |
