# Database Schema Architecture & Migration Log

This document provides a comprehensive architectural record of the MySQL database schema for the Intelligent Exam Planner platform (`intelligent_exam_planner`), detailing the existing schema, the migration `007_advanced_learning_platform.sql`, the 23 newly created tables (reaching **50 verified InnoDB tables**), foreign key relationships, indexes, constraints, and seed data.

---

## Database Overview & Engine Specifications
- **Database Engine**: MySQL 8.0+
- **Table Engine**: InnoDB (ACID compliant, row-level locking)
- **Character Set**: `utf8mb4`
- **Collation**: `utf8mb4_unicode_ci`
- **Total Tables**: 50 Tables

---

## Complete Table Catalog (50 Tables)

### Pre-Existing Base Tables (27 Tables)
1. `users` — Student & administrative user accounts, roles (`student`, `admin`), password hashes
2. `subjects` — Academic courses/subjects enrolled by students (`id`, `user_id`, `name`, `code`, `color`, `exam_date`)
3. `modules` — Syllabus chapters/units linked to subjects (`id`, `subject_id`, `module_number`, `module_name`)
4. `topics` — Granular syllabus topics (`id`, `module_id`, `name`, `estimated_hours`, `difficulty`, `status`, `completed_at`)
5. `subtopics` — Deep syllabus subtopics (`id`, `topic_id`, `name`, `completed`)
6. `study_sessions` — Real-time and logged study time records (`id`, `user_id`, `subject_id`, `topic_id`, `duration_minutes`, `date`)
7. `study_plans` — Generated study schedules (`id`, `user_id`, `start_date`, `end_date`, `total_days`, `status`)
8. `study_plan_days` — Scheduled daily agendas within a study plan (`id`, `plan_id`, `date`, `day_number`, `target_hours`)
9. `study_plan_slots` — Specific time-block topic allocations (`id`, `plan_day_id`, `topic_id`, `duration_minutes`, `completed`)
10. `study_groups` — Collaborative student study groups (`id`, `name`, `description`, `created_by`, `invitation_code`)
11. `study_group_members` — Membership mapping with role (`admin`, `member`)
12. `study_group_messages` — Group discussion chat stream
13. `documents` — Ingested syllabus PDFs, notes, and past year question papers (`id`, `user_id`, `subject_id`, `file_path`, `file_type`)
14. `document_pages` — Extracted text segments per document page
15. `pyq_papers` — Past year question papers metadata
16. `pyq_questions` — Extracted PYQ questions with marks, year, frequency, and linked topic
17. `exams` — Student examination calendar entries with target scores and weights
18. `exam_results` — Historical examination grades and score tracking
19. `reminders` — Scheduled notifications for exams and study blocks
20. `revision_cards` — Base flashcard items
21. `revision_sessions` — Spaced repetition review history
22. `revision_logs` — Granular recall attempt logs
23. `analytics_cache` — Cached aggregation metrics
24. `user_preferences` — User study preferences (daily study hours, notification flags, theme)
25. `user_activity_logs` — Platform activity timeline
26. `password_resets` — Secure password recovery tokens
27. `system_settings` — System configuration key-value storage

---

### Newly Added Migration Tables (23 Tables — Migration 007)

#### 1. Security & Token Revocation
- **`revoked_tokens`**
  - Columns: `id` (INT PK AI), `token_hash` (VARCHAR(64) UNIQUE NOT NULL), `user_id` (INT NOT NULL), `revoked_at` (TIMESTAMP), `expires_at` (TIMESTAMP NOT NULL)
  - Purpose: Real-time SHA-256 token revocation blacklist for `/api/logout` preventing reuse of active signed tokens.
  - Indexes: `idx_revoked_hash (token_hash)`, `idx_revoked_expiry (expires_at)`

#### 2. Personal Learning Intelligence & Mastery
- **`topic_mastery`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK), `topic_id` (INT FK), `mastery_level` (ENUM 'not_started', 'learning', 'needs_improvement', 'revising', 'mastered'), `confidence_score` (DECIMAL 0.00-1.00), `quiz_accuracy` (DECIMAL 0.00-100.00), `revision_count` (INT), `time_spent_minutes` (INT), `mistake_count` (INT), `last_studied_at` (TIMESTAMP)
  - Purpose: Tracks multi-factor topic mastery without relying solely on manual checkmarks.
  - Constraints: `UNIQUE KEY uk_user_topic (user_id, topic_id)`

