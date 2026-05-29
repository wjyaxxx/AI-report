"""
pipeline.py — Two-stage pipeline
==================================
Stage 1 (analyze): Phase 1 — LLM document analysis + outline
Stage 2 (generate): Phase 2 (R) + Phase 3 (content + PDF)
"""

import json as json_mod
import os
import re
from shutil import copy as shutil_copy
from concurrent.futures import ThreadPoolExecutor, as_completed

from extractor import extract_text, ExtractionError, extract_data_file
from prompts import (
    build_r_prompt, build_build_prompt, build_analysis_prompt,
    parse_r_output, parse_build_output, build_homework_fill_prompt,
    build_header_prompt, build_section_prompt, build_section_homework_prompt,
    build_refs_prompt,
)
from llm_client import generate as llm_generate, LLMError
from tools import convert_doc_to_docx, ensure_convert_script, run_r_script, check_r
from config import LLM_MAX_TOKENS, UPLOAD_DIR, LLM_HEADER_MAX_TOKENS, LLM_SECTION_MAX_TOKENS, LLM_REFS_MAX_TOKENS, QUALITY_PRESETS, DEFAULT_QUALITY
from fill_docx import build_homework_docx


# Global progress tracker for frontend polling (keyed by session_id)
_task_progress: dict = {}


def _set_progress(session_id: str, **kwargs):
    """Update generation progress for a session (called from pipeline thread)."""
    _task_progress[session_id] = dict(kwargs)


def get_progress(session_id: str = None):
    """Return a copy of progress for polling. session_id=None returns all."""
    if session_id:
        return dict(_task_progress.get(session_id, {}))
    return dict(_task_progress)


def _clear_progress(session_id: str):
    """Remove progress for a finished session."""
    _task_progress.pop(session_id, None)


# ═══════════════════════════════════════════
# Parallel section generation task
# ═══════════════════════════════════════════

_GS_ARGS = None  # thread-local storage for _generate_section args

def _generate_section_task(args):
    """Module-level task for parallel section generation via ThreadPoolExecutor."""
    (i, heading, subs, text, analysis_text, r_output, img_names,
     data_context, session_dir, mode, quality, section_tokens) = args
    sub_lines = [f"  - {s[0]}" for s in subs if s and s[0]]
    sub_outline = "\n".join(sub_lines) if sub_lines else "（无子节）"

    if mode == "report":
        s_sys, s_usr = build_section_prompt(
            text, analysis_text, r_output, img_names,
            heading, sub_outline, data_context, quality=quality,
        )
    else:
        s_sys, s_usr = build_section_homework_prompt(
            text, analysis_text, r_output, img_names,
            heading, sub_outline, data_context, quality=quality,
        )

    s_llm = llm_generate(s_sys, s_usr, max_tokens=section_tokens)

    raw_path = os.path.join(session_dir, f"section_{i}_raw.txt")
    with open(raw_path, "w", encoding="utf-8") as f:
        f.write(s_llm or "")

    s_json = parse_build_output(s_llm)
    if not s_json.strip():
        raise PipelineError(f"章节「{heading}」LLM 返回空内容")

    sec_data = json_mod.loads(s_json)
    if not isinstance(sec_data, dict):
        raise PipelineError(f"章节「{heading}」返回非 JSON 对象")

    sec_heading = sec_data.get("heading", heading)
    sub_sections = sec_data.get("subsections", [])
    sec_figs = sec_data.get("figures", [])
    sec_tbls = sec_data.get("tables", [])

    return i, sec_heading, sub_sections, sec_figs, sec_tbls


class PipelineError(Exception):
    pass


