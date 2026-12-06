-- Migration 001: Performance Indexes and Document/PYQ Schema
-- Intelligent Exam Planner Production Readiness

-- 1. Performance Indexes for Existing Tables
-- topics(subject_id, status)
-- topics(subject_id, confidence_level)
-- exams(user_id, exam_date)
-- study_plan_history(user_id, created_at)

-- 2. Documents Repository Table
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

-- 3. Previous-Year Questions (PYQ) Extracted Questions Table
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
