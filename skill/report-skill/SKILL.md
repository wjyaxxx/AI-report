# Report Skill — 三阶段通用报告生成

Generate a fully-formatted academic report (`.docx`) from any problem document, using a three-phase workflow: analyze → code → document.

## Trigger

Use this skill when the user asks to:
- Generate a report based on a problem/question document
- Create a course/graduation paper from problem data
- "解题并生成报告" "按格式生成报告" "写结课报告"

---

## Workflow (3 Phases)

### Phase 1: General Problem Analysis

**Goal**: Understand what the document contains and what needs to be done. Works for ANY document type.

**Steps**:

1. Read the problem document (`.docx` or `.doc`, convert if needed)
2. Read the template document (if provided) to understand formatting expectations
3. Analyze the document content:
   - What is the document's purpose and domain?
   - What problems, questions, or tasks does it pose?
   - What data (tables, numbers, descriptions) is available?
   - What methods are needed to solve the problems?
   - What formatting or structural requirements exist?
4. Produce a **free-text analysis report** summarizing all findings

**Output**: A plain-text analysis report that Phase 2 will use to write code.

**Example analysis prompt** (to LLM):
```
你是通用文档分析专家。通读以下文档，输出一份全面的分析报告：
- 概括文档的整体内容和目的
- 识别所有问题、任务或要求
- 提取关键数据和数值
- 判断需要用什么方法来处理
- 指出格式要求或排版约束

文档：[document text here]
```

---

### Phase 2: Solution Implementation

**Goal**: Based on the Phase 1 analysis, write and execute code that solves all identified problems.

**Steps**:

1. Read the Phase 1 analysis report
2. Choose appropriate tools (default R, unless document specifies otherwise)
3. Write code that:
   - Implements the identified methods/models
   - Handles the data extracted in Phase 1
   - Generates publication-quality figures (PNG, 150+ DPI)
   - **Do NOT use `main=` titles** — captions go in the docx
   - Set `par(mar=c(4.5,4.5,2,4.5), mgp=c(3,1,0))` for clean margins
   - Use colorblind-friendly colors (`#0072B2`, `#D55E00`)
   - Print key results: `cat("RESULT: name=value\n")`
   - Print figure confirmations: `cat("figX done\n")`
   - Save figures to `IMG` directory: `png(file.path(IMG, "figN.png"), ...)`
4. Execute the code
5. Collect output: figures (PNG), console output (stdout), result values

**Code generation prompt** (to LLM):
```
你是通用数据分析与计算专家。根据以下分析报告，编写完整的代码来解决问题。

【输出规则】
1. 只输出纯代码，不解释
2. 图片：png(file.path(IMG, "figN.png"), width=10, height=6, units="in", res=150)
3. 禁止设置 IMG 变量，直接用 file.path(IMG, "figN.png")
4. 颜色 #0072B2(蓝) / #D55E00(橙)，不用 main= 标题
5. 每张图后 cat("figX done\n")
6. 关键结果 cat("RESULT: name=value\n")
7. 根据分析报告自由编写，不局限于特定模板

分析报告：[Phase 1 output]
文档原文：[document text]
```

---

### Phase 3: Report Building

**Goal**: Based on Phase 1 analysis + Phase 2 results, build the final DOCX report.

**Steps**:

1. Read the template document (preserve cover page structure)
2. **Do NOT modify the template cover page.** Only replace content after the title.
3. Determine document structure from Phase 1 analysis (section names are NOT fixed — they depend on the actual content)
4. Write body text incorporating Phase 2 results
5. Insert figures with captions
6. Insert three-line tables with data from Phase 2
7. Insert OMath equations where needed
8. Format according to academic standards

**Document structure guidelines** (flexible, based on content):
- Cover page (from template)
- Abstract + Keywords
- Introduction / Background
- Methods / Model sections (as needed)
- Results / Analysis sections (as needed)
- Conclusion / Discussion
- References

---

## Key Formatting Rules

