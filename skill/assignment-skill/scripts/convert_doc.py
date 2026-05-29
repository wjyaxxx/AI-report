"""Convert .doc to .docx using Word/WPS COM automation."""
import os, sys, pythoncom, win32com.client

def convert_doc_to_docx(src_path, dst_path=None):
    """
    Convert a legacy .doc file to .docx format.
    
    Args:
        src_path: Path to the .doc file
        dst_path: Optional output path (default: same name with .docx)
    
    Returns:
        Path to the converted .docx file
    """
    if dst_path is None:
        dst_path = os.path.splitext(src_path)[0] + '.docx'
    
    src_path = os.path.abspath(src_path)
    dst_path = os.path.abspath(dst_path)
    
    pythoncom.CoInitialize()
    
    try:
        # Try Microsoft Word first
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(src_path)
        doc.SaveAs2(dst_path, FileFormat=16)  # 16 = wdFormatXMLDocument
        doc.Close()
        word.Quit()
    except Exception:
        # Try WPS Office
        try:
            wps = win32com.client.Dispatch("KWPS.Application")
            wps.Visible = False
            doc = wps.Documents.Open(src_path)
            doc.SaveAs2(dst_path, FileFormat=16)
            doc.Close()
            wps.Quit()
        except Exception as e:
            pythoncom.CoUninitialize()
            raise RuntimeError(f"Both Word and WPS failed: {e}")
    
    pythoncom.CoUninitialize()
    return dst_path


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python convert_doc.py <input.doc> [output.docx]")
        sys.exit(1)
    
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else None
    result = convert_doc_to_docx(src, dst)
    print(f"Converted: {result}")
