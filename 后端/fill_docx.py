"""
fill_docx.py — Fill homework answers into original DOCX template
==================================================================
"""

import os
from docx import Document
from docx.shared import Pt, Inches, Cm
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


def _add_text_para(doc, text, bold=False, font_size=12, alignment=None):
    """Add a paragraph to the end of the document, return (paragraph, xml_element)."""
    para = doc.add_paragraph()
    if alignment is not None:
        para.alignment = alignment
    run = para.add_run(text)
    run.font.size = Pt(font_size)
    run.font.name = "宋体"
    run.bold = bold
    # Set East-Asian font
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:eastAsia"), "宋体")
    return para


def _add_image_para(doc, img_path, width_inches=5.0, caption=""):
    """Add an image paragraph (centered) and its caption."""
    para = doc.add_paragraph()
    para.alignment = 1  # center
    run = para.add_run()
    run.add_picture(img_path, width=Inches(width_inches))
    
    if caption:
        cap = doc.add_paragraph()
        cap.alignment = 1
        cap_run = cap.add_run(caption)
        cap_run.font.size = Pt(9)
        cap_run.font.name = "宋体"
    return para


def _move_after(reference_para, new_para):
    """Move new_para's XML element to right after reference_para's element."""
    ref_elem = reference_para._element
    new_elem = new_para._element
    ref_elem.addnext(new_elem)


def fill_docx(original_path: str, output_path: str, content: dict, img_dir: str):
    """Fill LLM answers into the original DOCX."""
    doc = Document(original_path)
    sections = content.get("sections", [])
    
    # Step 1: Build a map from heading text to paragraph index
    para_texts = [p.text.strip() for p in doc.paragraphs]
    
    # Find all H1 headings and their positions
    h1_info = []  # (h1_text, para_idx, subs)
    for h1_title, sub_sections in sections:
        found = False
        for i, t in enumerate(para_texts):
            if t == h1_title or (h1_title in t and len(t) <= len(h1_title) + 5):
                h1_info.append((h1_title, i, sub_sections))
                found = True
                break
        if not found:
            # Heading not found in doc — add at end
            h1_info.append((h1_title, len(doc.paragraphs) - 1, sub_sections))
    
    # Sort H1 by position in document
    h1_info.sort(key=lambda x: x[1])
    
    # Step 2: For each H1, insert H2 + paragraphs after the heading
    # Process in reverse order so XML reordering works correctly
    for h1_title, para_idx, sub_sections in reversed(h1_info):
        ref_para = doc.paragraphs[para_idx]
        
        # Collect all content to insert (in forward order)
        inserts = []  # list of xml elements to insert in order
        for h2_text, paragraphs in sub_sections:
            # H2 heading
            h2_para = _add_text_para(doc, h2_text, bold=True, font_size=14)
            inserts.append(h2_para)
            
            # Paragraphs/images
            for p_text in paragraphs:
                if p_text.startswith("[图片:") and p_text.endswith("]"):
                    img_name = p_text[4:-1]
                    img_path = os.path.join(img_dir, img_name)
                    if os.path.exists(img_path):
                        img_para = _add_image_para(doc, img_path, 5.0)
                        inserts.append(img_para)
                elif p_text.strip():
                    txt_para = _add_text_para(doc, p_text, font_size=12)
                    inserts.append(txt_para)
        
        # Move insert elements after ref_para, in reverse order
        # (each addnext places before previous insertions)
        prev = ref_para
        for ins in inserts:
            _move_after(prev, ins)
            prev = ins
    
    # Step 3: Insert standalone figures at their anchor positions
    fig_by_anchor = {}
    for f in content.get("figures", []):
        anchor = f.get("anchor", "")
        if anchor:
            fig_by_anchor[anchor] = f
    
    for i, para in enumerate(doc.paragraphs):
        ptext = para.text.strip()
        for anchor, fig_item in fig_by_anchor.items():
            if anchor in ptext:
                img_name = fig_item.get("file", "")
                img_path = os.path.join(img_dir, img_name)
                if os.path.exists(img_path):
                    img_para = _add_image_para(doc, img_path, 5.0,
                                               caption=fig_item.get("caption", ""))
                    _move_after(para, img_para)
                break
    
    doc.save(output_path)
    return output_path


# ═══════════════════════════════════════════
# Public interface
# ═══════════════════════════════════════════

def build_homework_docx(original_path: str, output_path: str, content: dict, img_dir: str):
    if not content.get("sections"):
        raise ValueError("content 缺少 sections 字段")
    fill_docx(original_path, output_path, content, img_dir)
    return output_path