#### 3. AI Study Assistant Persistence
- **`ai_conversations`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK), `subject_id` (INT FK NULL), `title` (VARCHAR(255)), `created_at` (TIMESTAMP), `updated_at` (TIMESTAMP)
- **`ai_messages`**
  - Columns: `id` (INT PK AI), `conversation_id` (INT FK ON DELETE CASCADE), `sender` (ENUM 'user', 'assistant'), `message` (TEXT), `mode` (VARCHAR(32)), `citations_json` (JSON), `created_at` (TIMESTAMP)

#### 4. Dynamic Mock Test & Quiz Engine
- **`mock_tests`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK), `subject_id` (INT FK), `title` (VARCHAR(255)), `duration_minutes` (INT), `total_marks` (DECIMAL), `pass_percentage` (DECIMAL), `negative_marking_rate` (DECIMAL), `is_published` (TINYINT(1)), `created_at` (TIMESTAMP)
- **`mock_test_questions`**
  - Columns: `id` (INT PK AI), `mock_test_id` (INT FK ON DELETE CASCADE), `topic_id` (INT FK NULL), `question_text` (TEXT), `options_json` (JSON), `correct_option` (VARCHAR(32)), `explanation` (TEXT), `marks` (DECIMAL), `order_index` (INT)
- **`mock_test_attempts`**
  - Columns: `id` (INT PK AI), `mock_test_id` (INT FK), `user_id` (INT FK), `start_time` (TIMESTAMP), `end_time` (TIMESTAMP NULL), `score` (DECIMAL), `accuracy_percentage` (DECIMAL), `status` (ENUM 'in_progress', 'completed', 'timed_out')
- **`mock_test_answers`**
  - Columns: `id` (INT PK AI), `attempt_id` (INT FK ON DELETE CASCADE), `question_id` (INT FK), `selected_option` (VARCHAR(32)), `is_correct` (TINYINT(1)), `time_taken_seconds` (INT)

#### 5. Spaced Repetition (SuperMemo SM-2)
- **`flashcard_sets`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK), `subject_id` (INT FK), `title` (VARCHAR(255)), `description` (TEXT), `created_at` (TIMESTAMP)
- **`flashcards`**
  - Columns: `id` (INT PK AI), `set_id` (INT FK ON DELETE CASCADE), `topic_id` (INT FK NULL), `question` (TEXT), `answer` (TEXT), `difficulty` (ENUM 'easy', 'medium', 'hard'), `easiness_factor` (DECIMAL(4,2) DEFAULT 2.50), `repetition_number` (INT DEFAULT 0), `interval_days` (INT DEFAULT 1), `next_review_date` (DATE), `last_reviewed_at` (TIMESTAMP NULL)

#### 6. Prerequisites & Topic Dependencies
- **`topic_dependencies`**
  - Columns: `id` (INT PK AI), `topic_id` (INT FK ON DELETE CASCADE), `prerequisite_topic_id` (INT FK ON DELETE CASCADE), `dependency_type` (ENUM 'strict', 'recommended', 'related')
  - Constraints: `UNIQUE KEY uk_topic_prereq (topic_id, prerequisite_topic_id)`

#### 7. Visual Syllabus Knowledge Graph
- **`mind_maps`**
  - Columns: `id` (INT PK AI), `subject_id` (INT FK ON DELETE CASCADE), `user_id` (INT FK), `layout_data` (JSON), `created_at` (TIMESTAMP), `updated_at` (TIMESTAMP)
  - Constraints: `UNIQUE KEY uk_subject_mindmap (subject_id, user_id)`

#### 8. Academic Calendar & Schedule Sync
- **`calendar_events`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK), `subject_id` (INT FK NULL), `title` (VARCHAR(255)), `description` (TEXT), `event_type` (ENUM 'exam', 'assignment', 'study_session', 'revision', 'holiday'), `start_time` (DATETIME), `end_time` (DATETIME NULL), `all_day` (TINYINT(1) DEFAULT 0), `reminder_minutes` (INT DEFAULT 60)

