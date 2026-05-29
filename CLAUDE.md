# CLAUDE.md — 文档智能处理系统

Behavioral guidelines to reduce common LLM coding mistakes. Derived from [andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills).

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.
- Remove imports/variables/functions that YOUR changes made unused.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
```

---

## Project Architecture

### Stack
- Backend: Python 3.12 FastAPI + python-docx + pdfplumber + DeepSeek V4 Pro
- Frontend: Single HTML/CSS/JS at `前端/index.html` (4-step wizard + chat panel)
- R: 4.4+, auto-discovered, packages auto-installed via CRAN

### Directory Structure
```
E:\opencode\项目\
├── 启动.bat              ← 双击启动
├── run.py                ← Python 启动器
├── 前端/index.html        ← 4步向导 + 聊天面板 + 下载卡片
├── 后端/
│   ├── main.py            ← FastAPI 路由 (upload/chat/generate/download)
│   ├── pipeline.py        ← 两阶段编排: analyze() + generate() / generate_homework()
│   ├── build_pdf.py       ← LaTeX 模板 + xelatex 编译 → PDF（报告模式）
│   ├── fill_docx.py       ← DOCX 原地填空 + 插图（作业模式）
│   ├── prompts.py         ← 全部 LLM Prompt (Phase 1/2/3/Chat) + _safe() 花括号转义
│   ├── extractor.py       ← PDF/DOCX/DOC/TXT/CSV/XLSX 提取
│   ├── llm_client.py      ← DeepSeek API (OpenAI 兼容), generate() 支持可选 max_tokens
│   ├── tools.py           ← .doc 转换 + R 执行
│   └── config.py          ← API Key / 模型 / 限制, LLM_CHAT_MAX_TOKENS=2048
├── 作业/                   ← 作业参考文档
├── 报告/                   ← 报告参考文档
└── skill/                  ← 手动操作 Skill 定义
```

### Two-Stage Pipeline (pipeline.py)
```
Stage 1: analyze()  → Phase 1 LLM 分析 → {analysis, outline, state}
  ├─ _extract_text() — 支持 .doc/.docx/.pdf/.txt, .doc 自动 COM 转换 + 验证
  ├─ _prepare_data() — 数据文件复制（同路径自动跳过）
  └─ 错误定位: [step:build_prompt] / [step:llm_call] / [step:parse]

Chat: POST /chat/{id} → AI 对话审阅, outline 可修改

Stage 2: generate() / generate_homework()
  ├─ Phase 2: R 代码生成 + 执行（强制读数据文件, 禁止编造）
  └─ Phase 3: 报告→build_pdf / 作业→fill_docx（原地填空 + 插图）
```

### Key Design Decisions
- Phase 1 分析结果先展示，用户可通过聊天对话审阅修改后再进入 Phase 2+3
- R 脚本头强制读取上传数据文件（禁用 data.frame/rnorm 等编造函数）
- llm_client.generate 导入为 `llm_generate`，避免与 pipeline 同名函数冲突
- 花括号转义 `_safe()` 防止文档内容破坏 .format()
- JSON 解析后 `isinstance(data, dict)` 检查防止字符串误解析
- 作业模式: HOMEWORK_FILL prompt → fill_docx.py 原地填空
- 聊天 max_tokens=2048 提速，文本上下文截断减少延迟
- 数据文件路径相同时自动跳过 copy（避免 SameFileError）
- 参考文献由 build_report 自动加 [X] 编号
- 支持 .doc 上传（自动 COM 转换 + 验证）

### Server
- `启动.bat` → `python run.py` → uvicorn 127.0.0.1:8000
- 前端作为 StaticFiles 挂载
- 输出: uploads/outputs/{session_id}/
- 线程池 max_workers=2 处理阻塞管道

### Lint/Vet
- `python -c "compile(open(file, 'r').read(), name, 'exec')"` 语法检查
- 测试路径用 raw string `r'E:\...'` 避免转义问题
