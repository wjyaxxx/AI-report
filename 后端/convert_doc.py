"""Convert .doc to .docx using Word/WPS COM automation."""
import os, sys, pythoncom, win32com.client

def convert_doc_to_docx(src_path, dst_path=None):
    if dst_path is None:
        dst_path = os.path.splitext(src_path)[0] + '.docx'
    src_path = os.path.abspath(src_path)
    dst_path = os.path.abspath(dst_path)
    pythoncom.CoInitialize()
    try:
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(src_path)
        doc.SaveAs2(dst_path, FileFormat=16)
        doc.Close()
        word.Quit()
    except Exception:
        wps = win32com.client.Dispatch("KWPS.Application")
        wps.Visible = False
        doc = wps.Documents.Open(src_path)
        doc.SaveAs2(dst_path, FileFormat=16)
        doc.Close()
        wps.Quit()
    pythoncom.CoUninitialize()
    return dst_path

if __name__ == '__main__':
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else None
    result = convert_doc_to_docx(src, dst)
    print(f"OK:{result}")
