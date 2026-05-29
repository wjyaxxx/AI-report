# Assignment Skill — 作业解题与表格化报告生成

Generate a filled assignment report from a `.doc` problem document, preserving the original table-based layout, using R analysis and inline images.

## Trigger

Use when the user:
- Has a `.doc` assignment/problem file that needs to be solved and submitted
- The assignment uses a table-based layout (section title in left column, content in right column)
- Wants R-based data analysis with figures embedded in the report

## Workflow

### Step 1: Convert .doc to .docx

The problem document is usually in old `.doc` format. Convert to `.docx` **without changing format**:

```python
import pythoncom, win32com.client
pythoncom.CoInitialize()
word = win32com.client.Dispatch("Word.Application")
word.Visible = False
doc = word.Documents.Open(src_path)
doc.SaveAs2(dst_path, FileFormat=16)  # 16 = wdFormatXMLDocument
doc.Close()
word.Quit()
pythoncom.CoUninitialize()
```

**IMPORTANT**: Do NOT rebuild the document from scratch. The original format must be preserved exactly.

### Step 2: Read the Converted Document

Analyze the structure:
- What paragraphs exist (cover page info)
- How many tables and what they contain
- Which table cell holds each section's content

```python
from docx import Document
doc = Document(converted_path)
for i, p in enumerate(doc.paragraphs): print(f'P{i}: {p.text[:80]}')
for ti, tbl in enumerate(doc.tables):
    for ri, row in enumerate(tbl.rows):
        for ci, cell in enumerate(row.cells):
            print(f'T{ti}[{ri},{ci}]: {cell.text[:50]}')
```

### Step 3: Write and Run R Analysis

Write an R script that solves the problems:
- Use appropriate statistical methods
- Generate publication-quality PNG figures (150 DPI)
- **No `main=` titles** — captions go in the docx
- Use `par(mar=c(4.5,4.5,2,4.5), mgp=c(3,1,0))` for clean margins
- Color scheme: `#0072B2` (blue) and `#D55E00` (orange)

Run with: `Rscript analysis.R`

### Step 4: Fill Content into Table Cells

Content goes **into existing table cells**, not as new paragraphs. Use these helper functions:

```python
def rn(p, text, fe='宋体', fa=None, sz=Pt(12), bold=False, color=None):
    """Add a formatted run to a paragraph."""

def add_para_to_cell(cell, text='', lh=None, indent=False, bold=False, sz=Pt(12)):
    """Add a text paragraph inside a table cell."""
    p = cell.add_paragraph()
    p.paragraph_format.line_spacing = lh
    if indent: p.paragraph_format.first_line_indent = Pt(24)
    if text: rn(p, text, sz=sz, bold=bold)

def add_img_to_cell(cell, filename, w=Inches(4.5)):
    """Add an image inside a table cell."""
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Twips(156)
    p.add_run().add_picture(os.path.join(IMG_DIR, filename), width=w)

def add_caption_to_cell(cell, text):
    """Add figure caption below image in table cell."""
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Twips(156)
    rn(p, text, sz=Pt(10.5))  # 五号, NOT bold

def add_formula_to_cell(cell, *elements):
    """Add an OMath (WPS native) equation to a table cell."""
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
    omp = etree.SubElement(p._element, '{%s}oMathPara' % M)
    om = etree.SubElement(omp, '{%s}oMath' % M)
    for e in elements: om.append(e)

def add_three_line_to_cell(cell, headers, rows, widths=None):
    """Add a three-line table inside a table cell."""
    # See scripts/fill_assignment.py for full implementation
```

#### OMath Equation Building Blocks

Equations use WPS/Word native OMath format. Build elements with these helpers:

