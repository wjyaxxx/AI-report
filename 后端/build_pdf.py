"""
build_pdf.py — PDF build templates via LaTeX (xelatex)
========================================================
Replaces build_templates.py. Takes structured JSON content
from Phase 3, generates .tex, compiles with xelatex → PDF.
"""

import os
import subprocess
import re
import shutil

# LaTeX preambles
COMMON_PREAMBLE = r"""
\usepackage{geometry}
\geometry{a4paper, top=2.5cm, bottom=2.5cm, left=2.5cm, right=2.0cm}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{float}
\usepackage{enumitem}
\usepackage{setspace}

\setlength{\parindent}{2em}
\linespread{1.5}
\pagestyle{plain}

% Headings — all left-aligned, single spacing
\usepackage{titlesec}
\titleformat{\section}{\singlespacing\raggedright\bfseries\heiti\fontsize{16pt}{22pt}\selectfont}{}{0em}{}
\titleformat{\subsection}{\singlespacing\raggedright\bfseries\heiti\fontsize{14pt}{20pt}\selectfont}{}{0em}{}
\titleformat{\subsubsection}{\singlespacing\raggedright\bfseries\heiti\fontsize{12pt}{18pt}\selectfont}{}{0em}{}
\titlespacing{\section}{0pt}{22pt}{22pt}
\titlespacing{\subsection}{0pt}{10pt}{10pt}
\titlespacing{\subsubsection}{0pt}{9pt}{0pt}

% Captions — 小五号(9pt)宋体
\usepackage{caption}
\DeclareCaptionFont{xiaowu}{\songti\fontsize{9pt}{11pt}\selectfont}
\captionsetup[figure]{font=xiaowu,labelfont=bf}
\captionsetup[table]{font=xiaowu,labelfont=bf}

% Chinese abstract environment (full page)
% 摘要标题三号黑体居中，段前段后各1行
\newcommand{\cnabstracttitle}{
  \par\vspace{22pt}
  {\centering\heiti\fontsize{16pt}{22pt}\selectfont 摘\quad 要\par}
  \vspace{22pt}
}
% 摘要正文小四号宋体
% 关键词标题小四号黑体顶格，内容小四号宋体分号分隔
\newcommand{\cnkeywords}[1]{
  \par\vspace{6pt}
  \noindent{\heiti\zihao{-4}关键词：}{\songti\zihao{-4}#1}
}

% TOC formatting
\renewcommand{\contentsname}{\centering\heiti\fontsize{16pt}{22pt}\selectfont 目\quad 录}
\setcounter{tocdepth}{3}   % Show 3 levels: section/subsection/subsubsection
\setcounter{secnumdepth}{0}  % Suppress LaTeX auto-numbering (titles already have Chinese numerals)

% Formula numbering: (chapter-equation) e.g. (1-1), (1-2), (2-1)
% Use custom counter since secnumdepth=0 suppresses section numbering
\newcounter{rptchapter}
\newcommand{\stepchapter}{
  \stepcounter{rptchapter}
  \setcounter{equation}{0}
  \renewcommand{\theequation}{\therptchapter-\arabic{equation}}
}

% Cover page
\newcommand{\maketitlepage}[1]{
  \thispagestyle{empty}
  \vspace*{4cm}
  \begin{center}
    {\heiti\fontsize{22pt}{30pt}\selectfont #1\par}
  \end{center}
  \newpage
}
"""

REPORT_DOCUMENT = r"""
\documentclass[UTF8,zihao=-4,linespread=1.5]{ctexart}
\usepackage{xcolor}
""" + COMMON_PREAMBLE

HOMEWORK_DOCUMENT = r"""
\documentclass[UTF8,zihao=-4,linespread=1.5]{ctexart}
\usepackage{xcolor}
""" + COMMON_PREAMBLE


