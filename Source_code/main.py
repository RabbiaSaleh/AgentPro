import sys
import socket
import time
import subprocess
from PyQt5.QtWidgets import QApplication, QProgressDialog
from gui.interface import MainInterface
from gui.theme import ThemeManager
from utils.logger import Logger
from PyQt5.QtCore import QTimer, Qt
import threading

# Attach a simple run_in_bg helper to MainInterface so long-running button actions won't block the UI.
def _run_in_bg(self, fn, args=(), kwargs=None, on_done=None, busy_text="Working..."):
    kwargs = kwargs or {}
    prog = QProgressDialog(busy_text, None, 0, 0, self)
    prog.setWindowTitle("Please wait")
    prog.setWindowModality(Qt.ApplicationModal)
    prog.setCancelButton(None)
    prog.setMinimumDuration(200)
    prog.show()

    def worker():
        try:
            res = fn(*args, **kwargs)
            err = None
        except Exception as e:
            res = None
            err = e
        def finish():
            try:
                prog.close()
            except Exception:
                pass
            if on_done:
                try:
                    on_done(res, err)
                except Exception as e:
                    Logger().warning(f"run_in_bg on_done error: {e}")
        QTimer.singleShot(0, finish)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t

# attach helper if not present
if not hasattr(MainInterface, "run_in_bg"):
    setattr(MainInterface, "run_in_bg", _run_in_bg)

def check_ollama_status():
    """Verify Ollama is running before launching GUI."""
    print("\n🔍 Checking Ollama status...")
    
    # Try socket connection
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        result = sock.connect_ex(('127.0.0.1', 11434))
        sock.close()
        
        if result == 0:
            print("✅ Ollama is RUNNING on localhost:11434\n")
            return True
        else:
            print("❌ Ollama is NOT responding on localhost:11434")
            print("   → Try: ollama serve (in PowerShell)")
            return False
    except Exception as e:
        print(f"❌ Connection check failed: {e}\n")
        return False

def main():
    """Main entry point for AgentPro"""
    logger = Logger()
    logger.info("Starting AgentPro application...")
    
    app = QApplication(sys.argv)
    app.setApplicationName("AgentPro")
    
    ThemeManager.apply_theme(app, "light")
    
    window = MainInterface()
    window.show()
    
    logger.info("AgentPro window displayed")
    
    sys.exit(app.exec_())

# RUN CHECK BEFORE GUI
if not check_ollama_status():
    print("⚠️  Continuing anyway (AI features will use fallback)\n")

# Continue with GUI launch
if __name__ == "__main__":
    main()
