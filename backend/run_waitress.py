"""
Production WSGI Server Runner for Windows & Cross-Platform (Waitress).
Executes with multi-threaded worker pool without relying on UNIX fork().
"""
import sys
import os

basedir = os.path.abspath(os.path.dirname(__file__))
if basedir not in sys.path:
    sys.path.insert(0, basedir)

from config import Config
from wsgi import application

try:
    from waitress import serve
except ImportError:
    print("Waitress is not installed. Run: pip install waitress")
    sys.exit(1)

if __name__ == "__main__":
    print(f"Starting Intelligent Exam Planner on http://{Config.FLASK_HOST}:{Config.PORT} (Waitress Production Mode)")
    serve(
        application,
        host=Config.FLASK_HOST,
        port=Config.PORT,
        threads=8,
        channel_timeout=30,
        cleanup_interval=30,
        ident="IntelligentExamPlanner/2.1"
    )
