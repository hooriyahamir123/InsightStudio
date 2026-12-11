"""Start Insight Studio:  python run.py   ->  http://127.0.0.1:8000"""
import webbrowser
import threading
from app.server import app

if __name__ == "__main__":
    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:8000")).start()
    app.run(host="127.0.0.1", port=8000, debug=False, threaded=True)
