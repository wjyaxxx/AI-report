# 文档智能处理系统 — 项目文档

## 概述

一个基于 AI（DeepSeek V4 Pro）的文档智能处理平台。用户上传 PDF/DOCX/DOC/TXT 文件，可选上传 CSV/XLSX 数据文件，选择「作业模式」或「报告模式」，系统自动：

1. 分析文档内容，识别问题与数据（Phase 1）
2. 在聊天面板中与 AI 对话，审阅分析结果、讨论解题思路、调整报告结构
3. 确认后自动安装缺失 R 包并运行统计分析（Phase 2）
4. 报告模式：生成符合 GB/T 7714 规范的 PDF 文档；作业模式：在原 DOCX 上直接填空（Phase 3）

前端为单页 HTML/CSS/JS（4 步向导 → 聊天面板 → 下载），后端为 Python FastAPI。

---

## 项目结构

```
E:\opencode\项目\
├── AGENTS.md                    # 项目文档（AI 读取用）
├── CLAUDE.md                    # 编码准则
├── 启动.bat                     # 一键启动（纯 ASCII，双击即用）
├── run.py                       # Python 启动器（后台开浏览器+前台uvicorn）
├── 前端/
│   └── index.html               # 单页前端（4步向导 + 聊天面板 + 下载卡片）
├── 后端/
│   ├── main.py                  # FastAPI 入口 + 路由
│   │                            #   POST /upload       (file+type+data_file+quality) — 存文件+Phase 1
│   │                            #   POST /chat/{id}    (message+outline) — 对话
│   │                            #   POST /generate/{id}(type+outline+quality) — Phase 2+3（后台任务）
│   │                            #   GET  /task/{id}    — 轮询进度（含 progress 字段）
│   │                            #   GET  /download/... (report.pdf/homework.docx/analysis.R/images.zip)
│   │                            #   GET  /health
│   ├── pipeline.py              # 核心编排器（两阶段，支持低/中/高质量）
│   │                            #   analyze()           — Phase 1 分析 → {analysis, outline, state}
│   │                            #   generate()          — Phase 2(R) + Phase 3(LaTeX→PDF)
│   │                            #                            低质量: 单次 LLM 调用
│   │                            #                            中/高质量: Phase 3a 标题摘要 + 3b 并行章节 (ThreadPoolExecutor, max_workers=5) + 3c 参考文献
│   │                            #   generate_homework() — Phase 2(R) + Phase 3(LLM填空→DOCX)
│   │                            #   _extract_text()     — 文本提取+.doc转换+.docx验证
│   │                            #   _prepare_data()     — 数据文件复制+上下文构建
│   │                            #   _validate_content() — JSON 结构校验
│   │                            #   _set_progress() / get_progress() / _clear_progress() — 进度追踪
│   │                            #   process()           — 旧版一键处理（向后兼容）
│   ├── build_pdf.py              # PDF 构建模板（LaTeX + xelatex）
│   │                            #   build_report() — 六章学术报告
│   │                            #   build_homework() — 四章作业报告（PDF 降级备选）
│   │                            #   三线表(booktabs) + 公式编号(1-1) + 目录页
│   ├── fill_docx.py              # DOCX 填空工具（作业模式专用）
│   │                            #   build_homework_docx() — 原地填空+插图
│   │                            #   找章节标题→插入答案段落→[图片:xxx]标记替换为实际图片
│   ├── prompts.py               # LLM Prompt 定义
│   │                            #   ANALYSIS_SYSTEM/USER — Phase 1 通用文档分析
│   │                            #   R_SYSTEM/USER — Phase 2 代码生成（含装包模板，支持 R/Python）
│   │                            #   REPORT_SYSTEM/USER — Phase 3 学术报告生成（低质量用）
│   │                            #   HOMEWORK_SYSTEM/USER — Phase 3 作业报告（已废弃）
│   │                            #   HOMEWORK_FILL_SYSTEM/USER — Phase 3 作业填空
│   │                            #   HEADER_SYSTEM/USER — Phase 3a 标题+摘要+关键词
│   │                            #   SECTION_SYSTEM/USER — Phase 3b 并行章节撰写（报告）
│   │                            #   SECTION_HOMEWORK_SYSTEM/USER — Phase 3b 并行章节撰写（作业）
│   │                            #   REFS_SYSTEM/USER — Phase 3c 参考文献生成
│   │                            #   CHAT_SYSTEM/USER — 对话/审阅 prompt
│   │                            #   _safe() — 文本花括号转义，避免 .format() 崩溃
│   │                            #   _quality_prompt() — 按质量等级调整 prompt 参数
│   │                            #   build_*_prompt() — 各阶段 prompt builder
│   │                            #   parse_build_output() — JSON 容错解析（4层）
│   ├── extractor.py             # 文本+表格+数据提取
│   │                            #   extract_text() — PDF/DOCX/DOC/TXT
│   │                            #   extract_data_file() — CSV/XLSX/XLS（多编码探测）
│   ├── llm_client.py            # DeepSeek API 调用
│   │                            #   generate(sys, usr, max_tokens, temperature) — OpenAI 兼容
│   │                            #   错误分类: 401/429/timeout/空Key
│   ├── tools.py                 # 工具函数
│   │                            #   convert_doc_to_docx() — COM 自动化（Word/WPS）
│   │                            #   ensure_convert_script() — 生成 convert_doc.py
│   │                            #   check_r() — 检测 R 环境
│   │                            #   run_r_script() — 执行 R 脚本（超时 300s）
│   ├── config.py                # 配置
│   │                            #   DEEPSEEK_API_KEY — 默认 sk-aeb4f1d32...
│   │                            #   DEEPSEEK_MODEL — deepseek-v4-pro
│   │                            #   LLM_MAX_TOKENS=16384 / LLM_CHAT_MAX_TOKENS=2048
│   │                            #   ALLOWED_EXTENSIONS — {pdf,docx,doc,txt}
│   │                            #   DATA_ALLOWED_EXTENSIONS — {csv,xlsx,xls}
│   └── requirements.txt         # Python 依赖
├── 报告/                        # 参考文档和输出
├── 作业/                        # 参考文档和输出
└── skill/                       # Skill 定义
```