def _tex_escape(text) -> str:
    """Escape LaTeX special characters in text, preserving math regions ($...$ block math)."""
    if text is None:
        return ""
    s = str(text)
    if not s:
        return ""

    # Fix LLM over-escaping: normalize \\LaTeX_command to \LaTeX_command
    # LLM sometimes outputs \\begin, \\frac etc. (double backslash in JSON → after
    # json.loads becomes \\ in Python). Normalize back to single backslash.
    s = re.sub(r'\\(\\[a-zA-Z]+)', r'\1', s)

    placeholders = {}

    def _protect(m):
        key = '\x01M' + str(len(placeholders)) + '\x01'
        placeholders[key] = m.group(0)
        return key

    # Match math regions: $$...$$, $...$, \[...\], \(...\)
    # Protect \begin{equation}...\end{equation} and similar environments FIRST
    s = re.sub(r'\\begin\{(\w+\*?)\}.*?\\end\{\1\}', _protect, s, flags=re.DOTALL)
    s = re.sub(r'\$\$[^$]+\$\$|\$[^$\n]+?\$', _protect, s)
    # Use concatenated string to avoid raw-string \[ warning
    s = re.sub('\\\\\\[.*?\\\\\\]|\\\\\\(.*?\\\\\\)', _protect, s, flags=re.DOTALL)
    # Protect cross-reference commands: \ref{...} \label{...} \cite{...}
    s = re.sub(r'\\(ref|label|cite|pageref)\{[^}]*\}', _protect, s)

    # Escape special chars in remaining text
    s = s.replace('\\', r'\textbackslash{}')
    s = s.replace('&', r'\&')
    s = s.replace('%', r'\%')
    s = s.replace('#', r'\#')
    s = s.replace('_', r'\_')
    s = s.replace('{', r'\{')
    s = s.replace('}', r'\}')
    s = s.replace('~', r'\textasciitilde{}')
    s = s.replace('^', r'\^{}')

    # Restore math regions
    for key, math_text in placeholders.items():
        s = s.replace(key, math_text or "")

    return s


def _clean_caption(text: str) -> str:
    """Remove leading 表X/图X prefix from caption, since LaTeX adds it automatically."""
    if not text:
        return ""
    # Strip leading "表1"/"图1"/"表1-1"/"图1-1" etc.
    import re
    cleaned = re.sub(r'^[表图]\s*\d+[-.]?\d*\s*', '', text)
    return cleaned


def _compile_latex(tex_path: str, workdir: str) -> str:
    """Compile .tex to .pdf using xelatex. Runs twice for cross-refs."""
    xelatex_path = shutil.which("xelatex")
    if not xelatex_path:
        # Try known TeX Live path
        candidates = [
            r"E:\LaTeX 2024\LaTeX 2024(64bit)\texlive\2024\bin\windows\xelatex.exe",
            r"C:\texlive\2024\bin\windows\xelatex.exe",
        ]
        for cand in candidates:
            if os.path.exists(cand):
                xelatex_path = cand
                break
    if not xelatex_path:
        raise RuntimeError("xelatex 未找到")

    # Run xelatex twice (for cross-reference + TOC resolution)
    # First run: generates .aux, .toc etc. — ignore errors (nonstopmode may return non-zero)
    # Second run: reads .toc and renders TOC — this is the critical one
    first_err = ""
    for run in range(2):
        proc = subprocess.run(
            [xelatex_path, "-interaction=nonstopmode", "-output-directory", workdir, tex_path],
            capture_output=True, text=True, timeout=120,
        )
        if run == 0:
            first_err = (proc.stderr or "") + "\n" + (proc.stdout or "")
            continue
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        if proc.returncode != 0:
            # Collect errors from log
            log_path = os.path.join(workdir, os.path.splitext(os.path.basename(tex_path))[0] + ".log")
            log_text = ""
            if os.path.exists(log_path):
                with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                    log_text = f.read()
            return stdout + "\n" + stderr + "\n" + log_text[-2000:]

    return stdout + "\n" + stderr


