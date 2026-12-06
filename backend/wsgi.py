"""
Production WSGI Entrypoint for Intelligent Exam Planner.
Use this file with production WSGI servers:
- Gunicorn (Linux): gunicorn -c gunicorn_config.py wsgi:application
- Waitress (Windows/Cross-platform): python run_waitress.py
"""
import sys
import os

# Add backend directory to sys.path
basedir = os.path.abspath(os.path.dirname(__file__))
if basedir not in sys.path:
    sys.path.insert(0, basedir)

from app import create_app
from config import Config

application = create_app(Config)
app = application  # compatibility alias

if __name__ == "__main__":
    application.run(
        host=Config.FLASK_HOST,
        port=Config.PORT,
        debug=Config.DEBUG
    )