---

## 数据流（完整链路）

```
用户浏览器 → 4步向导
  Step 1: 选择模式 (homework/report)
  Step 2: 上传文档 (PDF/DOCX/DOC/TXT)
          └─ 作业模式: 右侧显示参考模板结构
  Step 3: 上传数据文件 (CSV/XLSX, 选填)
  Step 4: 确认摘要 → 点击「开始生成」
    │
    ▼
POST /upload
  FormData: file + type + data_file(可选) + quality(可选,默认medium)
    │
    ├─ 校验: 扩展名白名单 + 大小 ≤20MB
    ├─ 移至 session 目录: outputs/{id}/doc.{ext} + data.{ext}
    ├─ 若 .doc → .docx 自动转换（Word/WPS COM），转换后验证有效性
    ├─ pipeline.analyze() → Phase 1 分析
    │     ├─ _extract_text() 提取纯文本
    │     ├─ _prepare_data() 复制数据文件 + 构建上下文（路径相同时跳过复制）
    │     ├─ prompts.build_analysis_prompt() 构建分析 prompt
    │     ├─ llm_client.generate() → 分析报告 JSON {analysis, outline}
    │     └─ 保存: analysis_raw.txt + analysis.json
    └─ 返回 JSON {session_id, analysis, outline, has_r}
    │
    ▼
前端打开聊天面板（三栏布局）
    ├─ 左栏: AI 分析结果文本
    ├─ 中栏: 报告结构大纲（实时更新，修改后显示「已修改」徽章）
    └─ 右栏: 对话消息区
         ├─ 用户可自由探讨问题、分析思路、方法优劣
         ├─ AI 根据对话修改 outline
         ├─ 发送消息时显示跳动圆点「思考中」动画
         └─ 点击「确认结构并生成报告」
    │
    ▼
POST /generate/{session_id}
   Body: {type, outline, quality}
    │
    ├─ 报告模式 → pipeline.generate()
    ├─ 作业模式 → pipeline.generate_homework()
    │
    ├─ Phase 2: R 代码生成与执行
    │     ├─ prompts.build_r_prompt() — 强制读取上传数据文件
    │     ├─ llm_client.generate() → R 脚本
    │     ├─ 代码处理: 删除 LLM 自行设置的 IMG 变量 + 注入 IMG 路径
    │     ├─ tools.run_r_script() 执行
    │     └─ 收集图片: 递归搜索 session_dir 下 *.png/*.jpg
    │
    └─ Phase 3 (报告模式):
          ├─ 低质量: 单次 LLM 调用 (build_build_prompt + REPORT prompt)
          ├─ 中/高质量:
          │     ├─ Phase 3a: build_header_prompt → 标题+摘要+关键词
          │     ├─ Phase 3b: build_section_prompt × N → 并行章节撰写 (ThreadPoolExecutor, max_workers=5)
          │     └─ Phase 3c: build_refs_prompt → 参考文献 (≥8条 GB/T 7714)
          ├─ _validate_content() 校验
          └─ build_pdf.build_report() → xelatex × 2 → PDF
       Phase 3 (作业模式):
          ├─ 低质量: 单次 LLM 调用 (build_homework_fill_prompt)
          ├─ 中/高质量: build_section_homework_prompt × N → 并行章节撰写
          ├─ _validate_content() 校验
          └─ fill_docx.build_homework_docx() → 填空 DOCX
    │
    ▼
 返回 {task_id} → 前端轮询 GET /task/{task_id}
     └─ 含 progress 字段: {phase, message, sections_done, section_current, section_total}
    │
    ▼
下载卡片:
  - 报告模式: report.pdf + analysis.R + images.zip
  - 作业模式: homework.docx + analysis.R + images.zip
```

