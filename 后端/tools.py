"""
tools.py — Skill tool wrappers
===============================
Directly wraps the tools from assignment-skill and report-skill scripts.
"""

import os
import subprocess
import tempfile
import uuid

# ═══════════════════════════════════════════
# .doc → .docx conversion (Word/WPS COM)
# ═══════════════════════════════════════════

def convert_doc_to_docx(src_path: str, dst_path: str = None):
    """
    Convert .doc to .docx using Word or WPS COM automation.
    Fallback: if COM unavailable, raise gracefully.
    """
    if dst_path is None:
        dst_path = os.path.splitext(src_path)[0] + '.docx'

    src_path = os.path.abspath(src_path)
    dst_path = os.path.abspath(dst_path)

    # Try Python COM first
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        try:
            word = win32com.client.Dispatch("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            doc = word.Documents.Open(src_path)
            doc.SaveAs2(dst_path, FileFormat=16)  # wdFormatXMLDocument
            doc.Close()
            word.Quit()
        except Exception:
            wps = win32com.client.Dispatch("KWPS.Application")
            wps.Visible = False
            doc = wps.Documents.Open(src_path)
            doc.SaveAs2(dst_path, FileFormat=16)
            doc.Close()
            wps.Quit()
        finally:
            pythoncom.CoUninitialize()
        return dst_path
    except ImportError:
        # Fallback: try calling the convert_doc.py script directly
        script = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "convert_doc.py"
        )
        if os.path.exists(script):
            result = subprocess.run(
                ["python", script, src_path, dst_path],
                capture_output=True, text=True, timeout=60
            )
            if result.returncode == 0 and os.path.exists(dst_path):
                return dst_path
        raise OSError(
            "需要 Word 或 WPS 来转换 .doc 文件。"
            "请安装 pywin32 (pip install pywin32) 并确保已安装 Word 或 WPS。"
        )


# ═══════════════════════════════════════════
# Copy convert_doc.py as standalone utility
# ═══════════════════════════════════════════

CONVERT_DOC_SCRIPT = '''"""Convert .doc to .docx using Word/WPS COM automation."""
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
'''


def ensure_convert_script():
    """Ensure convert_doc.py exists in the backend directory."""
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    script_path = os.path.join(backend_dir, "convert_doc.py")
    if not os.path.exists(script_path):
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(CONVERT_DOC_SCRIPT)
    return script_path


# ═══════════════════════════════════════════
# R Analysis
# ═══════════════════════════════════════════

def _find_rscript():
    """Auto-discover Rscript.exe location."""
    # Try PATH first
    try:
        subprocess.run(["Rscript", "--version"], capture_output=True, timeout=5)
        return "Rscript"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Search common install locations
    search_dirs = [
        r"C:\Program Files\R",
        r"C:\Program Files (x86)\R",
        os.path.expanduser(r"~\AppData\Local\Programs\R"),
    ]
    for base in search_dirs:
        if os.path.isdir(base):
            for root, dirs, files in os.walk(base):
                depth = root[len(base):].count(os.sep)
                if depth > 3:
                    dirs.clear()
                    continue
                if "Rscript.exe" in files:
                    return os.path.join(root, "Rscript.exe")
    return None


def check_r():
    """Check if R is installed and available."""
    rscript = _find_rscript()
    if rscript is None:
        return False
    try:
        result = subprocess.run(
            [rscript, "--version"],
            capture_output=True, text=True, timeout=10
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def run_r_script(script_content: str, work_dir: str = None):
    """Execute R script. Returns (success, stdout)."""
    rscript = _find_rscript()
    if rscript is None:
        return False, "R 未安装。请从 https://cran.r-project.org 下载安装"

    if work_dir is None:
        work_dir = tempfile.mkdtemp(prefix="r_analysis_")

    os.makedirs(work_dir, exist_ok=True)
    script_path = os.path.join(work_dir, f"analysis_{uuid.uuid4().hex[:8]}.R")

    with open(script_path, "w", encoding="utf-8") as f:
        f.write(script_content)

    try:
        result = subprocess.run(
            [rscript, script_path],
            capture_output=True, text=True, timeout=300,
            cwd=work_dir
        )
        if result.returncode == 0:
            return True, result.stdout
        else:
            return False, f"R 脚本执行失败:\n{result.stderr or result.stdout}"
    except subprocess.TimeoutExpired:
        return False, "R 脚本执行超时"
    except FileNotFoundError:
        return False, f"Rscript 未找到 ({rscript})"