def _extract_text(file_path: str):
    ext = os.path.splitext(file_path)[1].lower()
    original_path = file_path

    if ext == '.doc':
        ensure_convert_script()
        try:
            file_path = convert_doc_to_docx(file_path)
        except OSError as e:
            raise PipelineError(f".doc 转换失败: {e}")

        # Verify the converted file is a valid DOCX
        try:
            from docx import Document
            Document(file_path)
        except Exception as e:
            # Clean up bad conversion and give clear guidance
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
            except OSError:
                pass
            raise PipelineError(
                f".doc → .docx 转换后文件无效。请用 Word/WPS 手动将文档另存为 .docx 格式后再上传。"
                f"\n原始文件: {original_path}"
                f"\n错误: {e}"
            )

    text = extract_text(file_path)
    if len(text) < 20:
        raise PipelineError("文档内容过短")

    max_input = (LLM_MAX_TOKENS - 1000) * 2
    if len(text) > max_input:
        text = text[:max_input // 2] + "\n\n" + text[-max_input // 2:]
    return text, file_path


def _prepare_data(data_path: str | None, session_dir: str):
    """Copy data file to session, extract context. Returns (data_text, data_context, data_file_path)."""
    data_text = ""
    data_context = ""
    data_file_path = ""
    if data_path and os.path.exists(data_path):
        data_ext = os.path.splitext(data_path)[1].lower()
        dst = os.path.join(session_dir, f"data{data_ext}")
        if os.path.abspath(data_path) != os.path.abspath(dst):
            shutil_copy(data_path, dst)
        data_file_path = os.path.abspath(dst)
        try:
            data_text = extract_data_file(data_path)
        except Exception:
            data_text = ""
        lines = data_text.strip().split('\n')
        col_headers = ""
        for line in lines:
            if '|' in line and not line.startswith('['):
                col_headers = line.strip()
                break
        data_context = (
            f"═══ 数据文件（{data_ext}）═══\n"
            f"文件绝对路径: {data_file_path}\n"
            f"列名: {col_headers}\n"
            f"数据预览:\n{data_text}\n"
        )
    return data_text, data_context, data_file_path


# ═══════════════════════════════════════════
# Stage 1: Document Analysis (Phase 1)
# ═══════════════════════════════════════════

def analyze(session_id: str, mode: str, file_path: str, data_path: str | None = None):
    """Run Phase 1: extract text, analyze document, produce outline.
    Returns dict with analysis keys — caller must json-serialize outline.
    """
    text, file_path = _extract_text(file_path)
    session_dir = os.path.join(UPLOAD_DIR, "outputs", session_id)
    img_dir = os.path.join(session_dir, "img")
    os.makedirs(img_dir, exist_ok=True)

    # Save extracted text
    with open(os.path.join(session_dir, "extracted_text.txt"), "w", encoding="utf-8") as f:
        f.write(text)

    # Data
    data_text, data_context, data_file_path = _prepare_data(data_path, session_dir)

    # Phase 1: LLM analysis
    analysis_text = ""
    outline_list = []
    a_llm = ""
    a_json = ""
    try:
        try:
            a_sys, a_usr = build_analysis_prompt(text)
        except Exception as e:
            raise PipelineError(f"[step:build_prompt] {type(e).__name__}: {e}")

        try:
            a_llm = llm_generate(a_sys, a_usr)
        except LLMError:
            raise
        except Exception as e:
            raise PipelineError(f"[step:llm_call] {type(e).__name__}: {e}")

        # Save raw LLM output for debugging
        with open(os.path.join(session_dir, "analysis_raw.txt"), "w", encoding="utf-8") as f:
            f.write(a_llm or "")
        if not a_llm or not a_llm.strip():
            raise PipelineError("LLM 返回空响应")

        try:
            a_json = parse_build_output(a_llm)
        except Exception as e:
            raise PipelineError(f"[step:parse] {type(e).__name__}: {e}")

        if not a_json.strip():
            raise PipelineError("LLM 返回了非 JSON 格式内容，请重试")

        try:
            data = json_mod.loads(a_json)
        except json_mod.JSONDecodeError as e:
            raw_preview = (a_llm or "")[:200]
            raise PipelineError(f"LLM 返回无效 JSON: {e}\n原始响应前200字: {raw_preview}")

        if not isinstance(data, dict):
            raise PipelineError(f"LLM 返回了非预期的 JSON 类型({type(data).__name__})，期望对象。原始: {(a_llm or '')[:200]}")

        analysis_text = data.get("analysis", "")
        outline_list = data.get("outline", [])
        if not analysis_text.strip():
            raise PipelineError("LLM 未生成有效的分析文本")
        with open(os.path.join(session_dir, "analysis.json"), "w", encoding="utf-8") as f:
            json_mod.dump(data, f, ensure_ascii=False, indent=2)
    except PipelineError:
        raise
    except LLMError as e:
        raise PipelineError(f"LLM 调用失败: {e}")
    except Exception as e:
        raise PipelineError(f"文档分析失败 [{type(e).__name__}]: {e}")

    has_r = check_r()

    return {
        "session_dir": session_dir,
        "analysis": analysis_text,
        "outline": outline_list,
        "data_context": data_context,
        "data_file_path": data_file_path,
        "text": text,
        "has_r": has_r,
        "mode": mode,
        "file_path": file_path,
    }


# ═══════════════════════════════════════════
# Stage 2: R Analysis + Content Generation
# ═══════════════════════════════════════════

def generate(state: dict, custom_outline: list | None = None):
    """Run Phase 2 (R) + Phase 3 (content + PDF) using analysis results from stage 1.
    If custom_outline is provided, it replaces the LLM-generated one.
    Returns (session_id, session_dir, has_r, has_images).
    """
    session_dir = state["session_dir"]
    session_id = os.path.basename(session_dir)
    img_dir = os.path.join(session_dir, "img")
    os.makedirs(img_dir, exist_ok=True)
    output_path = os.path.join(session_dir, "output.pdf")

    text = state["text"]
    analysis_text = state["analysis"]
    mode = state["mode"]
    data_context = state.get("data_context", "")
    data_file_path = state.get("data_file_path", "")
    quality = state.get("quality", DEFAULT_QUALITY)
    q = QUALITY_PRESETS.get(quality, QUALITY_PRESETS["medium"])

    outline = custom_outline if custom_outline else state.get("outline", [])
    outline_json = json_mod.dumps(outline, ensure_ascii=False)

    # ================ PHASE 2: R Analysis ================
    _set_progress(session_id, phase="r_analysis", message="正在生成 R 分析代码...", sections_done=[], section_current=0, section_total=len(outline))
    r_script = ""
    r_output = ""
    if state.get("has_r"):
        try:
            r_sys, r_usr = build_r_prompt(text, analysis_text, data_context, data_file_path)
            r_llm = llm_generate(r_sys, r_usr)
            if r_llm:
                r_script = parse_r_output(r_llm)
        except LLMError:
            pass

        if r_script and r_script.strip():
            _set_progress(session_id, phase="r_analysis", message="正在安装 R 包并执行分析...", sections_done=[], section_current=0, section_total=len(outline))
            # Strip LLM-set image directory variables (catch common variable names)
            r_script = re.sub(r'(?m)^\s*(?:IMG|img_dir|fig_dir|out_dir|output_dir|pic_dir|plot_dir)\s*<-\s*.*$', '# IMG set by backend', r_script)
            # Strip dir.create for image dirs
            r_script = re.sub(r'(?m)^\s*dir\.create\s*\(\s*["\'](?:img|fig|figure|plot|output|picture)s?["\'].*$', '# dir.create handled by backend', r_script)
            r_path = os.path.join(session_dir, "analysis.R")
            with open(r_path, "w", encoding="utf-8") as f:
                f.write(r_script)
            r_content = f'IMG <- "{img_dir.replace(chr(92), "/")}"\n# Safety: close orphaned devices before plotting\nwhile (dev.cur() > 1) try(dev.off(), silent = TRUE)\n' + r_script
            ok, r_out = run_r_script(r_content, session_dir)
            r_output = str(r_out or "")
            with open(os.path.join(session_dir, "r_output.txt"), "w", encoding="utf-8") as f:
                f.write(r_output + f"\n\n[Exit: {'OK' if ok else 'FAILED'}]")

    # Collect images
    images = []
    for root, _, files in os.walk(session_dir):
        for f in files:
            if f.lower().endswith(('.png', '.jpg', '.jpeg')):
                p = os.path.join(root, f)
                if p not in images:
                    images.append(p)
    images.sort(key=lambda p: os.path.getmtime(p))

    # Diagnostic: log image count and warn if few images
    if len(images) < 3:
        with open(os.path.join(session_dir, "r_output.txt"), "a", encoding="utf-8") as f:
            f.write(f"\n\n[WARNING: 仅 {len(images)} 张图片生成。R 输出中搜索 'FAILED' 定位失败的图。ggplot2 需 print() 包裹。]")

    _set_progress(session_id, phase="r_analysis", message=f"R 分析完成，已生成 {len(images)} 张图片", sections_done=[], section_current=0, section_total=len(outline))

    # ================ PHASE 3: Content → Template ================
    img_names = ", ".join(os.path.basename(i) for i in images) if images else ""

    _set_progress(session_id, phase="content", message="正在生成章节内容...", section_current=0, section_total=len(outline))

    if quality == "low":
        # Fast path: single LLM call for all content
        try:
            b_sys, b_usr = build_build_prompt(text, mode, r_output, img_names, analysis_text, data_context, outline_json, quality=quality)
            b_llm = llm_generate(b_sys, b_usr, max_tokens=q["section_tokens"] * 2)
            with open(os.path.join(session_dir, "content_raw.txt"), "w", encoding="utf-8") as f:
                f.write(b_llm or "")
            json_text = parse_build_output(b_llm)
            if not json_text.strip():
                raise PipelineError("LLM 返回空内容")
            content = json_mod.loads(json_text)
        except PipelineError:
            raise
        except Exception as e:
            raise PipelineError(f"LLM 内容生成失败: {e}")
    else:
        # Medium / High quality: section-by-section with parallel execution
        # Phase 3a: Generate header (title, abstract, keywords)
        try:
            h_sys, h_usr = build_header_prompt(text, analysis_text, r_output, outline_json, data_context, quality=quality)
            h_llm = llm_generate(h_sys, h_usr, max_tokens=q["header_tokens"])
            with open(os.path.join(session_dir, "header_raw.txt"), "w", encoding="utf-8") as f:
                f.write(h_llm or "")
            h_json = parse_build_output(h_llm)
            if not h_json.strip():
                raise PipelineError("标题/摘要 LLM 返回空内容")
            header = json_mod.loads(h_json)
            if not isinstance(header, dict):
                raise PipelineError("标题/摘要返回非 JSON 对象")
        except PipelineError:
            raise
        except Exception as e:
            raise PipelineError(f"标题/摘要生成失败: {e}")

        # Phase 3b: Generate each section in parallel
        _set_progress(session_id, phase="content", message=f"正在并行生成 {len(outline)} 个章节...", section_current=1, section_total=len(outline))
        tasks = []
        for i, section in enumerate(outline):
            heading = section[0] if section else f"章节{i+1}"
            subs = section[1] if len(section) > 1 else []
            tasks.append((i, heading, subs, text, analysis_text, r_output, img_names,
                          data_context, session_dir, "report", quality, q["section_tokens"]))

        results = []
        with ThreadPoolExecutor(max_workers=5) as ex:
            futures = {ex.submit(_generate_section_task, t): t[0] for t in tasks}
            for fut in as_completed(futures):
                try:
                    results.append(fut.result())
                except PipelineError:
                    raise
                except Exception as e:
                    raise PipelineError(f"章节生成失败: {e}")

        results.sort(key=lambda x: x[0])
        all_sections = [[r[1], r[2]] for r in results]
        all_figures = []
        all_tables = []
        seen_fig_files = set()
        for r in results:
            for fig in r[3]:
                fname = fig.get("file", "")
                if fname and fname not in seen_fig_files:
                    seen_fig_files.add(fname)
                    all_figures.append(fig)
            all_tables.extend(r[4])

        # Phase 3c: Generate references (informed by all section headings)
        _set_progress(session_id, phase="refs", message="正在生成参考文献...", section_current=len(outline), section_total=len(outline))
        try:
            sections_summary = "\n".join(
                f"  {sec[0]}: {', '.join(sub[0] for sub in sec[1] if sub)}"
                for sec in all_sections
            )
            r_sys, r_usr = build_refs_prompt(
                header.get("title", "分析报告"), sections_summary, analysis_text, data_context, quality=quality,
            )
            r_llm = llm_generate(r_sys, r_usr, max_tokens=q["refs_tokens"])
            with open(os.path.join(session_dir, "refs_raw.txt"), "w", encoding="utf-8") as f:
                f.write(r_llm or "")
            r_json = parse_build_output(r_llm)
            refs_data = json_mod.loads(r_json) if r_json.strip() else {}
            refs = refs_data.get("refs", []) if isinstance(refs_data, dict) else []
        except Exception:
            refs = ["作者. 论文标题[J]. 期刊名, 年份."]

        content = {
            "title": header.get("title", "分析报告"),
            "abstract": header.get("abstract", ""),
            "keywords": header.get("keywords", ""),
            "sections": all_sections,
            "figures": all_figures,
            "tables": all_tables,
            "refs": refs,
        }

    with open(os.path.join(session_dir, "content.json"), "w", encoding="utf-8") as f:
        json_mod.dump(content, f, ensure_ascii=False, indent=2)

    # Validate
    try:
        _validate_content(content, mode)
    except ValueError as e:
        raise PipelineError(f"LLM 生成的文档结构不符合要求: {e}")

    # Build PDF
    _set_progress(session_id, phase="pdf", message="正在编译 PDF 文档...")
    from build_pdf import build_report, build_homework

    try:
        if mode == "report":
            build_report(
                title=content.get("title", "分析报告"),
                abstract=content.get("abstract", ""),
                keywords=content.get("keywords", ""),
                sections=content.get("sections", []),
                figures=content.get("figures", []),
                tables=content.get("tables", []),
                refs=content.get("refs", []),
                img_dir=img_dir,
                output_path=output_path,
            )
        else:
            build_homework(
                title=content.get("title", "实验报告"),
                sections=content.get("sections", []),
                figures=content.get("figures", []),
                tables=content.get("tables", []),
                img_dir=img_dir,
                output_path=output_path,
            )
    except Exception as e:
        raise PipelineError(f"文档构建失败: {e}")

    has_r = os.path.exists(os.path.join(session_dir, "analysis.R"))
    has_images = len(images) > 0
    _clear_progress(session_id)
    return session_id, session_dir, has_r, has_images


def _validate_content(content: dict, mode: str):
    """Validate LLM-generated content JSON matches the required structure."""
    sections = content.get("sections", [])
    if not isinstance(sections, list):
        raise ValueError("sections 必须是数组")
    if not sections:
        raise ValueError("sections 不能为空")

    for i, section in enumerate(sections):
        if not isinstance(section, list) or len(section) != 2:
            raise ValueError(
                f"sections[{i}] 格式错误: 应为 [标题(str), 子章节列表]，"
                f"实际为 {len(section) if isinstance(section, list) else type(section).__name__} 个元素"
            )
        heading, sub_sections = section
        if not isinstance(heading, str) or not heading.strip():
            raise ValueError(f"sections[{i}] 标题必须是非空字符串")
        if not isinstance(sub_sections, list):
            raise ValueError(f"sections[{i}] 子章节必须是数组")

        for j, sub in enumerate(sub_sections):
            if not isinstance(sub, list) or len(sub) != 2:
                raise ValueError(
                    f"sections[{i}] 的子章节[{j}] 格式错误: 应为 [二级标题(str), 段落列表]，"
                    f"实际为 {len(sub) if isinstance(sub, list) else type(sub).__name__} 个元素"
                )
            sub_heading, paragraphs = sub
            if not isinstance(sub_heading, str) or not sub_heading.strip():
                raise ValueError(f"sections[{i}] 子章节[{j}] 标题必须是非空字符串")
            if not isinstance(paragraphs, list):
                raise ValueError(f"sections[{i}] 子章节[{j}] 段落必须是数组")
            for k, p in enumerate(paragraphs):
                if not isinstance(p, str):
                    raise ValueError(f"sections[{i}] 子章节[{j}] 段落[{k}] 必须是字符串")

    for i, fig_item in enumerate(content.get("figures", [])):
        if not isinstance(fig_item.get("file"), str):
            raise ValueError(f"figures[{i}] 缺少 file 字段")
        if not isinstance(fig_item.get("caption"), str):
            raise ValueError(f"figures[{i}] 缺少 caption 字段")

    for i, tbl in enumerate(content.get("tables", [])):
        if not isinstance(tbl.get("caption"), str):
            raise ValueError(f"tables[{i}] 缺少 caption 字段")
        if not isinstance(tbl.get("headers"), list):
            raise ValueError(f"tables[{i}] headers 必须是数组")
        if not isinstance(tbl.get("rows"), list):
            raise ValueError(f"tables[{i}] rows 必须是数组")


# ═══════════════════════════════════════════
# Stage 2b: Homework mode — R + Fill DOCX
# ═══════════════════════════════════════════

def generate_homework(state: dict, custom_outline: list | None = None):
    """Homework mode: Phase 2 (R) + Phase 3 (fill answers into original DOCX).
    Returns (session_id, session_dir, has_r, has_images).
    """
    session_dir = state["session_dir"]
    session_id = os.path.basename(session_dir)
    img_dir = os.path.join(session_dir, "img")
    os.makedirs(img_dir, exist_ok=True)

    text = state["text"]
    analysis_text = state["analysis"]
    data_context = state.get("data_context", "")
    data_file_path = state.get("data_file_path", "")
    original_path = state.get("file_path", "")

    outline = custom_outline if custom_outline else state.get("outline", [])
    outline_json = json_mod.dumps(outline, ensure_ascii=False)

    # ================ PHASE 2: R Analysis (same as report) ================
    r_script = ""
    r_output = ""
    if state.get("has_r"):
        try:
            r_sys, r_usr = build_r_prompt(text, analysis_text, data_context, data_file_path)
            r_llm = llm_generate(r_sys, r_usr)
            if r_llm:
                r_script = parse_r_output(r_llm)
        except LLMError:
            pass

        if r_script and r_script.strip():
            # Strip LLM-set image directory variables (catch common variable names)
            r_script = re.sub(r'(?m)^\s*(?:IMG|img_dir|fig_dir|out_dir|output_dir|pic_dir|plot_dir)\s*<-\s*.*$', '# IMG set by backend', r_script)
            # Strip dir.create for image dirs
            r_script = re.sub(r'(?m)^\s*dir\.create\s*\(\s*["\'](?:img|fig|figure|plot|output|picture)s?["\'].*$', '# dir.create handled by backend', r_script)
            r_path = os.path.join(session_dir, "analysis.R")
            with open(r_path, "w", encoding="utf-8") as f:
                f.write(r_script)
            r_content = f'IMG <- "{img_dir.replace(chr(92), "/")}"\n# Safety: close orphaned devices before plotting\nwhile (dev.cur() > 1) try(dev.off(), silent = TRUE)\n' + r_script
            ok, r_out = run_r_script(r_content, session_dir)
            r_output = str(r_out or "")
            with open(os.path.join(session_dir, "r_output.txt"), "w", encoding="utf-8") as f:
                f.write(r_output + f"\n\n[Exit: {'OK' if ok else 'FAILED'}]")

    # Collect images
    images = []
    for root, _, files in os.walk(session_dir):
        for f in files:
            if f.lower().endswith(('.png', '.jpg', '.jpeg')):
                p = os.path.join(root, f)
                if p not in images:
                    images.append(p)
    images.sort(key=lambda p: os.path.getmtime(p))

    # Diagnostic: log image count and warn if few images
    if len(images) < 3:
        with open(os.path.join(session_dir, "r_output.txt"), "a", encoding="utf-8") as f:
            f.write(f"\n\n[WARNING: 仅 {len(images)} 张图片生成。R 输出中搜索 'FAILED' 定位失败的图。ggplot2 需 print() 包裹。]")

    _set_progress(session_id, phase="r_analysis", message=f"R 分析完成，已生成 {len(images)} 张图片", sections_done=[], section_current=0, section_total=len(outline))

    # ================ PHASE 3: Fill DOCX ================
    img_names = ", ".join(os.path.basename(i) for i in images) if images else ""

    if quality == "low":
        # Fast path: single LLM call for all content
        try:
            b_sys, b_usr = build_homework_fill_prompt(text, analysis_text, r_output, img_names, outline_json, data_context)
            b_llm = llm_generate(b_sys, b_usr, max_tokens=q["section_tokens"] * 2)
            with open(os.path.join(session_dir, "content_raw.txt"), "w", encoding="utf-8") as f:
                f.write(b_llm or "")
            json_text = parse_build_output(b_llm)
            if not json_text.strip():
                raise PipelineError("LLM 返回空内容")
            content = json_mod.loads(json_text)
        except PipelineError:
            raise
        except Exception as e:
            raise PipelineError(f"LLM 答案生成失败: {e}")
    else:
        # Medium / High quality: section-by-section with parallel execution
        tasks = []
        for i, section in enumerate(outline):
            heading = section[0] if section else f"章节{i+1}"
            subs = section[1] if len(section) > 1 else []
            tasks.append((i, heading, subs, text, analysis_text, r_output, img_names,
                          data_context, session_dir, "homework", quality, q["section_tokens"]))

        results = []
        with ThreadPoolExecutor(max_workers=5) as ex:
            futures = {ex.submit(_generate_section_task, t): t[0] for t in tasks}
            for fut in as_completed(futures):
                try:
                    results.append(fut.result())
                except PipelineError:
                    raise
                except Exception as e:
                    raise PipelineError(f"章节生成失败: {e}")

        results.sort(key=lambda x: x[0])
        all_sections = [[r[1], r[2]] for r in results]
        all_figures = []
        all_tables = []
        seen_fig_files = set()
        for r in results:
            for fig in r[3]:
                fname = fig.get("file", "")
                if fname and fname not in seen_fig_files:
                    seen_fig_files.add(fname)
                    all_figures.append(fig)
            all_tables.extend(r[4])

        content = {
            "title": state.get("analysis", "实验报告")[:30],
            "sections": all_sections,
            "figures": all_figures,
            "tables": all_tables,
        }

    with open(os.path.join(session_dir, "content.json"), "w", encoding="utf-8") as f:
        json_mod.dump(content, f, ensure_ascii=False, indent=2)

    # Validate
    try:
        _validate_content(content, "homework")
    except ValueError as e:
        raise PipelineError(f"LLM 生成的答案结构不符合要求: {e}")

    # Fill the original DOCX
    output_docx = os.path.join(session_dir, "output.docx")
    try:
        build_homework_docx(original_path, output_docx, content, img_dir)
    except Exception as e:
        raise PipelineError(f"DOCX 填写失败: {e}")

    has_r = os.path.exists(os.path.join(session_dir, "analysis.R"))
    has_images = len(images) > 0
    _clear_progress(session_id)
    return session_id, session_dir, has_r, has_images


# ═══════════════════════════════════════════
# Legacy: one-shot process (for backward compat)
# ═══════════════════════════════════════════

async def process(file_path: str, mode: str, is_aborted=None, data_path: str = None):
    """Legacy one-shot pipeline. Creates session internally."""
    import uuid
    session_id = uuid.uuid4().hex[:12]
    state = analyze(session_id, mode, file_path, data_path)
    return generate(state)
