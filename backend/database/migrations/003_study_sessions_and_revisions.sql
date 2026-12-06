-- Migration 003: Study Sessions, Planned vs Actual Tracking, and Revision Schedules
-- Enables tracking of individual study sessions, actual study time, and revision flags.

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
