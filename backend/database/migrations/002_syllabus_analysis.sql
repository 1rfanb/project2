-- Migration 002: Syllabus Analysis Staging Table
-- Stores AI-extracted syllabus structures (units, topics, subtopics, difficulty, hours)
-- for student review and editing before permanent confirmation into curriculum tables.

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
