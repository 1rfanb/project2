-- ============================================================
-- Migration 005: Group Exams and Group Reminders
-- Adds group-level examination scheduling, member notifications,
-- and optional user profiling columns (username, first_name, last_name).
-- ============================================================

-- 1. Add optional username, first_name, last_name columns to users if not present
SET @col_exists = (
    SELECT COUNT(*) FROM information_schema.COLUMNS 
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'username'
);
SET @sql = IF(@col_exists = 0, 'ALTER TABLE users ADD COLUMN username VARCHAR(100) NULL AFTER name', 'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @col_exists = (
    SELECT COUNT(*) FROM information_schema.COLUMNS 
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'first_name'
);
SET @sql = IF(@col_exists = 0, 'ALTER TABLE users ADD COLUMN first_name VARCHAR(100) NULL AFTER username', 'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @col_exists = (
    SELECT COUNT(*) FROM information_schema.COLUMNS 
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'last_name'
);
SET @sql = IF(@col_exists = 0, 'ALTER TABLE users ADD COLUMN last_name VARCHAR(100) NULL AFTER first_name', 'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 2. Group Exams Table
CREATE TABLE IF NOT EXISTS group_exams (
    id INT AUTO_INCREMENT PRIMARY KEY,
    group_id INT NOT NULL,
    created_by INT NOT NULL,
    subject_name VARCHAR(150) NOT NULL,
    exam_date DATE NOT NULL,
    exam_time TIME NULL,
    description TEXT NULL,
    remind_days_before INT DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (group_id) REFERENCES study_groups(id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_group_exam_date (group_id, exam_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Group Exam Reminder Delivery Logs (duplicate prevention)
CREATE TABLE IF NOT EXISTS group_exam_reminders (
    id INT AUTO_INCREMENT PRIMARY KEY,
    group_exam_id INT NOT NULL,
    user_id INT NOT NULL,
    sent_date DATE NOT NULL,
    status ENUM('sent', 'simulated', 'failed') DEFAULT 'simulated',
    recipient_email VARCHAR(150) NOT NULL,
    error_message TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_group_exam_user_date (group_exam_id, user_id, sent_date),
    FOREIGN KEY (group_exam_id) REFERENCES group_exams(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