def _clean_aux(workdir: str, base_name: str):
    """Clean auxiliary LaTeX files."""
    for ext in [".aux", ".log", ".out", ".toc"]:
        f = os.path.join(workdir, base_name + ext)
        if os.path.exists(f):
            try:
                os.remove(f)
            except OSError:
                pass


# ═══════════════════════════════════════════
# REPORT TEMPLATE
# ═══════════════════════════════════════════
def build_report(title, abstract, keywords, sections, figures, tables, refs, img_dir, output_path):
    """
    Build academic report → LaTeX → PDF.

    sections[i] = [一级标题, [[二级标题, [p1, p2]], ...]]
    figures[i] = {"file": "fig1.png", "caption": "图1 ...", "anchor": "3.1 ..."}
    tables[i] = {"caption": "...", "headers": [...], "rows": [[...],...], "widths": [...]}
    refs = ["Reference text", ...]
    """
    lines = []
    try:
        lines.append(REPORT_DOCUMENT)
        lines.append(r"\begin{document}")
        lines.append("")

        # ── Page 1: Title + Abstract + Keywords ──
        lines.append(r"\thispagestyle{empty}")
        lines.append(r"\vspace*{1cm}")
        lines.append(r"\begin{center}")
        lines.append(r"{\heiti\fontsize{22pt}{30pt}\selectfont " + _tex_escape(title) + r"\par}")
        lines.append(r"\end{center}")
        lines.append("")
        lines.append(r"\cnabstracttitle")
        lines.append("")
        lines.append(_tex_escape(abstract))
        lines.append("")
        lines.append("")
        kw = _tex_escape(keywords).replace(" ", "；")
        lines.append(r"\cnkeywords{" + kw + "}")
        lines.append(r"\newpage")
        lines.append("")

        # ── Table of Contents ──
        lines.append(r"\thispagestyle{plain}")
        lines.append(r"\tableofcontents")
        lines.append(r"\newpage")
        lines.append("")

        # ── Body sections ──
        fig_idx = 0
        table_idx = 0
        used_figs = set()
        used_tbls = set()

        for heading, sub_sections in sections:
            lines.append(r"\stepchapter")
            lines.append(r"\section{" + _tex_escape(heading) + "}")
            lines.append("")

            if not sub_sections:
                continue

            for sub in sub_sections:
                if sub is None:
                    continue
                sub_heading = (sub[0] or "") if len(sub) > 0 else ""
                paragraphs = sub[1] if len(sub) > 1 else []

                if sub_heading:
                    lines.append(r"\subsection{" + _tex_escape(sub_heading) + "}")
                    lines.append("")

                # Find matching figure and table for this sub-section
                matched_fig = None
                matched_fi = -1
                for fi in range(fig_idx, len(figures)):
                    if fi in used_figs:
                        continue
                    anchor = figures[fi].get("anchor", "")
                    if anchor == sub_heading or not anchor:
                        matched_fig = figures[fi]
                        matched_fi = fi
                        break

                matched_tbl = None
                matched_ti = -1
                for ti in range(table_idx, len(tables)):
                    if ti in used_tbls:
                        continue
                    anchor = tables[ti].get("anchor", "")
                    if anchor == sub_heading or not anchor:
                        matched_tbl = tables[ti]
                        matched_ti = ti
                        break

                has_both = matched_fig is not None and matched_tbl is not None
                # Split paragraphs: figure goes after first half, table after second half
                if matched_fig and paragraphs:
                    mid = max(1, (len(paragraphs) + 1) // 2)
                    first_half = paragraphs[:mid]
                    second_half = paragraphs[mid:]
                else:
                    first_half = paragraphs
                    second_half = []

                for para_text in first_half:
                    lines.append(_tex_escape(para_text))
                    lines.append("")
                    lines.append("")

                # Insert figure between paragraph halves (near the text discussing it)
                if matched_fig:
                    used_figs.add(matched_fi)
                    fig_file = matched_fig.get("file") or ""
                    if fig_file:
                        fig_path = os.path.join(img_dir, fig_file)
                        if os.path.exists(fig_path):
                            if has_both and second_half:
                                lines.append(r"\vspace{6pt}")
                            lines.append(r"\begin{figure}[H]")
                            lines.append(r"\centering")
                            lines.append(r"\includegraphics[width=0.75\textwidth]{" + fig_path.replace("\\", "/") + "}")
                            lines.append(r"\caption{" + _tex_escape(_clean_caption(matched_fig.get("caption", ""))) + "}")
                            lines.append(r"\end{figure}")
                            lines.append("")
                            if has_both:
                                lines.append(r"\vspace{18pt}")

                for para_text in second_half:
                    lines.append(_tex_escape(para_text))
                    lines.append("")
                    lines.append("")

                # Insert table at end of sub-section (after all paragraphs, separated from figure)
                if matched_tbl:
                    used_tbls.add(matched_ti)
                    lines.append(r"\begin{table}[H]")
                    lines.append(r"\centering")
                    lines.append(r"\caption{" + _tex_escape(_clean_caption(matched_tbl.get("caption", ""))) + "}")
                    lines.append(r"\begin{tabular}{" + "c" * len(matched_tbl.get("headers", [])) + "}")
                    lines.append(r"\toprule")
                    lines.append(" & ".join(_tex_escape(str(h)) for h in matched_tbl.get("headers", [])) + r" \\")
                    lines.append(r"\midrule")
                    for row in matched_tbl.get("rows", []):
                        lines.append(" & ".join(_tex_escape(str(c)) for c in row) + r" \\")
                    lines.append(r"\bottomrule")
                    lines.append(r"\end{tabular}")
                    lines.append(r"\end{table}")
                    lines.append("")

        # ── Insert remaining figures ──
        for fi in range(len(figures)):
            if fi in used_figs:
                continue
            fig_info = figures[fi]
            fig_file = fig_info.get("file") or ""
            if not fig_file:
                continue
            fig_path = os.path.join(img_dir, fig_file)
            if os.path.exists(fig_path):
                lines.append(r"\begin{figure}[H]")
                lines.append(r"\centering")
                lines.append(r"\includegraphics[width=0.75\textwidth]{" + fig_path.replace("\\", "/") + "}")
                lines.append(r"\caption{" + _tex_escape(_clean_caption(fig_info.get("caption", ""))) + "}")
                lines.append(r"\end{figure}")
                lines.append("")

        # ── Insert remaining tables ──
        for ti in range(len(tables)):
            if ti in used_tbls:
                continue
            tbl_info = tables[ti]
            lines.append(r"\begin{table}[H]")
            lines.append(r"\centering")
            lines.append(r"\caption{" + _tex_escape(_clean_caption(tbl_info.get("caption", ""))) + "}")
            lines.append(r"\begin{tabular}{" + "c" * len(tbl_info.get("headers", [])) + "}")
            lines.append(r"\toprule")
            lines.append(" & ".join(_tex_escape(str(h)) for h in tbl_info.get("headers", [])) + r" \\")
            lines.append(r"\midrule")
            for row in tbl_info.get("rows", []):
                lines.append(" & ".join(_tex_escape(str(c)) for c in row) + r" \\")
            lines.append(r"\bottomrule")
            lines.append(r"\end{tabular}")
            lines.append(r"\end{table}")
            lines.append("")

        # ── References ──
        if refs:
            lines.append(r"\newpage")
            lines.append(r"\section*{\centering 参考文献}")
            lines.append(r"\addcontentsline{toc}{section}{参考文献}")
            lines.append("")
            lines.append(r"\begin{enumerate}[leftmargin=2em,label={[\arabic*]},itemsep=0pt]")
            for ref in refs:
                lines.append(r"\item " + _tex_escape(ref))
            lines.append(r"\end{enumerate}")
            lines.append("")

        lines.append(r"\end{document}")
    except Exception:
        import traceback
        raise RuntimeError(f"TeX 生成阶段失败: {traceback.format_exc()}")

    tex_content = "\n".join(lines)

    # Write .tex
    tex_dir = os.path.dirname(output_path)
    base_name = os.path.splitext(os.path.basename(output_path))[0]
    tex_path = os.path.join(tex_dir, base_name + ".tex")
    with open(tex_path, "w", encoding="utf-8") as f:
        f.write(tex_content)

    # Compile with xelatex
    compile_out = _compile_latex(tex_path, tex_dir)
    _clean_aux(tex_dir, base_name)

    pdf_path = os.path.join(tex_dir, base_name + ".pdf")
    if not os.path.exists(pdf_path):
        raise RuntimeError(f"PDF 编译失败:\n{compile_out[-3000:]}")


# ═══════════════════════════════════════════
# HOMEWORK TEMPLATE
# ═══════════════════════════════════════════
def build_homework(title, sections, figures, tables, img_dir, output_path):
    """
    Build homework/lab report → LaTeX → PDF.
    Same structures as build_report but simpler layout.
    """
    lines = []
    lines.append(HOMEWORK_DOCUMENT)
    lines.append(r"\begin{document}")
    lines.append("")

    # ── Title (top of first page) ──
    lines.append(r"\vspace*{1cm}")
    lines.append(r"\begin{center}")
    lines.append(r"{\heiti\fontsize{22pt}{30pt}\selectfont " + _tex_escape(title) + r"\par}")
    lines.append(r"\end{center}")
    lines.append(r"\newpage")
    lines.append("")

    fig_idx = 0
    table_idx = 0
    used_figs = set()
    used_tbls = set()

    for heading, content in sections:
        lines.append(r"\newpage")
        lines.append(r"\stepchapter")
        lines.append(r"\section{" + _tex_escape(heading) + "}")
        lines.append("")

        if not content:
            continue

        if content and isinstance(content[0], (list, tuple)):
            # Has sub-sections
            for sub in content:
                if sub is None:
                    continue
                sub_heading = (sub[0] or "") if len(sub) > 0 else ""
                paragraphs = sub[1] if len(sub) > 1 else []

                if sub_heading:
                    lines.append(r"\subsection{" + _tex_escape(sub_heading) + "}")
                    lines.append("")

                # Find next unmatched figure and table
                matched_fig = None
                matched_fi = -1
                for fi in range(fig_idx, len(figures)):
                    if fi in used_figs:
                        continue
                    matched_fig = figures[fi]
                    matched_fi = fi
                    break

                matched_tbl = None
                matched_ti = -1
                for ti in range(table_idx, len(tables)):
                    if ti in used_tbls:
                        continue
                    matched_tbl = tables[ti]
                    matched_ti = ti
                    break

                has_both = matched_fig is not None and matched_tbl is not None
                if matched_fig and paragraphs:
                    mid = max(1, (len(paragraphs) + 1) // 2)
                    first_half = paragraphs[:mid]
                    second_half = paragraphs[mid:]
                else:
                    first_half = paragraphs
                    second_half = []

                for para_text in first_half:
                    if isinstance(para_text, str):
                        lines.append(_tex_escape(para_text))
                        lines.append("")
                        lines.append("")

                if matched_fig:
                    used_figs.add(matched_fi)
                    fig_file = matched_fig.get("file") or ""
                    if fig_file:
                        fig_path = os.path.join(img_dir, fig_file)
                        if os.path.exists(fig_path):
                            if has_both and second_half:
                                lines.append(r"\vspace{6pt}")
                            lines.append(r"\begin{figure}[H]")
                            lines.append(r"\centering")
                            lines.append(r"\includegraphics[width=0.75\textwidth]{" + fig_path.replace("\\", "/") + "}")
                            lines.append(r"\caption{" + _tex_escape(_clean_caption(matched_fig.get("caption", ""))) + "}")
                            lines.append(r"\end{figure}")
                            lines.append("")
                            if has_both:
                                lines.append(r"\vspace{18pt}")

                for para_text in second_half:
                    if isinstance(para_text, str):
                        lines.append(_tex_escape(para_text))
                        lines.append("")
                        lines.append("")

                if matched_tbl:
                    used_tbls.add(matched_ti)
                    lines.append(r"\begin{table}[H]")
                    lines.append(r"\centering")
                    lines.append(r"\caption{" + _tex_escape(_clean_caption(matched_tbl.get("caption", ""))) + "}")
                    lines.append(r"\begin{tabular}{" + "c" * len(matched_tbl.get("headers", [])) + "}")
                    lines.append(r"\toprule")
                    lines.append(" & ".join(_tex_escape(h) for h in matched_tbl.get("headers", [])) + r" \\")
                    lines.append(r"\midrule")
                    for row in matched_tbl.get("rows", []):
                        lines.append(" & ".join(_tex_escape(str(c)) for c in row) + r" \\")
                    lines.append(r"\bottomrule")
                    lines.append(r"\end{tabular}")
                    lines.append(r"\end{table}")
                    lines.append("")
        else:
            # Flat paragraphs
            for para_text in content:
                if isinstance(para_text, str):
                    lines.append(_tex_escape(para_text))
                    lines.append("")
                    lines.append("")

    # ── Remaining figures ──
    for fi in range(len(figures)):
        if fi in used_figs:
            continue
        fig_info = figures[fi]
        fig_file = fig_info.get("file") or ""
        if not fig_file:
            continue
        fig_path = os.path.join(img_dir, fig_file)
        if os.path.exists(fig_path):
            lines.append(r"\begin{figure}[H]")
            lines.append(r"\centering")
            lines.append(r"\includegraphics[width=0.75\textwidth]{" + fig_path.replace("\\", "/") + "}")
            lines.append(r"\caption{" + _tex_escape(_clean_caption(fig_info.get("caption", ""))) + "}")
            lines.append(r"\end{figure}")
            lines.append("")

    # ── Remaining tables ──
    for ti in range(len(tables)):
        if ti in used_tbls:
            continue
        tbl_info = tables[ti]
        lines.append(r"\begin{table}[H]")
        lines.append(r"\centering")
        lines.append(r"\caption{" + _tex_escape(_clean_caption(tbl_info.get("caption", ""))) + "}")
        lines.append(r"\begin{tabular}{" + "c" * len(tbl_info.get("headers", [])) + "}")
        lines.append(r"\toprule")
        lines.append(" & ".join(_tex_escape(h) for h in tbl_info.get("headers", [])) + r" \\")
        lines.append(r"\midrule")
        for row in tbl_info.get("rows", []):
            lines.append(" & ".join(_tex_escape(str(c)) for c in row) + r" \\")
        lines.append(r"\bottomrule")
        lines.append(r"\end{tabular}")
        lines.append(r"\end{table}")
        lines.append("")

    lines.append(r"\end{document}")

    tex_content = "\n".join(lines)

    # Write .tex
    tex_dir = os.path.dirname(output_path)
    base_name = os.path.splitext(os.path.basename(output_path))[0]
    tex_path = os.path.join(tex_dir, base_name + ".tex")
    with open(tex_path, "w", encoding="utf-8") as f:
        f.write(tex_content)

    # Compile with xelatex
    compile_out = _compile_latex(tex_path, tex_dir)
    _clean_aux(tex_dir, base_name)

    pdf_path = os.path.join(tex_dir, base_name + ".pdf")
    if not os.path.exists(pdf_path):
        raise RuntimeError(f"PDF 编译失败:\n{compile_out[-3000:]}")
