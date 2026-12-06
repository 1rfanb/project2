-- ============================================================
-- Migration 006: Group Folders System
-- Adds folder hierarchy for study groups with 8 default categories,
-- custom folder support, and folder-linked resource organization.
-- ============================================================

-- 1. Create group_folders table
CREATE TABLE IF NOT EXISTS group_folders (
    id INT AUTO_INCREMENT PRIMARY KEY,
    group_id INT NOT NULL,
    name VARCHAR(150) NOT NULL,
    description VARCHAR(255) NULL,
    icon VARCHAR(60) NOT NULL DEFAULT 'bi-folder',
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    created_by INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_gf_group (group_id),
    INDEX idx_gf_group_default (group_id, is_default),
    CONSTRAINT fk_gf_group FOREIGN KEY (group_id) REFERENCES study_groups(id) ON DELETE CASCADE,
    CONSTRAINT fk_gf_creator FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Add folder_id to group_resources if not exists
SET @col_exists = (
    SELECT COUNT(*) FROM information_schema.COLUMNS 
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'group_resources' AND COLUMN_NAME = 'folder_id'
);
SET @sql = IF(@col_exists = 0, 'ALTER TABLE group_resources ADD COLUMN folder_id INT NULL AFTER group_id', 'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 3. Add index and foreign key on folder_id if not exists
SET @idx_exists = (
    SELECT COUNT(*) FROM information_schema.STATISTICS 
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'group_resources' AND INDEX_NAME = 'idx_group_resources_folder_id'
);
SET @sql = IF(@idx_exists = 0, 'ALTER TABLE group_resources ADD INDEX idx_group_resources_folder_id (folder_id)', 'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 4. Foreign key constraint for folder_id
SET @fk_exists = (
    SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS 
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'group_resources' AND CONSTRAINT_NAME = 'fk_gr_folder'
);
SET @sql = IF(@fk_exists = 0, 'ALTER TABLE group_resources ADD CONSTRAINT fk_gr_folder FOREIGN KEY (folder_id) REFERENCES group_folders(id) ON DELETE SET NULL', 'SELECT 1');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
