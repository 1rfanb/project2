"""
Backward-compatible database connection shim for Intelligent Exam Planner.
Preserves existing 'from db import get_db_connection' imports across codebase.
"""
from database.connection import get_db_connection, get_db, get_cursor

__all__ = ["get_db_connection", "get_db", "get_cursor"]
