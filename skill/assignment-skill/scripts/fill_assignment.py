# Assignment Filler Script (Reference)
# ============================================================
# This script demonstrates how to fill content into an existing
# assignment .docx with a table-based layout.
# ============================================================

from docx import Document
from docx.shared import Pt, Inches, Twips, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from lxml import etree
import os, copy

DOC_PATH = r'your_converted.docx'
IMG = r'your_image_directory'
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'

doc = Document(DOC_PATH)

# ============================================================
# BASIC HELPERS
# ============================================================
def rn(p, text, fe='宋体', fa=None, sz=Pt(12), bold=False, color=None):
    r = p.add_run(text); r.font.size = sz; r.bold = bold
    if color: r.font.color.rgb = color
    rPr = r._element.get_or_add_rPr()
    rF = rPr.find(qn('w:rFonts'))
    if rF is None: rF = etree.SubElement(rPr, qn('w:rFonts'))
    fa2 = fa or fe
    for k in ['eastAsia','ascii','hAnsi','cs']:
        rF.set(qn(f'w:{k}'), fa2 if k != 'eastAsia' else fe)

def add_para_to_cell(cell, text='', lh=None, indent=False, bold=False,
                     sz=Pt(12), font_east='宋体', align=None):
    """Add a paragraph to a table cell."""
    p = cell.add_paragraph()
    if align is not None: p.alignment = align
    pp = p.paragraph_format
    if lh: pp.line_spacing = lh
    if indent: pp.first_line_indent = Pt(24)
    if text:
        rn(p, text, font_east, 'Times New Roman', sz, bold)

def add_img_to_cell(cell, filename, w=Inches(4.5)):
    """Add centered image to table cell."""
    path = os.path.join(IMG, filename)
    if not os.path.exists(path): return
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Twips(156)
    p.add_run().add_picture(path, width=w)

def add_caption_to_cell(cell, text):
    """Add figure/table caption (NOT bold, 10.5pt)."""
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Twips(156)
    rn(p, text, sz=Pt(10.5))

def add_formula_to_cell(cell, *elements):
    """Add centered OMath (WPS native) equation to table cell."""
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    omp = etree.SubElement(p._element, '{%s}oMathPara' % M)
    om = etree.SubElement(omp, '{%s}oMath' % M)
    for e in elements:
        om.append(e)


# ============================================================
# OMath EQUATION BUILDING BLOCKS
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

def _Msub(base, sub):
    """Subscript: base_sub."""
    s = etree.Element('{%s}sSub' % M)
    etree.SubElement(s, '{%s}sSubPr' % M)
    se = etree.SubElement(s, '{%s}e' % M); se.append(_M(base))
    sp = etree.SubElement(s, '{%s}sub' % M); sp.append(_M(sub))
    return s

def _Msup(elem):
    """Superscript with empty base (use only when base is implicit)."""
    s = etree.Element('{%s}sSup' % M)
    etree.SubElement(s, '{%s}sSupPr' % M)
    se = etree.SubElement(s, '{%s}e' % M); se.append(_M(''))
    sp = etree.SubElement(s, '{%s}sup' % M); sp.append(_M(elem))
    return s

def _Mrad(*inner):
    """Square root."""
    r = etree.Element('{%s}rad' % M)
    etree.SubElement(r, '{%s}radPr' % M)
    etree.SubElement(r, '{%s}deg' % M)
    e = etree.SubElement(r, '{%s}e' % M)
    for c in inner: e.append(c)
    return r

def _Mnary(sym, sub_text, sup_text):
    """Sum/product n-ary operator with limits."""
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
    for c in inner: e.append(c)
    return d