---

## 两种处理模式

### 报告模式 (type=report)

| 项 | 值 |
|---|---|
| LLM 角色 | 学术论文撰写专家 |
| 文档结构 | 第一页：标题居中 → 摘要+关键词 → 第二页：目录 → 一、引言 → 二、数据来源与方法 → 三、结果与分析 → 四、讨论 → 五、结论与研究局限 → 参考文献(≥8条) |
| 章节数 | 5-6 个一级章节，每章 2-3 个子章节 |
| 正文字数 | 每段 80-120 字，每子章节 1-2 段 |
| 摘要 | 500-700 字，仅中文，与标题关键词合占第一页 |
| 风格 | 学术正式严谨，含文献综述、方法详述、结果讨论 |
| 输出 | PDF (output.pdf) |
| 构建函数 | `build_pdf.build_report()` |

### 作业模式 (type=homework)

| 项 | 值 |
|---|---|
| LLM 角色 | 课程助教 |
| 处理方式 | 上传 DOCX 模板 → AI 分析题目 → 原地填写答案 → 返回已填写 DOCX |
| 答案内容 | 文本段落 + R 生成的图表直接插入对应位置 |
| 总结风格 | 第一人称「我」 |
| 输出 | 已填写 DOCX (output.docx) |
| 构建函数 | `fill_docx.build_homework_docx()` |

### 报告质量等级 (quality)

| 等级 | label | 章节 tokens | 摘要 tokens | 参考 tokens | 每节段落 | 每段最小字数 | 参考文献数 |
|------|-------|-------------|-------------|-------------|---------|-------------|-----------|
| low | 快速生成 | 4096 | 2048 | 2048 | 1 | 50 | 5 |
| medium | 标准生成 | 8192 | 4096 | 4096 | 2-3 | 80 | 8 |
| high | 深度生成 | 16384 | 8192 | 8192 | 2-4 | 150 | 12 |

