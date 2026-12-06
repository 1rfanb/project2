# Intelligent Exam Planner — Advanced Student Learning & Examination Management Platform

An intelligent, AI-powered learning management and examination preparation platform built on Python Flask, MySQL, and vanilla web standards. The platform guides students from syllabus ingestion through personalized study scheduling, active recall flashcards (SuperMemo SM-2), visual knowledge mind maps, AI-grounded tutoring, timed mock exams with instant negative-marking evaluations, and diagnostic exam readiness indexing.

---

## Architecture Overview

```
                      +---------------------------------------+
                      |       Client Web Tier (SPA/SSR)       |
                      | HTML5 / CSS3 (Pinterest Emerald/Lime) |
                      |   Dual-Theme Engine / Vanilla JS ES6  |
                      +-------------------+-------------------+
                                          |
                                          | HTTPS / REST APIs
                                          v
                      +---------------------------------------+
                      |         Flask Application Core        |
                      | 29 Modular Blueprints & Custom MW     |
                      |  - Stateless Token Auth + Blacklist   |
                      |  - Role-Based Access Control (RBAC)   |
                      |  - Centralized Secure Error Handling  |
                      +-------------------+-------------------+
                                          |
                +-------------------------+-------------------------+
                |                                                   |
                v                                                   v
+-------------------------------+                   +-------------------------------+
|       MySQL 8.0 Engine        |                   |      External Integrations    |
|   50 Verified InnoDB Tables   |                   |  - Google Gemini / OpenAI     |
|   ACID Transactions & FKs     |                   |  - RFC 5545 iCalendar Sync    |
|   Mastery, Tests, Gamification|                   |  - Web Audio & Speech APIs    |
+-------------------------------+                   +-------------------------------+
```

---

## Key Features Matrix

| Module | Core Functionality | Technical Highlights |
| :--- | :--- | :--- |
| **Authentication & RBAC** | Student, Group Admin, Platform Admin roles, password hashing with salt, secure session revocation | URLSafeTimedSerializer with SHA-256 server-side revocation blacklist (`revoked_tokens`) |
| **Adaptive Study Planner** | Exam-prioritized daily/weekly schedules, missed session auto-rescheduling | Knapsack & heuristics engine weighting confidence, difficulty & days remaining |
| **Personal Learning Intelligence** | 5-tier mastery classification: Not Started, Learning, Needs Improvement, Revising, Mastered | Multi-factor weighted scoring from quizzes, revisions, and confidence corrections |
| **AI Study Assistant** | 5 pedagogical explanation modes, grounded notes retrieval, voice chat & TTS | Grounded syllabus excerpts, RAG-style fallback heuristic without external API dependency |
| **Mock Test & Quiz Engine** | Timed examinations, randomized questions, negative marking, instant grading | Secure question delivery (answers scrubbed until final submission), per-topic performance breakdown |
| **Visual Mind Maps** | Subject & module visual dependency hierarchy with pan, zoom, and collapse | Native interactive SVG graph generation with Bézier links and SVG export |
| **Spaced Repetition Flashcards** | Active recall deck generation and review | SuperMemo SM-2 algorithm updating easiness factor, repetition count, and review intervals |
| **Academic Calendar** | Examination milestones, revision events, deadline tracking | RFC 5545 compliant `.ics` calendar sync for Google Calendar, Outlook, and Apple Calendar |
| **Exam Readiness Index** | Predictive preparation index (0–100%) with confidence rating | Weighted diagnostic: 35% Syllabus + 30% Mock Tests + 20% Spaced Repetition + 15% Focus Time |
| **Focus Mode & Timer** | Pomodoro intervals (25/5/15/50 mins) with automated session logging | HTML5 Web Audio API ambient audio synthesizer (White Noise, Rain, 40Hz Gamma binaural beat) |
| **Collaborative Notes** | Shared notes with visibility controls (public/private) | Automated revision archiving in `note_versions` with change summaries |
| **Gamification & Anti-Abuse** | XP points, daily streaks, 10 unlocked achievement badges, global leaderboard | Anti-abuse validation preventing repetitive point farming |
| **Real-Time Study Rooms** | Virtual study rooms with synchronized study timers and participant heartbeats | Heartbeat status tracking with online/away presence indicators |
| **Global Search** | Unified search across subjects, topics, documents, PYQs, flashcards, and groups | Multi-entity SQL search with keyword relevance |

---

## Directory Structure