# ============================================================
# THREE-LINE TABLE INSIDE CELL
# ============================================================
def add_three_line_to_cell(cell, headers, rows, widths=None):
    """Add three-line table inside a table cell using XML."""
    W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    n_c = len(headers)

    # Spacer paragraph
    p = cell.add_paragraph()
    p.paragraph_format.space_before = Twips(156)

    tbl = OxmlElement('w:tbl')
    tP = OxmlElement('w:tblPr')
    jc = OxmlElement('w:jc'); jc.set(qn('w:val'), 'center')
    tP.append(jc)
    bdrs = OxmlElement('w:tblBorders')
    for nm, sz_val in [('top','12'),('bottom','12'),('insideH','4')]:
        el = OxmlElement(f'w:{nm}')
        for a,v in [('val','single'),('sz',sz_val),('space','0'),('color','000000')]:
            el.set(qn(f'w:{a}'), v)
        bdrs.append(el)
    tP.append(bdrs); tbl.append(tP)

    # Grid
    tGrid = OxmlElement('w:tblGrid')
    if widths:
        for w in widths: 
            gc = OxmlElement('w:gridCol'); gc.set(qn('w:w'), str(int(Cm(w)/635)))
            tGrid.append(gc)
    tbl.append(tGrid)

    # Header row
    tr = OxmlElement('w:tr')
    for h in headers:
        tc = OxmlElement('w:tc'); tp = OxmlElement('w:p')
        tpp = OxmlElement('w:pPr'); jc2 = OxmlElement('w:jc')
        jc2.set(qn('w:val'), 'center'); tpp.append(jc2); tp.append(tpp)
        tr_r = OxmlElement('w:r'); tr_rP = OxmlElement('w:rPr')
        tr_b = OxmlElement('w:b'); tr_rP.append(tr_b)
        tr_sz = OxmlElement('w:sz'); tr_sz.set(qn('w:val'), '21'); tr_rP.append(tr_sz)
        tr_rF = OxmlElement('w:rFonts')
        for k, v in [('ascii','Times New Roman'),('hAnsi','Times New Roman'),('eastAsia','宋体')]:
            tr_rF.set(qn(f'w:{k}'), v)
        tr_rP.append(tr_rF); tr_r.append(tr_rP)
        tr_t = OxmlElement('w:t'); tr_t.text = h; tr_r.append(tr_t)
        tp.append(tr_r); tc.append(tp); tr.append(tc)
    tbl.append(tr)

    # Data rows
    for row in rows:
        tr = OxmlElement('w:tr')
        for v in row:
            tc = OxmlElement('w:tc'); tp = OxmlElement('w:p')
            tpp = OxmlElement('w:pPr'); jc2 = OxmlElement('w:jc')
            jc2.set(qn('w:val'), 'center'); tpp.append(jc2); tp.append(tpp)
            tr_r = OxmlElement('w:r'); tr_rP = OxmlElement('w:rPr')
            tr_sz = OxmlElement('w:sz'); tr_sz.set(qn('w:val'), '21'); tr_rP.append(tr_sz)
            tr_rF = OxmlElement('w:rFonts')
            for k, v in [('ascii','Times New Roman'),('hAnsi','Times New Roman'),('eastAsia','宋体')]:
                tr_rF.set(qn(f'w:{k}'), v)
            tr_rP.append(tr_rF); tr_r.append(tr_rP)
            tr_t = OxmlElement('w:t'); tr_t.text = str(v); tr_r.append(tr_t)
            tp.append(tr_r); tc.append(tp); tr.append(tc)
        tbl.append(tr)

    cell._element.append(tbl)

    p2 = cell.add_paragraph()
    p2.paragraph_format.space_after = Twips(156)


# ============================================================
# EXAMPLE: Fill a section
# ============================================================
if __name__ == '__main__':
    # --- Clear and fill Table 1 (实验目的) ---
    t1_cell = doc.tables[1].rows[0].cells[1]
    for p in t1_cell.paragraphs:
        p.clear()

    add_para_to_cell(t1_cell, '1. 目的说明第一段。', lh=1.5, indent=True)
    add_para_to_cell(t1_cell, '2. 目的说明第二段。', lh=1.5, indent=True)

    add_para_to_cell(t2_cell, '1. 时间序列分解模型包括加法和乘法两种形式：', lh=1.5)
    # Additive: Y_t = T_t + S_t + R_t
    add_formula_to_cell(t2_cell,
        _M('Y'), _Msub('t', ''), _M(' = T'), _Msub('t', ''),
        _M(' + S'), _Msub('t', ''), _M(' + R'), _Msub('t', ''))
    # Multiplicative: Y_t = T_t × S_t × R_t
    add_formula_to_cell(t2_cell,
        _M('Y'), _Msub('t', ''), _M(' = T'), _Msub('t', ''),
        _M(' \u00D7 S'), _Msub('t', ''), _M(' \u00D7 R'), _Msub('t', ''))
    add_para_to_cell(t2_cell, '乘积模型适用于季节波动幅度随趋势增大的序列。', lh=1.5)

    # --- Clear and fill Table 3 (实验结果分析) ---
    t3_cell = doc.tables[3].rows[0].cells[1]
    for p in t3_cell.paragraphs:
        p.clear()

    add_para_to_cell(t3_cell, '3.1 数据探索', bold=True, font_east='黑体', sz=Pt(12))
    add_para_to_cell(t3_cell, '分析文本...', lh=1.5, indent=True)
    add_img_to_cell(t3_cell, 'figure1.png', Inches(4.2))
    add_caption_to_cell(t3_cell, '图1  图表标题')

    add_para_to_cell(t3_cell, '表1  模型对比', align=WD_ALIGN_PARAGRAPH.CENTER, sz=Pt(10.5))
    add_three_line_to_cell(t3_cell,
        ['模型', 'RMSE', 'AIC'],
        [['Model A', '10.5', '1200'], ['Model B', '15.2', '1250']],
        widths=[3, 3, 3])

    doc.save(DOC_PATH)
    print(f'Saved: {DOC_PATH}')
