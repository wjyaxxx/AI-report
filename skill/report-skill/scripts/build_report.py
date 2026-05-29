# Report Builder Script (Reference)
# ============================================================
# This script provides the core functions for building academic reports.
# Copy this file and customize the `REPORT CONTENT` section.
# ============================================================

from docx import Document
from docx.shared import Pt, Inches, RGBColor, Twips
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from lxml import etree
from docx.oxml import OxmlElement
import os

M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'

# ============================================================
# OMath (WPS/Word native equation) builders
# ============================================================
def _M(text):
    """Math text run."""
    r = etree.Element('{%s}r' % M)
    rp = etree.SubElement(r, '{%s}rPr' % M)
    etree.SubElement(rp, '{%s}nor' % M)
    etree.SubElement(r, '{%s}t' % M).text = text
    return r

def _Mf(num, den):
    """Fraction: num/den."""
    f = etree.Element('{%s}f' % M)
    etree.SubElement(f, '{%s}fPr' % M)
    for tag, text in [('num', num), ('den', den)]:
        e = etree.SubElement(f, '{%s}%s' % (M, tag))
        e.append(_M(text))
    return f

def _Mrad(*inner):
    """Square root wrapping inner elements."""
    r = etree.Element('{%s}rad' % M)
    etree.SubElement(r, '{%s}radPr' % M)
    etree.SubElement(r, '{%s}deg' % M)
    e = etree.SubElement(r, '{%s}e' % M)
    for c in inner:
        e.append(c)
    return r

def _Msub(base, sub):
    """Subscript: base_sub."""
    s = etree.Element('{%s}sSub' % M)
    etree.SubElement(s, '{%s}sSubPr' % M)
    se = etree.SubElement(s, '{%s}e' % M)
    se.append(_M(base))
    sp = etree.SubElement(s, '{%s}sub' % M)
    sp.append(_M(sub))
    return s

def _Mnary(sym, sub_text, sup_text):
    """Sum/product n-ary operator."""
    n = etree.Element('{%s}nary' % M)
    np = etree.SubElement(n, '{%s}naryPr' % M)
    etree.SubElement(np, '{%s}chr' % M).set('{%s}val' % M, sym)
    se = etree.SubElement(n, '{%s}sub' % M); se.append(_M(sub_text))
    sp = etree.SubElement(n, '{%s}sup' % M); sp.append(_M(sup_text))
    ee = etree.SubElement(n, '{%s}e' % M); ee.append(_M(''))
    return n

def _Mparen(*inner):
    """Parentheses ( )."""
    d = etree.Element('{%s}d' % M)
    dp = etree.SubElement(d, '{%s}dPr' % M)
    etree.SubElement(dp, '{%s}begChr' % M).set('{%s}val' % M, '(')
    etree.SubElement(dp, '{%s}endChr' % M).set('{%s}val' % M, ')')
    e = etree.SubElement(d, '{%s}e' % M)
    for c in inner:
        e.append(c)
    return d