#### 9. Collaborative Notes & Version History
- **`shared_notes`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK), `subject_id` (INT FK NULL), `group_id` (INT FK NULL), `title` (VARCHAR(255)), `content` (LONGTEXT), `is_public` (TINYINT(1) DEFAULT 0), `tags` (VARCHAR(255)), `created_at` (TIMESTAMP), `updated_at` (TIMESTAMP)
- **`note_versions`**
  - Columns: `id` (INT PK AI), `note_id` (INT FK ON DELETE CASCADE), `user_id` (INT FK), `content` (LONGTEXT), `version` (INT), `change_summary` (VARCHAR(255)), `created_at` (TIMESTAMP)

#### 10. Gamification & Motivation
- **`achievements`**
  - Columns: `id` (INT PK AI), `code` (VARCHAR(64) UNIQUE NOT NULL), `title` (VARCHAR(128)), `description` (VARCHAR(255)), `icon` (VARCHAR(32)), `points_reward` (INT DEFAULT 50)
- **`user_achievements`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK), `achievement_id` (INT FK), `unlocked_at` (TIMESTAMP)
  - Constraints: `UNIQUE KEY uk_user_achievement (user_id, achievement_id)`
- **`user_points`**
  - Columns: `user_id` (INT PK FK), `total_points` (INT DEFAULT 0), `current_streak` (INT DEFAULT 0), `highest_streak` (INT DEFAULT 0), `last_active_date` (DATE NULL)
- **`user_points_log`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK), `points` (INT), `reason` (VARCHAR(255)), `source_type` (VARCHAR(64)), `source_id` (INT NULL), `created_at` (TIMESTAMP)

#### 11. Productivity & Focus Timer
- **`focus_sessions`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK), `subject_id` (INT FK NULL), `topic_id` (INT FK NULL), `duration_minutes` (INT), `session_type` (ENUM 'pomodoro', 'short_break', 'long_break', 'custom'), `completed` (TINYINT(1) DEFAULT 1), `notes` (TEXT), `created_at` (TIMESTAMP)

#### 12. Real-Time Study Groups
- **`group_study_rooms`**
  - Columns: `id` (INT PK AI), `group_id` (INT FK ON DELETE CASCADE), `name` (VARCHAR(128)), `active_topic_id` (INT FK NULL), `timer_state` (ENUM 'stopped', 'running', 'paused'), `timer_remaining_seconds` (INT DEFAULT 1500), `last_heartbeat` (TIMESTAMP)
- **`group_room_members`**
  - Columns: `id` (INT PK AI), `room_id` (INT FK ON DELETE CASCADE), `user_id` (INT FK), `joined_at` (TIMESTAMP), `last_seen_at` (TIMESTAMP), `is_focusing` (TINYINT(1) DEFAULT 1)
  - Constraints: `UNIQUE KEY uk_room_user (room_id, user_id)`

#### 13. In-App Notifications Feed
- **`user_notifications`**
  - Columns: `id` (INT PK AI), `user_id` (INT FK ON DELETE CASCADE), `title` (VARCHAR(255)), `message` (TEXT), `notification_type` (ENUM 'reminder', 'achievement', 'study_group', 'exam', 'system'), `is_read` (TINYINT(1) DEFAULT 0), `created_at` (TIMESTAMP)

---

## Seed Data (10 Verified Default Achievements)
Inserted into `achievements` by migration `007_advanced_learning_platform.sql`:
1. `first_login` — First Step (Logged in for the first time, 20 XP)
2. `topic_completed` — Syllabus Pioneer (Completed your first syllabus topic, 30 XP)
3. `quiz_ace` — Quiz Ace (Scored 90%+ in a mock test attempt, 50 XP)
4. `flashcard_master` — Recall Master (Reviewed 20 flashcards with high recall, 40 XP)
5. `streak_3` — Consistent Learner (Maintained a 3-day study streak, 60 XP)
6. `streak_7` — Unstoppable (Maintained a 7-day study streak, 100 XP)
7. `focus_hour` — Deep Focus (Completed 60 minutes of uninterrupted focus, 50 XP)
8. `note_sharer` — Knowledge Contributor (Shared a helpful study note with peers, 30 XP)
9. `mind_mapper` — Visual Thinker (Explored and organized a syllabus mind map, 30 XP)
10. `exam_ready` — Exam Ready (Attained an Exam Readiness diagnostic index of 80%+, 150 XP)
