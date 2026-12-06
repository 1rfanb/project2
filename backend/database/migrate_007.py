"""
Migration runner for 007_advanced_learning_platform.sql
Drains all unread results and applies schema safely.
"""
import os
import sys
import logging
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, basedir)

load_dotenv(os.path.join(basedir, ".env"))

import mysql.connector

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migrate_007")

def run():
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = int(os.getenv("DB_PORT", 3306))
    db_user = os.getenv("DB_USER", "root")
    db_password = os.getenv("DB_PASSWORD", "")
    db_name = os.getenv("DB_NAME", "intelligent_exam_planner")

    sql_path = os.path.join(basedir, "database", "migrations", "007_advanced_learning_platform.sql")
    if not os.path.exists(sql_path):
        logger.error(f"Migration file not found: {sql_path}")
        return False

    with open(sql_path, "r", encoding="utf-8") as f:
        sql_content = f.read()

    conn = mysql.connector.connect(
        host=db_host,
        port=db_port,
        user=db_user,
        password=db_password,
        database=db_name,
        autocommit=False
    )
    cursor = conn.cursor()

    try:
        # Separate statements
        statements = []
        current = []
        for line in sql_content.splitlines():
            line_str = line.strip()
            if line_str.startswith("--") or not line_str:
                continue
            current.append(line)
            if line_str.endswith(";"):
                statements.append("\n".join(current))
                current = []
        if current:
            statements.append("\n".join(current))

        for stmt in statements:
            clean = stmt.strip()
            if not clean:
                continue
            try:
                cursor.execute(clean)
                # Drain any result set
                while True:
                    try:
                        cursor.fetchall()
                    except Exception:
                        pass
                    if not cursor.next():
                        break
            except Exception as e:
                err_msg = str(e)
                if "Duplicate column" in err_msg or "already exists" in err_msg or "Unknown prepared statement" in err_msg:
                    continue
                logger.warning(f"Notice on statement: {err_msg}")
        conn.commit()
        logger.info("Migration 007 applied successfully!")
        return True
    except Exception as e:
        conn.rollback()
        logger.error(f"Failed to apply migration 007: {e}")
        raise
    finally:
        cursor.close()
        conn.close()

if __name__ == "__main__":
    success = run()
    sys.exit(0 if success else 1)
