"""
Safe, Idempotent Database Migration Runner for Intelligent Exam Planner.
Adds performance indexes and document/PYQ tables without data loss or downtime.
"""
import logging
import sys
import os

# Add backend directory to path
basedir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, basedir)

from database.connection import get_cursor

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migration")


def column_or_index_exists(cursor, table_name, index_name):
    """Check if an index exists on a table in the current database."""
    query = """
        SELECT COUNT(1) AS cnt
        FROM INFORMATION_SCHEMA.STATISTICS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
          AND INDEX_NAME = %s
    """
    cursor.execute(query, (table_name, index_name))
    row = cursor.fetchone()
    return (row.get("cnt", 0) if isinstance(row, dict) else row[0]) > 0


def table_exists(cursor, table_name):
    """Check if a table exists in the current database."""
    query = """
        SELECT COUNT(1) AS cnt
        FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
    """
    cursor.execute(query, (table_name,))
    row = cursor.fetchone()
    return (row.get("cnt", 0) if isinstance(row, dict) else row[0]) > 0


def run_migrations():
    """Apply performance indexes and schema extensions idempotently."""
    logger.info("Starting database migration check...")

    with get_cursor(dictionary=True) as (cursor, conn):
        # 1. Performance index: topics(subject_id, status)
        if not column_or_index_exists(cursor, "topics", "idx_topics_subject_status"):
            logger.info("Adding index idx_topics_subject_status on topics(subject_id, status)...")
            cursor.execute("CREATE INDEX idx_topics_subject_status ON topics(subject_id, status);")
            conn.commit()
            logger.info("Created idx_topics_subject_status.")
        else:
            logger.info("Index idx_topics_subject_status already exists.")

        # 2. Performance index: topics(subject_id, confidence_level)
        if not column_or_index_exists(cursor, "topics", "idx_topics_subject_confidence"):
            logger.info("Adding index idx_topics_subject_confidence on topics(subject_id, confidence_level)...")
            cursor.execute("CREATE INDEX idx_topics_subject_confidence ON topics(subject_id, confidence_level);")
            conn.commit()
            logger.info("Created idx_topics_subject_confidence.")
        else:
            logger.info("Index idx_topics_subject_confidence already exists.")

        # 3. Performance index: exams(user_id, exam_date)
        if not column_or_index_exists(cursor, "exams", "idx_exams_user_date"):
            logger.info("Adding index idx_exams_user_date on exams(user_id, exam_date)...")
            cursor.execute("CREATE INDEX idx_exams_user_date ON exams(user_id, exam_date);")
            conn.commit()
            logger.info("Created idx_exams_user_date.")
        else:
            logger.info("Index idx_exams_user_date already exists.")

        # 4. Performance index: study_plan_history(user_id, created_at)
        if not column_or_index_exists(cursor, "study_plan_history", "idx_history_user_created"):
            logger.info("Adding index idx_history_user_created on study_plan_history(user_id, created_at)...")
            cursor.execute("CREATE INDEX idx_history_user_created ON study_plan_history(user_id, created_at);")
            conn.commit()
            logger.info("Created idx_history_user_created.")
        else:
            logger.info("Index idx_history_user_created already exists.")

        # 5. Table: documents
        if not table_exists(cursor, "documents"):
            logger.info("Creating documents table...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS documents (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    subject_id INT NOT NULL,
                    doc_type ENUM('notes', 'pyq', 'syllabus') NOT NULL DEFAULT 'notes',
                    filename VARCHAR(255) NOT NULL,
                    original_filename VARCHAR(255) NOT NULL,
                    file_size INT NOT NULL,
                    extracted_text LONGTEXT NULL,
                    total_pages INT DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_doc_user (user_id),
                    INDEX idx_doc_subject (subject_id),
                    INDEX idx_doc_type (doc_type),
                    CONSTRAINT fk_doc_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    CONSTRAINT fk_doc_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
            """)
            conn.commit()
            logger.info("Table 'documents' created successfully.")
        else:
            logger.info("Table 'documents' already exists.")

        # 6. Table: pyq_questions
        if not table_exists(cursor, "pyq_questions"):
            logger.info("Creating pyq_questions table...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pyq_questions (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    document_id INT NOT NULL,
                    subject_id INT NOT NULL,
                    unit_id INT NULL,
                    module_id INT NULL,
                    question_number VARCHAR(50) DEFAULT NULL,
                    question_text TEXT NOT NULL,
                    normalized_hash VARCHAR(64) NOT NULL,
                    marks INT DEFAULT NULL,
                    year INT DEFAULT NULL,
                    frequency INT DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_pyq_subject (subject_id),
                    INDEX idx_pyq_hash (normalized_hash),
                    INDEX idx_pyq_unit (unit_id),
                    CONSTRAINT fk_pyq_doc FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                    CONSTRAINT fk_pyq_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                    CONSTRAINT fk_pyq_unit FOREIGN KEY (unit_id) REFERENCES units(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
            """)
            conn.commit()
            logger.info("Table 'pyq_questions' created successfully.")
        else:
            logger.info("Table 'pyq_questions' already exists.")

        # 7. Table: syllabus_analyses (AI syllabus review & staging)
        if not table_exists(cursor, "syllabus_analyses"):
            logger.info("Creating syllabus_analyses table...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS syllabus_analyses (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    document_id INT NOT NULL,
                    user_id INT NOT NULL,
                    subject_id INT NOT NULL,
                    status ENUM('pending', 'analyzed', 'approved', 'rejected') NOT NULL DEFAULT 'analyzed',
                    raw_text LONGTEXT NULL,
                    extracted_data JSON NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_sa_doc (document_id),
                    INDEX idx_sa_user (user_id),
                    INDEX idx_sa_subject (subject_id),
                    CONSTRAINT fk_sa_doc FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                    CONSTRAINT fk_sa_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    CONSTRAINT fk_sa_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
            """)
            conn.commit()
            logger.info("Table 'syllabus_analyses' created successfully.")
        else:
            logger.info("Table 'syllabus_analyses' already exists.")

        # 8. Table: study_sessions (Planned vs actual tracking, session logging)
        if not table_exists(cursor, "study_sessions"):
            logger.info("Creating study_sessions table...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS study_sessions (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    subject_id INT NOT NULL,
                    topic_id INT NOT NULL,
                    session_date DATE NOT NULL,
                    planned_minutes INT NOT NULL DEFAULT 50,
                    actual_minutes INT NOT NULL DEFAULT 0,
                    status ENUM('planned', 'in_progress', 'completed', 'missed') NOT NULL DEFAULT 'planned',
                    notes TEXT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_ss_user_date (user_id, session_date),
                    INDEX idx_ss_topic (topic_id),
                    CONSTRAINT fk_ss_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    CONSTRAINT fk_ss_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                    CONSTRAINT fk_ss_topic FOREIGN KEY (topic_id) REFERENCES topics(id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
            """)
            conn.commit()
            logger.info("Table 'study_sessions' created successfully.")
        else:
            logger.info("Table 'study_sessions' already exists.")

    logger.info("Migration completed successfully.")


if __name__ == "__main__":
    run_migrations()
