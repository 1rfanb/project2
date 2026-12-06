# Intelligent Exam Planner — AI-Powered Academic Assistant

An enterprise-ready, AI-powered examination preparation and collaborative study platform built with **Python Flask**, **MySQL**, and modern **HTML5 / CSS3 / Vanilla JavaScript**.

The platform combines an **emerald-green Pinterest-inspired design system** with interactive 3D student mascot illustrations, full **Light & Dark theme modes**, automated syllabus topic detection (PDF, Scanned OCR, DOCX, TXT), AI study scheduling (Pomodoro blocks, spaced repetition), previous-year question (PYQ) multi-year analytics, grounded zero-hallucination Q&A, **Student Study Groups**, a **Shared Notes & PYQ Resource Library**, and **Automatic Background Email Exam Reminders**.

---

## Table of Contents

1. [Key Features](#key-features)
2. [Visual Identity & Design System](#visual-identity--design-system)
3. [Project Architecture](#project-architecture)
4. [Database Schema & Migrations](#database-schema--migrations)
5. [API Endpoints Reference](#api-endpoints-reference)
6. [Prerequisites & System Requirements](#prerequisites--system-requirements)
7. [Windows PowerShell Setup & Run Guide](#windows-powershell-setup--run-guide)
8. [Automated Testing Suite](#automated-testing-suite)
9. [Security & Production Hardening](#security--production-hardening)
10. [Troubleshooting Guide](#troubleshooting-guide)

---

## Key Features

### 1. Automatic AI Syllabus Detector & Staging Workbench
- **Multi-Format Ingestion**: Ingests native `.pdf`, scanned multi-page PDF documents via Tesseract OCR, Microsoft Word `.docx` (paragraphs and tables), and plaintext `.txt` up to 50 MB.
- **Deterministic & AI Extraction**: Uses deterministic rule-based regex parsers with optional Google Gemini / OpenAI structured extraction (Pydantic schema validation).
- **Interactive Review Workbench**: Live pre-commit editor allows students to inspect detected modules, units, and topics, edit titles, adjust difficulty levels (1–5), modify estimated durations, add new topics, and delete erroneous items before saving.
- **Atomic MySQL Persistence**: Approving the syllabus executes in a single database transaction, generating hierarchical records in `modules`, `units`, and `topics` without data corruption.

### 2. Intelligent AI Study Planner & Revision Engine
- **7-Day Balanced Weekly Timetable**: Generates proportional daily study allocations based on exam deadlines, subject difficulty, and remaining pending topics.
- **Pomodoro Session Scheduling**: 50-minute focused study sessions with structured 10-minute breaks to prevent cognitive fatigue.
- **Critical & Weak Topics Detection**: Dynamically scores topics with low student confidence ($\le 2/5$), high difficulty ($\ge 4/5$), and past exam hit counts.
- **Spaced Repetition Revision**: Automatic review scheduling (Stage 1 = 3 days, Stage 2 = 7+ days) ensuring long-term memory retention.
- **Session Tracking & Study Streak**: Logs planned vs. actual study minutes, monitors consistency streaks, and records real-time study efficiency.

### 3. Student Study Groups (Collaborative Learning)
- **Public Discovery & Private Groups**: Browse and join open study groups or request access to private cohorts with approval workflows.
- **8-Character Invitation Codes**: Join any group instantly with unique alphanumeric codes.
- **Role-Based Access Control (RBAC)**: Supports `owner`, `moderator`, and `member` roles with granular permission checks.
- **Pinned Announcements & Real-Time Discussions**: Pinned notices from group leaders and real-time chat discussions with message feeds.
- **Live Activity Feed**: Tracks uploads, new member joins, and role updates.

### 4. Shared Notes & PYQ Resource Library
- **Multi-Format Uploads**: Share lecture notes, past exam papers, assignments, and study guides up to 50 MB.
- **Secure File Storage**: Unique filename hashing, directory isolation per group, and path-traversal prevention.
- **In-Browser Preview & Verified Download**: PDF and image previews without leaving the platform, with verified membership downloads.
- **Social Interaction**: Personal bookmarks, document likes/upvotes, and nested threaded comments.

### 5. Automatic Email Exam Reminders
- **Smart Countdown Schedule**: Automated background worker checks MySQL for exams at 7-day, 3-day, 1-day, and exam-day intervals.
- **Intelligent Email Content**: Responsive HTML emails detailing exam countdowns, subject syllabus progress, and weak topic alerts.
- **Duplicate Prevention**: `email_reminder_logs` table ensures students never receive duplicate notifications for the same interval.
- **Instant Test Verification**: One-click test email dispatch button in Notification Settings.
- **Fallback Simulation Logging**: Gracefully logs simulated email content to `backend/logs/exam_reminders.log` when SMTP is offline.

### 6. Advanced PYQ Intelligence & Grounded Assistant
- **Multi-Year Exam Trend Detection**: Automatically extracts examination years from filenames and question headers (2018–2029).
- **Module & Unit Weightage Breakdown**: Computes exact percentage and question distributions per unit.
- **High-Frequency vs. Zero-Coverage Topics**: Identifies high-yield recurring exam topics while alerting students to untested blind spots.
- **Zero-Hallucination Grounded Notes Q&A**: Searches student's uploaded lecture notes and syllabus to synthesize grounded answers with citations.

---

## Visual Identity & Design System

The application follows a playful, premium, Pinterest-inspired educational visual direction:
- **Color Palette**: Fresh emerald-green (`#059669`, `#10B981`) paired with bright lime-green (`#84CC16`, `#A3E635`).
- **Glassmorphism Panels**: Soft translucent card backgrounds with subtle borders and glowing green drop shadows.
- **Organic Curves**: Pill badges, rounded corners (16–24px), and playful background gradient blobs.
- **3D Student Mascot**: Friendly 3D cartoon student illustrations integrated into banners and empty states.
- **Dual Theme Mode**: Complete Light Mode and Dark Mode support with a sun/moon toggle in the top bar, saved in `localStorage`.
- **Dual-Panel Auth**: Animated split-screen login and registration with smooth sliding transitions.

---

## Project Architecture

```
intelligent-exam-planner/
├── backend/
│   ├── app.py                      # Flask Application Factory & background reminder scheduler
│   ├── config.py                   # Centralized configuration (DB, SMTP, upload paths)
│   ├── database/
│   │   ├── connection.py           # Thread-safe MySQL connection pool (10 connections)
│   │   ├── migrate.py              # Idempotent migration runner
│   │   └── migrations/
│   │       ├── 001_performance_and_documents.sql
│   │       ├── 002_syllabus_analysis.sql
│   │       ├── 003_study_sessions_and_revisions.sql
│   │       └── 004_study_groups_and_reminders.sql
│   ├── logs/
│   │   └── exam_reminders.log      # Delivery audit trail & simulated email logs
│   ├── middleware/
│   │   ├── auth.py                 # JWT token auth & IDOR ownership validation
│   │   ├── error_handlers.py       # Safe HTTP 400/404/500 JSON error handlers
│   │   └── rate_limiter.py         # Sliding window rate limiter
│   ├── routes/
│   │   ├── auth.py                 # /api/register, /api/login
│   │   ├── documents.py            # Uploads, downloads, PYQ analysis, grounded Q&A
│   │   ├── exams.py                # CRUD for exam schedules & countdowns
│   │   ├── frontend.py             # Static file serving & HTML routing
│   │   ├── groups.py               # Study groups, membership, discussions, announcements
│   │   ├── group_resources.py      # Shared notes, preview, download, likes, bookmarks
│   │   ├── health.py               # /api/health and database ping
│   │   ├── hierarchy.py            # Modules, Units, and hierarchy overview
│   │   ├── history.py              # Study plan historical records
│   │   ├── notifications.py        # Reminder preferences, test email, sweep, logs
│   │   ├── planner.py              # Daily plan, weekly plan, weak topics, revision
│   │   ├── semesters.py            # Semesters management & automatic study plans
│   │   ├── subjects.py             # Subjects CRUD with foreign-key protection
│   │   ├── syllabus.py             # Syllabus analysis staging & confirmation
│   │   └── topics.py               # Topics CRUD, confidence, difficulty, status
│   ├── services/
│   │   ├── ai_syllabus_service.py  # Deterministic & LLM syllabus hierarchy parser
│   │   ├── group_service.py        # Group management, RBAC, invites, discussions
│   │   ├── planner_service.py      # Prioritization algorithms, 7-day schedule, streak
│   │   ├── pyq_service.py          # Question extraction, clustering, grounded answers
│   │   ├── reminder_service.py     # Background email worker, templates, scheduler
│   │   ├── resource_service.py     # Shared files upload, storage, preview, social
│   │   ├── semester_service.py     # Semester-level milestone planning
│   │   └── syllabus_extractor.py   # Multi-format text extractor (PDF, OCR, DOCX, TXT)
│   ├── tests/                      # Automated test suite (52 tests, 100% green)
│   │   ├── test_all_endpoints_regression.py
│   │   ├── test_auth_and_security.py
│   │   ├── test_database_resilience.py
│   │   ├── test_file_and_pyq.py
│   │   ├── test_phase2_crud_and_validation.py
│   │   ├── test_phase3_syllabus_ai.py
│   │   └── test_study_groups_and_reminders.py
│   └── uploads/                    # Local storage for documents and group resources
├── frontend/
│   ├── css/
│   │   └── design-system.css       # Emerald & lime green design system (light & dark mode)
│   ├── js/
│   │   ├── api.js                  # Centralized fetch wrapper with Bearer token injection
│   │   ├── auth.js                 # Authentication state & dual-panel controller
│   │   ├── dashboard.js            # Real-time dashboard controller
│   │   ├── documents.js            # Document repo, PYQ trends, grounded Q&A
│   │   ├── exams.js                # Exam management controller
│   │   ├── group-detail.js         # Group hub (6 tabs: Notes, PYQs, Chat, Members)
│   │   ├── notifications.js        # Email reminder preferences & test email
│   │   ├── planner.js              # Daily & weekly planners, revision schedule, streak
│   │   ├── priority.js             # Subject urgency and weak topic risk controller
│   │   ├── semester.js             # Semester planner controller
│   │   ├── study-groups.js         # Group discovery, create & join controllers
│   │   ├── subjects.js             # Subjects management controller
│   │   └── syllabus.js             # Multi-format upload, staged editor, approval
│   ├── analytics.html              # Academic readiness & Chart.js graphs
│   ├── daily-planner.html          # AI study timetable, 7-day plan, session logger
│   ├── dashboard.html              # Student dashboard with mascot hero & stats
│   ├── documents.html              # Notes, PYQ intelligence, and grounded AI Q&A
│   ├── exams.html                  # Exam countdowns and priorities
│   ├── group-detail.html           # Dedicated group hub (files, chat, members)
│   ├── history.html                # Archived study sessions timeline
│   ├── index.html                  # Landing page with mascot and feature grid
│   ├── login.html                  # Dual-panel animated login & registration
│   ├── notifications.html          # Email reminder configuration & delivery audit
│   ├── priority.html               # 3-column study priority overview
│   ├── register.html               # Seamless redirect to register panel
│   ├── semester-planner.html       # Semester milestone planning
│   ├── study-groups.html           # Study groups discovery & membership
│   ├── subjects.html               # Enrolled courses & progress bars
│   └── syllabus.html               # Syllabus tracker & AI dropzone
├── PROJECT_PROGRESS.md             # Detailed implementation progress report
├── PROJECT_AUDIT.md                # Initial codebase audit report
└── README.md                       # Master documentation
```

---

## Database Schema & Migrations

The application uses MySQL 8.0 with InnoDB foreign key constraints and UTF-8 (`utf8mb4_unicode_ci`).

### Tables Overview
1. `users`: Credentials, name, email, password hash, created_at.
2. `subjects`: Academic subjects, difficulty, semester link.
3. `semesters`: Academic terms, start/end dates.
4. `exams`: Scheduled exams, exam dates, times, and types.
5. `modules`: Curriculum modules per subject.
6. `units`: Module subdivisions.
7. `topics`: Learning topics with status, confidence (1–5), difficulty (1–5), duration.
8. `study_sessions`: Logged study sessions (planned vs. actual minutes, outcomes).
9. `documents`: Uploaded lecture notes, syllabi, and question papers.
10. `pyq_questions`: Extracted past exam questions with marks, year, and frequency.
11. `syllabus_analyses`: Staged unverified syllabus drafts for interactive review.
12. `study_plan_history`: Daily timetable history snapshots.
13. `study_groups`: Collaborative groups (public/private, 8-char invite code, max members).
14. `group_members`: Member roles (`owner`, `moderator`, `member`), joined timestamps.
15. `group_join_requests`: Applications for private groups with approval state.
16. `group_resources`: Shared group files with tags, downloads, and uploader references.
17. `group_resource_comments`: Discussion threads on shared study materials.
18. `group_resource_likes`: Social upvotes / likes on shared notes.
19. `group_resource_bookmarks`: Personal bookmarks for quick retrieval.
20. `group_announcements`: Pinned notices from group leaders.
21. `group_discussions`: Group real-time chat messages.
22. `group_activity`: Audit log of member and resource actions.
23. `notification_preferences`: Student email reminder interval configuration.
24. `email_reminder_logs`: Dispatched reminder audit preventing duplicates.

### Running Migrations
All migrations are idempotent and executed with:
```powershell
$env:PYTHONPATH='backend'
.\venv\Scripts\python.exe backend/database/migrate.py
```

---

## API Endpoints Reference

### Authentication
- `POST /api/register` — Create new student account.
- `POST /api/login` — Authenticate and receive JWT Bearer token.

### Study Groups
- `POST /api/groups` — Create a public or private study group.
- `GET /api/groups/my/<user_id>` — List groups where the user is a member.
- `GET /api/groups/discover` — Discover and search public groups.
- `GET /api/groups/<group_id>` — Group details and statistics.
- `POST /api/groups/join-code` — Join group via 8-character invitation code.
- `POST /api/groups/<group_id>/request-access` — Request access to private group.
- `GET /api/groups/<group_id>/join-requests` — Review pending requests (Owner/Mod).
- `POST /api/groups/<group_id>/join-requests/<id>/resolve` — Approve or reject applicant.
- `GET /api/groups/<group_id>/members` — List group members.
- `PUT /api/groups/<group_id>/members/<id>/role` — Change member role (Owner only).
- `DELETE /api/groups/<group_id>/members/<id>` — Remove member or leave group.
- `POST /api/groups/<group_id>/announcements` — Post pinned group notice.
- `GET /api/groups/<group_id>/announcements` — List group announcements.
- `POST /api/groups/<group_id>/discussions` — Send message in group chat.
- `GET /api/groups/<group_id>/discussions` — Fetch discussion messages.
- `GET /api/groups/<group_id>/activity` — Group audit activity feed.

### Shared Notes & Resources
- `POST /api/groups/<group_id>/resources/upload` — Upload notes or PYQs up to 50MB.
- `GET /api/groups/<group_id>/resources` — Search and filter group resources.
- `GET /api/resources/<id>/download` — Download resource file.
- `GET /api/resources/<id>/preview` — Stream inline PDF or image preview.
- `POST /api/resources/<id>/like` — Toggle like on resource.
- `POST /api/resources/<id>/bookmark` — Toggle personal bookmark.
- `GET /api/resources/bookmarks/<user_id>` — List student's bookmarked resources.
- `POST /api/resources/<id>/comments` — Comment on a resource.
- `GET /api/resources/<id>/comments` — List comments for a resource.
- `DELETE /api/resources/<id>` — Delete uploaded resource.

### Notifications & Reminders
- `GET /api/notifications/preferences/<user_id>` — Get student reminder settings.
- `POST /api/notifications/preferences` — Update reminder intervals and email.
- `POST /api/notifications/test-email` — Dispatch immediate test email.
- `GET /api/notifications/logs/<user_id>` — View delivered exam reminder history.
- `POST /api/notifications/sweep` — Trigger immediate sweep for upcoming exams.

### Syllabus, Planner & PYQs
- `POST /api/documents/upload` — Upload syllabus or past papers.
- `GET /api/syllabus/analysis/<id>` — Retrieve staged syllabus draft.
- `PUT /api/syllabus/analysis/<id>` — Edit staged syllabus topics.
- `POST /api/syllabus/confirm/<id>` — Atomically commit syllabus to MySQL.
- `GET /api/daily-study-plan/<user_id>` — AI 50-minute Pomodoro study timetable.
- `GET /api/weekly-study-plan/<user_id>` — 7-day balanced curriculum schedule.
- `GET /api/weak-topics/<user_id>` — Critical weak topics alerts.
- `GET /api/revision-schedule/<user_id>` — Spaced repetition review queue.
- `POST /api/study-session/log` — Record completed study session & streak.
- `GET /api/pyq/analysis/<user_id>/<subject_id>` — Multi-year exam distributions.
- `POST /api/pyq/answer` — Grounded AI answers from lecture notes.

---

## Prerequisites & System Requirements

- **Operating System**: Windows 10/11, macOS, or Linux.
- **Python**: Version 3.10 to 3.14.
- **Database**: MySQL Server 8.0+ running on port 3306.
- **Tesseract OCR (Optional)**: For scanned image PDFs.
- **AI API Key (Optional)**: Google Gemini API key configured in `backend/.env`.

---

## Windows PowerShell Setup & Run Guide

### 1. Clone & Navigate
```powershell
cd C:\Users\Irfan\OneDrive\Desktop\intelligent-exam-planner
```

### 2. Activate Virtual Environment
```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Configure Environment Variables
Verify your `backend/.env` file contains:
```env
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=intelligent_exam_planner

SECRET_KEY=exam_planner_super_secret_key_2026
AI_API_KEY=your_gemini_api_key

# Email Reminders (SMTP)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password
SMTP_FROM_EMAIL=your_email@gmail.com
```

### 4. Run Database Migrations
```powershell
$env:PYTHONPATH='backend'
.\venv\Scripts\python.exe backend/database/migrate.py
```

### 5. Launch Application
```powershell
$env:PYTHONPATH='backend'
.\venv\Scripts\python.exe backend/app.py
```
Open your browser and navigate to:
```
http://127.0.0.1:5000/
```

---

## Automated Testing Suite

The application includes an extensive test suite with 52 automated tests covering authentication, database resilience, syllabus parsing, PYQ clustering, study groups, shared notes, and email reminders.

Run the complete test suite:
```powershell
$env:PYTHONPATH='backend'
.\venv\Scripts\python.exe -m unittest discover -s backend/tests -p "test_*.py"
```

Expected result:
```
Ran 52 tests in 9.251s

OK
```

---

## Security & Production Hardening

- **JWT Authentication & IDOR Protection**: Dual-mode URLSafe serializer validates tokens while enforcing strict user ID ownership on private resources.
- **Input Sanitization & Magic Byte Validation**: Uploaded documents are verified using file signatures (`python-magic`/MIME) and sanitized against path traversal (`secure_filename`).
- **Rate Limiting**: Sliding window rate limiter prevents brute-force attempts on `/api/login` and `/api/register`.
- **Database Connection Pooling**: Thread-safe 10-connection pool auto-reconnects and rolls back failed transactions.
- **Background Thread Safety**: Reminder worker daemon runs independently with exception handling and log simulation fallback.