**质量影响**：
- **低质量**：Phase 3 合并为单次 LLM 调用（速度最快，内容精简）
- **中/高质量**：Phase 3 拆分为 3a（标题摘要）+ 3b（并行章节，ThreadPoolExecutor max_workers=5）+ 3c（参考文献），章节并行生成提速度

---

## R 分析

Phase 2 统一由 LLM 根据 Phase 1 分析报告自由编写 R 代码（prompt 中提及支持 Python，但实际默认生成 R），生成至少 5 张图。每张图代码必须包裹在 tryCatch 中，单张失败不影响后续。

**数据来源强制规则**：
- 有数据文件时必须读取文件，严禁编造（禁止 data.frame/rnorm/runif/sample/seq/rep 等函数）
- 无数据文件时从文档原文提取
- _prepare_data() 自动检测路径相同跳过复制，避免 SameFileError
- 每张图的数据准备放在该图的 tryCatch 块内，避免图间数据依赖

**ggplot2 铁律**：Rscript 非交互模式不会自动显示 ggplot2 绘图对象，必须用 `print()` 显式输出，否则 PNG 将为空白文件。

**设备安全**：每张图开 `png()` 前先关闭可能残留的旧设备 `try(while (dev.cur() > 1) dev.off(), silent = TRUE)`。

包安装模板（requireNamespace 先检测后统一 library，避免版本冲突）：
```r
required_packages <- c("需要的包名")
for (pkg in required_packages) {
  if (!requireNamespace(pkg, quietly = TRUE)) {
    tryCatch(
      install.packages(pkg, repos = "https://cran.r-project.org"),
      error = function(e) install.packages(pkg, repos = "https://cloud.r-project.org")
    )
  }
}
for (pkg in required_packages) {
  library(pkg, character.only = TRUE)
}
```

**禁止使用的包**：piecewiseSEM（已下架）、RGtk2、Metrics（用 caret 或手写公式替代）。

**semPlot 注意事项**：semPaths() 不要手动指定 color 向量，用默认或 `style = "lisrel"` 自动配色。

**RDA 注意事项**：scores(rda_model, "bp") 单轴时返回向量，转换矩阵时保留 rownames。

---

## 关键技术点

### DOCX 填空 (`fill_docx.py`) — 作业模式专用

**核心逻辑**：
1. 解析 LLM 生成的 content JSON（sections 结构与 report 模式兼容）
2. 在原始 DOCX 中找到每个章节标题的段落位置
3. 用 python-docx 在标题后插入答案段落和图片
4. `[图片:filename.png]` 标记自动替换为实际图片（居中 + 图注）

**图片插入**：通过 XML 操作将 `add_picture()` 生成的段落移动到目标位置。

### PDF 构建 (`build_pdf.py`) — GB/T 7714 标准

**排版规范**：
| 元素 | 字体 | 字号 | 对齐 | 行距 |
|------|------|------|------|------|
| 标题 | 黑体 | 22pt bold | CENTER | — |
| H1 | 黑体 | 16pt bold | LEFT | 单倍 |
| H2 | 黑体 | 14pt bold | LEFT | 单倍 |
| H3 | 黑体 | 12pt bold | LEFT | 单倍 |
| 正文 | 宋体 | 12pt | JUSTIFY | 1.5 |
| 图注/表注 | 宋体 | 9pt(小五号) | CENTER | — |
| 页边距 | — | 上2.5 下2.5 左2.5 右2.0cm | — | — |

### Chat 对话 (`prompts.py` CHAT_SYSTEM/USER)

**角色**：数据分析与问题解决顾问

**能力**：
- 深入探讨问题：分析方法选择、利弊比较、领域知识
- 修改大纲：自然语言理解（增删改调序章节）
- 建议重新分析
- 输出 JSON: `{reply, outline, action}`，action ∈ {chat, confirm, reanalyze}