| Element | Font | Size | Style |
|---------|------|------|-------|
| Cover info | 仿宋_GB2312 | 15pt | Bold, underlined values |
| Abstract label "摘要：" | 黑体 | 12pt | Bold, green (#00B050) |
| Keywords label | 黑体 | 12pt | Bold |
| Chapter heading (一级) | 黑体 | 16pt | Bold, left-aligned |
| Sub-heading (二级) | 黑体/TNR | 14pt | Bold, left-aligned |
| Body text | 宋体/TNR | 12pt(小四) | 1.5x spacing, first-line indent 2 chars, justified |
| Figure caption | 宋体 | 10.5pt(五号) | Centered, **NOT bold**, BELOW figure |
| Table caption | 宋体 | 10.5pt(五号) | Centered, **NOT bold**, ABOVE table |
| Reference number | 宋体/TNR | 12pt | Bold |
| Reference text | 宋体/TNR | 12pt | Normal |

---

## Equations — OMath (WPS/Word Native)

Equations MUST be created as OMath XML elements — NOT PNG images and NOT plain text.

Use the OMath builder functions:

```python
from lxml import etree
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'

def _M(text):
    """Math text run"""
    r = etree.Element('{%s}r' % M)
    rp = etree.SubElement(r, '{%s}rPr' % M)
    etree.SubElement(rp, '{%s}nor' % M)
    etree.SubElement(r, '{%s}t' % M).text = text
    return r

def _Mf(num, den):
    """Fraction num/den"""
    f = etree.Element('{%s}f' % M)
    etree.SubElement(f, '{%s}fPr' % M)
    for tag, text in [('num', num), ('den', den)]:
        e = etree.SubElement(f, '{%s}%s' % (M, tag))
        e.append(_M(text))
    return f

def _Mrad(*inner):
    """Square root"""
    r = etree.Element('{%s}rad' % M)
    etree.SubElement(r, '{%s}radPr' % M)
    etree.SubElement(r, '{%s}deg' % M)
    e = etree.SubElement(r, '{%s}e' % M)
    for c in inner: e.append(c)
    return r

def _Msub(base, sub):
    """Subscript"""
    s = etree.Element('{%s}sSub' % M)
    etree.SubElement(s, '{%s}sSubPr' % M)
    se = etree.SubElement(s, '{%s}e' % M); se.append(_M(base))
    sp = etree.SubElement(s, '{%s}sub' % M); sp.append(_M(sub))
    return s

def _Mnary(sym, sub_text, sup_text):
    """Sum/product operator"""
    n = etree.Element('{%s}nary' % M)
    np = etree.SubElement(n, '{%s}naryPr' % M)
    etree.SubElement(np, '{%s}chr' % M).set('{%s}val' % M, sym)
    se = etree.SubElement(n, '{%s}sub' % M); se.append(_M(sub_text))
    sp = etree.SubElement(n, '{%s}sup' % M); sp.append(_M(sup_text))
    ee = etree.SubElement(n, '{%s}e' % M); ee.append(_M(''))
    return n

def _Mparen(*inner):
    """Parentheses"""
    d = etree.Element('{%s}d' % M)
    dp = etree.SubElement(d, '{%s}dPr' % M)
    etree.SubElement(dp, '{%s}begChr' % M).set('{%s}val' % M, '(')
    etree.SubElement(dp, '{%s}endChr' % M).set('{%s}val' % M, ')')
    e = etree.SubElement(d, '{%s}e' % M)
    for c in inner: e.append(c)
    return d

def omath_para(doc, *elements):
    """Insert OMath equation paragraph at current cursor position."""
    p = doc.add_paragraph()
    p.alignment = 1  # center
    omp = etree.SubElement(p._element, '{%s}oMathPara' % M)
    om = etree.SubElement(omp, '{%s}oMath' % M)
    for elem in elements:
        om.append(elem)
```

**CRITICAL rules for equations:**
- Use **Unicode characters** for Greek letters: `\u03B1`=α, `\u03B2`=β, `\u03B4`=δ, `\u03B3`=γ, `\u03B5`=ε
- Use **Unicode `²`** (`\u00B2`) for superscripts — do NOT use OMath `<m:sSup>` with empty base
- Use `_Msub` for proper subscripts (e.g., ŷᵢ, yᵢ)
- Use `_Mf` for fractions (e.g., dx/dt, 1/n)
- Use `_Mrad` for square roots
- Use `_Mnary` for sum (Σ) with limits
- Equations should appear at the correct position in text flow

---

## Three-line Tables (三线表)

A three-line table has:
- **Top border**: thick (1pt, sz=12)
- **Header separator**: thin (0.5pt, sz=4)
- **Bottom border**: thick (1pt, sz=12)
- **No vertical lines anywhere**

```python
def sanxian_table(doc, headers, rows_data, col_widths=None):
    """Three-line table with thick top/bottom, thin header separator."""
    # See scripts/build_report.py for full implementation
```

---

## Cover Page

**Do NOT modify the template cover page.** Open the template, find the paragraph containing the title placeholder, set it to the actual report title. The original cover content (score table, logo, info lines, notes) must stay untouched.

---

## Figure Placement

```
FIGURE (centered, 段前0.5行)
CAPTION (centered, 宋体10.5pt, NOT bold, 段后0.5行)
```

Caption format: `图X  Description`

---

## Files

| File | Purpose |
|------|---------|
| `scripts/build_report.py` | Reference for OMath functions and build workflow |
| `scripts/solve.R` | Reference for R analysis pattern |

---

## Dependencies

- Python: `python-docx`, `lxml`
- R: as needed by the problem (no fixed package list)
- Template: `.docx` file with standard academic formatting