```python
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'

def _M(text):
    """Math text run"""
    r = etree.Element('{%s}r' % M); rp = etree.SubElement(r, '{%s}rPr' % M)
    etree.SubElement(rp, '{%s}nor' % M)
    etree.SubElement(r, '{%s}t' % M).text = text; return r

def _Mf(num, den):
    """Fraction: num/den"""
    f = etree.Element('{%s}f' % M); etree.SubElement(f, '{%s}fPr' % M)
    for tag, text in [('num', num), ('den', den)]:
        e = etree.SubElement(f, '{%s}%s' % (M, tag)); e.append(_M(text))
    return f

def _Msub(base, sub):
    """Subscript: base_sub"""
    s = etree.Element('{%s}sSub' % M); etree.SubElement(s, '{%s}sSubPr' % M)
    se = etree.SubElement(s, '{%s}e' % M); se.append(_M(base))
    sp = etree.SubElement(s, '{%s}sub' % M); sp.append(_M(sub)); return s

def _Msup(elem):
    """Superscript: x^elem"""
    s = etree.Element('{%s}sSup' % M); etree.SubElement(s, '{%s}sSupPr' % M)
    se = etree.SubElement(s, '{%s}e' % M); se.append(_M(''))
    sp = etree.SubElement(s, '{%s}sup' % M); sp.append(_M(elem)); return s

def _Mrad(*inner):
    """Square root"""
    r = etree.Element('{%s}rad' % M); etree.SubElement(r, '{%s}radPr' % M)
    etree.SubElement(r, '{%s}deg' % M); e = etree.SubElement(r, '{%s}e' % M)
    for c in inner: e.append(c); return r

def _Mnary(sym, sub, sup):
    """Sum/product operator"""
    n = etree.Element('{%s}nary' % M); np = etree.SubElement(n, '{%s}naryPr' % M)
    etree.SubElement(np, '{%s}chr' % M).set('{%s}val' % M, sym)
    se = etree.SubElement(n, '{%s}sub' % M); se.append(_M(sub))
    sp = etree.SubElement(n, '{%s}sup' % M); sp.append(_M(sup))
    ee = etree.SubElement(n, '{%s}e' % M); ee.append(_M('')); return n

def _Mparen(*inner):
    """Parentheses ( )"""
    d = etree.Element('{%s}d' % M); dp = etree.SubElement(d, '{%s}dPr' % M)
    etree.SubElement(dp, '{%s}begChr' % M).set('{%s}val' % M, '(')
    etree.SubElement(dp, '{%s}endChr' % M).set('{%s}val' % M, ')')
    e = etree.SubElement(d, '{%s}e' % M)
    for c in inner: e.append(c); return d
```

**Usage example** — additive vs multiplicative decomposition:

```python
# Y_t = T_t + S_t + R_t  (additive)
add_formula_to_cell(cell,
    _M('Y'), _Msub('t',''), _M(' = T'), _Msub('t',''),
    _M(' + S'), _Msub('t',''), _M(' + R'), _Msub('t',''))

# Y_t = T_t × S_t × R_t  (multiplicative)
add_formula_to_cell(cell,
    _M('Y'), _Msub('t',''), _M(' = T'), _Msub('t',''),
    _M(' \u00D7 S'), _Msub('t',''), _M(' \u00D7 R'), _Msub('t',''))
```

**CRITICAL rules:**
- Use **Unicode** for Greek letters: `\u03B1`=α, `\u03B2`=β, `\u03B4`=δ, `\u03B3`=γ, `\u03B5`=ε
- Use **Unicode `\u00B2`** for superscript ² — do NOT use OMath `<m:sSup>` with empty base
- Equations must be centered
- Place equations BETWEEN body text paragraphs in the cell

### Step 5: Section-by-Section Filling

For each section in the document:

1. **实验目的** → Table cell: purpose text paragraphs
2. **实验环境/原理** → Table cells: environment + theory text
3. **实验结果分析** → Table cell: analysis text + figures + captions + three-line comparison tables
4. **总结及心得** → Table cell: conclusion paragraphs

### Step 6: Figure Placement

Inside table cells:
```
PARAGRAPH (analysis text)
IMAGE (centered, 段前0.5行)
CAPTION (centered, 宋体10.5pt, 段后0.5行)
NEXT PARAGRAPH (continuing text)
```

### Key Formatting Rules

| Element | Font | Size | Style |
|---------|------|------|-------|
| Section heading in left cell | (preserved from original) | — | — |
| Body text in right cell | 宋体 | 12pt | 1.5x spacing |
| Figure caption | 宋体 | 10.5pt(五号) | Centered, NOT bold |
| Table caption | 宋体 | 10.5pt | Centered |
| Three-line table | 宋体/TNR | 10.5pt | Header bold, data normal |

## Common Pitfalls

- **Do NOT use `doc.add_paragraph()` for content** — content goes into EXISTING table cells
- **Do NOT rebuild the document** — preserve the original .doc structure
- **Clear existing cell content first** — use `cell.paragraphs[0].clear()` then add new paragraphs
- **Images inside cells** — use `cell.add_paragraph()` then `p.add_run().add_picture()`
- **Tables inside cells** — use XML manipulation (see `add_three_line_to_cell`)

## Files

| File | Purpose |
|------|---------|
| `scripts/fill_assignment.py` | Reference: fill content into table cells |
| `scripts/time_series_analysis.R` | Reference: R analysis pattern |

## Dependencies

- Python: `python-docx`, `lxml`, `pywin32` (for .doc conversion)
- R: `forecast`, `tseries`
- Microsoft Word or WPS Office (for COM automation)