**速度优化**：
- `LLM_CHAT_MAX_TOKENS = 2048`（报告用 16384）
- 文档上下文截断到 2000 字
- 分析上下文截断到 1500 字
- 对话历史仅保留最近 3 条

**前端体验**：发送消息后显示跳动圆点「思考中」动画，回复到达后移除。

### JSON 容错解析 (`prompts.py`)

四层容错：① 严格 `json.loads` → ② `demjson3.decode`（自动修复缺逗号/多余逗号/单引号）→ ③ 反斜杠修复 + demjson3 重试 → ④ JSON 对象提取（`_extract_json_object` 从含前言/后记的文本中提取 `{...}` 后重试全部步骤）。

**'_safe()' 花括号转义**：所有 prompt builder 通过 `_safe()` 将文本中的 `{`/`}` 转为 `{{`/`}}`，防止 `.format()` 因文档内容含花括号而崩溃。

解析后额外检查 `isinstance(data, dict)`，防止 LLM 返回纯文本被误解析为 JSON 字符串。

### 内容校验 (`pipeline._validate_content()`)

- sections[i] = [一级标题(str), [子章节列表]]，2 元素
- 子章节[j] = [二级标题(str), [段落列表]]，2 元素
- 段落[k] 必须是字符串
- figures 必须含 file 和 caption
- tables 必须含 caption、headers、rows

### 进度追踪 (`pipeline.py`)

生成过程中通过 `_set_progress()` / `get_progress()` 提供实时进度供前端轮询：

```python
_set_progress(session_id, phase="r_analysis", message="正在...", sections_done=[], section_current=0, section_total=5)
```

进度对象字段：
- `phase`: `"r_analysis"` | `"content"` | `"refs"` | `"pdf"`
- `message`: 当前阶段描述文字
- `sections_done`: 已完成的章节索引列表
- `section_current` / `section_total`: 当前进度比

前端通过 `GET /task/{id}` 轮询获取 `progress` 字段，轮询间隔约 1-2 秒。

### 文本提取 (`extractor.py`)

- **PDF**: pdfplumber 逐页提取文本+表格
- **DOCX/DOC**: python-docx 提取段落+表格，.doc 先经 COM 转换并验证
- **TXT**: 多编码自动探测 (utf-8 / gbk / gb2312 / latin-1)
- **CSV/XLSX**: 多编码探测，格式化输出

### R 执行 (`tools.py`)

- 自动发现 Rscript.exe（PATH → C:\Program Files\R\ → AppData\Local\Programs\R）
- 超时 300s，CRAN 主镜像不可达时自动切换 cloud.r-project.org

### LLM 调用 (`llm_client.py`)

- `generate(sys, usr, max_tokens=None, temperature=None)` — 可选参数覆盖 config 默认值
- 聊天用 `LLM_CHAT_MAX_TOKENS=2048`，分析/生成用 `LLM_MAX_TOKENS=16384`
- pipeline.py 导入为 `llm_generate`，避免与同名 `generate()` 函数冲突

---

## 错误处理

| 异常类型 | HTTP 状态 | 来源 |
|---------|----------|------|
| `extractor.ExtractionError` | 400 | 文本提取/数据解析失败 |
| `pipeline.PipelineError` | 400 | 管道逻辑错误（含 JSON 校验/类型检查失败） |
| `llm_client.LLMError` | 500 | LLM 调用失败（含空 API Key） |
| `shutil.SameFileError` | — | 自动检测跳过，不抛出 |
| 通用异常 | 500 + traceback | 未预期的运行时错误 |

**Phase 1 错误定位**：analyze() 对 build_prompt / llm_call / parse / json_loads 各步分别捕获，前端显示 `[step:xxx]` 标签精准定位失败环节。

---

## 后端模块依赖图