def omath_para(doc, *elements):
    """Insert centered OMath equation paragraph at current position."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    omp = etree.SubElement(p._element, '{%s}oMathPara' % M)
    om = etree.SubElement(omp, '{%s}oMath' % M)
    for elem in elements:
        om.append(elem)

# ============================================================
# Three-line table (三线表)
# ============================================================
def sanxian_table(doc, headers, rows_data, col_widths=None):
    """
    Create a three-line table.
    - Thick top/bottom borders (sz=12, 1pt)
    - Thin header separator (sz=4, 0.5pt)
    - No vertical lines
    """
    n_rows = len(rows_data) + 1
    n_cols = len(headers)
    tbl = doc.add_table(rows=n_rows, cols=n_cols)
    tbl.alignment = 1  # center
    tbl.autofit = True

    tblPr = tbl._element.find(qn('w:tblPr'))
    if tblPr is None:
        tblPr = OxmlElement('w:tblPr')
        tbl._element.insert(0, tblPr)

    existing = tblPr.find(qn('w:tblBorders'))
    if existing is not None:
        tblPr.remove(existing)

    borders = OxmlElement('w:tblBorders')

    top = OxmlElement('w:top')
    top.set(qn('w:val'), 'single')
    top.set(qn('w:sz'), '12')
    top.set(qn('w:space'), '0')
    top.set(qn('w:color'), '000000')
    borders.append(top)

    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '12')
    bottom.set(qn('w:space'), '0')
    bottom.set(qn('w:color'), '000000')
    borders.append(bottom)

    insideH = OxmlElement('w:insideH')
    insideH.set(qn('w:val'), 'single')
    insideH.set(qn('w:sz'), '4')
    insideH.set(qn('w:space'), '0')
    insideH.set(qn('w:color'), '000000')
    borders.append(insideH)

    tblPr.append(borders)

    if col_widths:
        from docx.shared import Cm
        for i, w in enumerate(col_widths):
            tbl.columns[i].width = Cm(w)

    for ci, h in enumerate(headers):
        cell = tbl.rows[0].cells[ci]
        cell.text = ''
        pp = cell.paragraphs[0]
        pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = pp.add_run(h)
        r.bold = True
        r.font.size = Pt(10.5)
        r.font.name = 'Times New Roman'
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

    for ri, row_vals in enumerate(rows_data):
        for ci, val in enumerate(row_vals):
            cell = tbl.rows[ri + 1].cells[ci]
            cell.text = ''
            pp = cell.paragraphs[0]
            pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = pp.add_run(str(val))
            r.font.size = Pt(10.5)
            r.font.name = 'Times New Roman'
            r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

    return tbl


# ============================================================
# Body content helpers
# ============================================================
def rn(p, text, fe='宋体', fa=None, sz=Pt(12), bold=False, color=None):
    """Add run with east-asian font support."""
    r = p.add_run(text)
    r.font.size = sz
    r.bold = bold
    if color:
        r.font.color.rgb = color
    rPr = r._element.get_or_add_rPr()
    rF = rPr.find(qn('w:rFonts'))
    if rF is None:
        rF = etree.SubElement(rPr, qn('w:rFonts'))
    fa2 = fa or fe
    for k in ['eastAsia', 'ascii', 'hAnsi', 'cs']:
        rF.set(qn(f'w:{k}'), fa2 if k != 'eastAsia' else fe)
    return r

def ap(doc, align=None, sb=0, sa=0, lh=None, ind=False):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    pp = p.paragraph_format
    pp.space_before = sb if isinstance(sb, int) else sb
    pp.space_after = sa if isinstance(sa, int) else sa
    if lh:
        pp.line_spacing = lh
    if ind:
        pp.first_line_indent = Pt(24)
    return p

def h1(doc, text):
    """一级标题: 黑体16pt bold, left-aligned."""
    p = ap(doc, WD_ALIGN_PARAGRAPH.LEFT, Twips(468), Twips(468))
    p.paragraph_format.keep_with_next = True
    rn(p, text, '黑体', '黑体', Pt(16), bold=True)

def h2(doc, text):
    """二级标题: 黑体14pt bold, left-aligned, TNR for english."""
    p = ap(doc, WD_ALIGN_PARAGRAPH.LEFT, Twips(312), Twips(312))
    p.paragraph_format.keep_with_next = True
    rn(p, text, '黑体', 'Times New Roman', Pt(14), bold=True)

def bd(doc, text):
    """正文: 宋体12pt, justified, 1.5x, first-line indent."""
    p = ap(doc, WD_ALIGN_PARAGRAPH.JUSTIFY, 0, 0, 1.5, True)
    rn(p, text, '宋体', 'Times New Roman', Pt(12))

def fig(doc, filename, caption, img_dir, w=Inches(5.2)):
    """Figure with caption BELOW, NOT bold."""
    path = os.path.join(img_dir, filename)
    if not os.path.exists(path):
        print(f'MISSING: {filename}')
        return
    p = ap(doc, WD_ALIGN_PARAGRAPH.CENTER, Twips(156), 0)
    p.add_run().add_picture(path, width=w)
    p = ap(doc, WD_ALIGN_PARAGRAPH.CENTER, 0, Twips(156))
    rn(p, caption, '宋体', sz=Pt(10.5))

def tc(doc, text):
    """Table caption ABOVE table, NOT bold, 五号."""
    p = ap(doc, WD_ALIGN_PARAGRAPH.CENTER, Twips(156), Twips(156))
    rn(p, text, '宋体', sz=Pt(10.5))


# ============================================================
# MAIN: Open template, preserve cover, build report
# ============================================================
def build_report(template_path, output_path, img_dir, title_text):
    """
    Build a report from a template.
    
    Args:
        template_path: Path to the template .docx (cover preserved)
        output_path: Where to save the output
        img_dir: Directory containing analysis figures
        title_text: The report title (replaces "题目" in template)
    """
    doc = Document(template_path)
    body = doc.element.body

    # Find and preserve cover up to "题目"
    cut_after = -1
    for i, child in enumerate(list(body)):
        if child.tag == qn('w:p'):
            texts = child.findall('.//' + qn('w:t'))
            full = ''.join(t.text or '' for t in texts)
            if '题目' in full:
                cut_after = i
                for t_elem in child.findall('.//' + qn('w:t')):
                    if t_elem.text and '题目' in t_elem.text:
                        t_elem.text = t_elem.text.replace('题目', title_text)
                break

    if cut_after == -1:
        raise ValueError("'题目' not found in template")

    items = list(body)
    sectPr_elems = [c for c in items if c.tag == qn('w:sectPr')]
    for i in range(len(items) - 1, cut_after, -1):
        if items[i].tag != qn('w:sectPr'):
            body.remove(items[i])
    for sp in sectPr_elems:
        body.append(sp)

    print(f"Cover preserved. Ready to add content.")
    return doc


# ============================================================
# REPORT CONTENT — customize below for your specific report
# ============================================================
if __name__ == '__main__':
    TEMPLATE = r'your_template.docx'
    OUTPUT = r'your_output.docx'
    IMG = r'your_image_dir'
    TITLE = 'Your Report Title'

    doc = build_report(TEMPLATE, OUTPUT, IMG, TITLE)

    # === Abstract ===
    doc.add_page_break()
    p = ap(doc, ind=True)
    p.paragraph_format.space_before = Twips(312)
    p.paragraph_format.space_after = Twips(312)
    rn(p, '摘  要：', '黑体', sz=Pt(12), bold=True, color=RGBColor(0, 176, 80))
    rn(p, 'Your abstract text here...', '宋体', sz=Pt(12))

    p = ap(doc, ind=True)
    p.paragraph_format.space_before = Twips(156)
    rn(p, '关键词：', '黑体', sz=Pt(12), bold=True)
    rn(p, 'keyword1  keyword2  keyword3', '宋体', 'Times New Roman', Pt(12))

    # === TOC ===
    doc.add_page_break()
    p = ap(doc, WD_ALIGN_PARAGRAPH.CENTER, Twips(800), Twips(400))
    rn(p, '目  录', '黑体', sz=Pt(15), bold=True)
    doc.add_paragraph()
    for item, pg in [('1  引言', '1'), ('参考文献', '10')]:
        p = ap(doc, lh=1.5)
        rn(p, f'{item}{"."" * max(2, 38 - len(item))}{pg}', '宋体', 'Times New Roman', Pt(12))

    # === Chapter 1 ===
    doc.add_page_break()
    h1(doc, '1 引言')
    h2(doc, '1.1 背景')
    bd(doc, 'Your body text here...')

    # === Example equation ===
    bd(doc, 'The model is described by:')
    omath_para(doc, _Mf('dx', 'dt'), _M(' = \u03B1x - \u03B2xy'))
    omath_para(doc, _Mf('dy', 'dt'), _M(' = \u03B4xy - \u03B3y'), _M(' - \u03B5y\u00B2'))

    # === Example three-line table ===
    tc(doc, '表X-X  Example Table')
    sanxian_table(doc, ['Col1', 'Col2', 'Col3'],
                  [['a', 'b', 'c'], ['d', 'e', 'f']],
                  col_widths=[4, 4, 4])

    # === Example figure ===
    bd(doc, 'The results are shown below:')
    fig(doc, 'example.png', '图X-X  Example Figure', IMG)

    # === References ===
    doc.add_page_break()
    p = ap(doc, WD_ALIGN_PARAGRAPH.CENTER, Twips(800), Twips(400))
    rn(p, '参考文献', '黑体', sz=Pt(15), bold=True)
    for i, ref in enumerate(['Reference 1', 'Reference 2'], 1):
        p = ap(doc)
        rn(p, f'[{i}] ', '宋体', 'Times New Roman', Pt(12), bold=True)
        rn(p, ref, '宋体', 'Times New Roman', Pt(12))

    doc.save(OUTPUT)
    print(f'Saved: {OUTPUT}')