```
intelligent-exam-planner/
├── backend/
│   ├── app.py                      # Flask Application entry point (registers 29 blueprints)
│   ├── config.py                   # Centralized Configuration & Environment validator
│   ├── database/
│   │   ├── db.py                   # Thread-safe MySQL connection pool & transaction helper
│   │   ├── schema.sql              # Base schema definitions
│   │   ├── migrate_007.py          # Advanced learning platform migration runner
│   │   └── migrations/
│   │       └── 007_advanced_learning_platform.sql # Migration adding 23 new tables (50 total)
│   ├── middleware/
│   │   └── auth.py                 # Token validation, SHA-256 blacklisting & RBAC
│   ├── routes/                     # 29 REST API blueprints
│   │   ├── auth.py
│   │   ├── subjects.py
│   │   ├── syllabus.py
│   │   ├── planner.py
│   │   ├── mastery.py
│   │   ├── ai_assistant.py
│   │   ├── mock_tests.py
│   │   ├── flashcards.py
│   │   ├── mindmaps.py
│   │   ├── calendar.py
│   │   ├── readiness.py
│   │   ├── focus.py
│   │   ├── shared_notes.py
│   │   ├── gamification.py
│   │   ├── study_room.py
│   │   ├── search.py
│   │   └── user_notifications.py
│   ├── services/                   # Business logic and database operations
│   └── tests/                      # Automated test suite (71 passing tests)
│       ├── test_advanced_features.py
│       ├── test_auth.py
│       ├── test_planner.py
│       └── ...
├── frontend/
│   ├── index.html                  # Landing page & authentication gateway
│   ├── dashboard.html              # Main student dashboard with dynamic widgets
│   ├── ai-assistant.html           # AI study assistant with voice tutor & grounded chat
│   ├── mock-tests.html             # Timed mock examinations with real-time countdown
│   ├── flashcards.html             # 3D Spaced repetition flashcards with SM-2 rating
│   ├── mindmaps.html               # Visual syllabus mind map with SVG pan & zoom
│   ├── calendar.html               # Academic schedule grid with RFC 5545 .ics export
│   ├── focus.html                  # Focus timer with Web Audio API ambient sounds
│   ├── readiness.html              # Diagnostic exam readiness gauge and factor breakdown
│   ├── leaderboard.html            # Trophy hall of fame and global XP leaderboard
│   ├── shared-notes.html           # Collaborative notes with version history drawer
│   ├── css/
│   │   ├── design-system.css       # Pinterest Emerald & Lime design tokens
│   │   └── style.css
│   └── js/
│       ├── api.js                  # Centralized fetch wrapper, token store & Ctrl+K search
│       ├── dashboard.js
│       ├── ai-assistant.js
│       ├── mock-tests.js
│       ├── flashcards.js
│       ├── mindmaps.js
│       ├── calendar.js
│       ├── focus.js
│       ├── readiness.js
│       ├── leaderboard.js
│       └── shared-notes.js
├── UPDATED_README.md
├── IMPLEMENTATION_PROGRESS.md
├── DATABASE_CHANGES.md
├── API_DOCUMENTATION.md
├── SECURITY_AUDIT.md
├── TEST_REPORT.md
└── DEPLOYMENT_GUIDE.md
```

---

## Installation & Setup

### Prerequisites
- Python 3.10+ (Tested on Python 3.14)
- MySQL Server 8.0+
- Modern Web Browser (Chrome, Firefox, Edge, Safari)

### 1. Database Configuration
Create the MySQL database:
```sql
CREATE DATABASE intelligent_exam_planner CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. Environment Variables (.env)
Create a `.env` file in the project root:
```ini
FLASK_ENV=development
SECRET_KEY=change-this-to-a-secure-random-64-character-string
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=intelligent_exam_planner

# Optional External AI Keys (Deterministic heuristic fallback used when omitted)
GEMINI_API_KEY=
OPENAI_API_KEY=
```

### 3. Virtual Environment & Dependencies
```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### 4. Database Migrations
Run the base migrations and the Advanced Learning Platform migration:
```bash
python backend/database/migrate_007.py
```

### 5. Running the Application
```bash
python backend/app.py
```
Open your browser and navigate to `http://127.0.0.1:5000/`.

---

## Automated Verification Suite

Run all 71 unit and integration tests across all modules:
```bash
python -m unittest discover -s backend/tests -p "test_*.py"
```
Output:
```
Ran 71 tests in 31.453s
OK
```