```
main.py
  ├── pipeline.py
  │     ├── extractor.py (文本提取 + 数据提取)
  │     ├── prompts.py (Phase 1/2/3/Chat Prompt + JSON解析)
  │     ├── llm_client.py → config.py (DeepSeek API)
  │     ├── tools.py (R 执行 + .doc 转换)
  │     ├── build_pdf.py (LaTeX 生成 + xelatex 编译) — 报告模式
  │     └── fill_docx.py (DOCX 填空 + 插图) — 作业模式
  └── config.py (API Key / 模型 / 文件限制)
```

---

## API 接口

| 方法 | 路径 | 参数 | 返回 |
|------|------|------|------|
| POST | `/upload` | FormData: `file`(必填) + `type`(必填) + `data_file`(选填) + `quality`(选填,默认medium) | JSON `{session_id, analysis, outline, has_r}` |
| POST | `/chat/{id}` | JSON `{message, outline}` | JSON `{reply, outline, action}` |
| POST | `/generate/{id}` | JSON `{type, outline, quality}` | JSON `{task_id, status:"processing"}` |
| GET | `/task/{id}` | — | `{status, result, error, progress}` |
| GET | `/download/{id}/report.pdf` | — | PDF 文档 |
| GET | `/download/{id}/homework.docx` | — | 已填写 DOCX（作业模式） |
| GET | `/download/{id}/analysis.R` | — | R 脚本文本 |
| GET | `/download/{id}/images.zip` | — | 图片压缩包（动态生成） |
| GET | `/health` | — | `{"status":"ok"}` |

---

## 配置 (`config.py`)

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `DEEPSEEK_API_KEY` | `os.getenv("DEEPSEEK_API_KEY", "sk-...")` | DeepSeek API 密钥（支持环境变量） |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | API 地址 |
| `DEEPSEEK_MODEL` | `deepseek-v4-pro` | 模型名称 |
| `LLM_TEMPERATURE` | `0.7` | 生成温度 |
| `LLM_MAX_TOKENS` | `16384` | 分析/生成最大输出 Token |
| `LLM_CHAT_MAX_TOKENS` | `2048` | 聊天最大输出 Token（更快） |
| `LLM_SECTION_MAX_TOKENS` | `8192` | 单章节内容生成 Token（Phase 3b） |
| `LLM_HEADER_MAX_TOKENS` | `4096` | 标题+摘要+关键词 Token（Phase 3a） |
| `LLM_REFS_MAX_TOKENS` | `4096` | 参考文献生成 Token（Phase 3c） |
| `MAX_FILE_SIZE` | `20MB` | 上传文件大小限制 |
| `ALLOWED_EXTENSIONS` | `{pdf, docx, doc, txt}` | 允许的文档类型 |
| `DATA_ALLOWED_EXTENSIONS` | `{csv, xlsx, xls}` | 允许的数据文件类型 |
| `QUALITY_PRESETS` | `{low, medium, high}` | 质量预设（每级含 section_tokens 等参数） |
| `DEFAULT_QUALITY` | `medium` | 默认质量等级 |

---

## 启动

```powershell
# 双击启动.bat 即可
E:\opencode\项目\启动.bat

# 内部流程:
#   启动.bat → python run.py
#   run.py → 后台线程等2秒自动开浏览器 + 主线程启动 uvicorn
#   浏览器自动打开 http://127.0.0.1:8000
```

---

## 依赖

### Python
```txt
fastapi==0.115.0
uvicorn[standard]==0.30.0
python-multipart==0.0.9
pdfplumber==0.11.0
python-docx==1.1.2
openai>=2.0.0
aiofiles==24.1.0
httpx==0.27.2
lxml>=5.0.0
openpyxl>=3.0.0
demjson3>=3.0.6
```

### 外部工具
- **R 4.4+**（PATH 或 `C:\Program Files\R\`），R 包自动安装无需预装
- **Word 或 WPS**（用于 .doc → .docx 转换，可选）
- **pywin32**（用于 COM 自动化，可选）
- **LaTeX (xelatex)**（用于 PDF 编译，需安装 TeX Live 或 MiKTeX）
