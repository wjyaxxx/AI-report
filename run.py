"""Start server and open browser when ready."""
import subprocess, threading, webbrowser, time, sys, os

root = os.path.dirname(os.path.abspath(__file__))
backend = os.path.join(root, "后端")
os.chdir(backend)

def open_browser():
    time.sleep(2)
    webbrowser.open("http://127.0.0.1:8000")

threading.Thread(target=open_browser, daemon=True).start()

host = "0.0.0.0"  # accessible on LAN
subprocess.run([sys.executable, "-m", "uvicorn", "main:app",
                "--host", host, "--port", "8000"])
