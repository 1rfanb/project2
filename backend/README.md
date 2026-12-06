# Intelligent Exam Planner — Flask + MySQL Backend

This package is based on the latest `app.py` supplied for the project. Existing route names and request/response behavior have been retained as much as possible. The package adds environment-based database configuration, CORS configuration, an API/database health endpoint, and the missing `current_app` import used by the combined planner.

## Architecture and Modular Structure

The backend has been refactored into a scalable, production-ready modular architecture:

```
backend/
├── app.py                  # Application factory, CORS, blueprint registration
├── config.py               # Centralized configuration loaded from .env
├── db.py                   # Backward-compatible connection shim (re-exports)
├── database/
│   ├── __init__.py
│   └── connection.py       # MySQL connection pool with get_cursor() / get_db()
├── routes/                 # Modular Flask Blueprints (all 34 endpoints preserved)
│   ├── __init__.py         # register_blueprints helper
│   ├── auth.py             # User registration and login
│   ├── subjects.py         # Subjects CRUD & semester assignment
│   ├── topics.py           # Topics CRUD, status, unit, confidence updates
│   ├── exams.py            # Exams scheduling and listing
│   ├── planner.py          # Daily planning, priority, next-topic recommendations
│   ├── semesters.py        # Semesters management and automatic semester planning
│   ├── hierarchy.py        # Modules and Units curriculum hierarchy
│   ├── history.py          # Study plan history listing and detail inspection
│   └── health.py           # /api/health and / root endpoint
├── services/               # Pure business logic services (reusable, unit-tested)
│   ├── __init__.py
│   ├── planner_service.py  # Priority math, timetable generation, recommendations
│   └── semester_service.py # Semester overview & automatic weighted plan generator
├── utils/                  # Input validation and response formatting utilities
│   ├── __init__.py
│   ├── validators.py       # Email, password, and number boundary validators
│   └── response.py         # Standardized JSON response helpers
├── middleware/             # Error handling and security middleware
│   ├── __init__.py
│   ├── auth.py             # Auth token generator and ownership verification
│   └── error_handlers.py   # Safe HTTP/500 error sanitization
├── backup/                 # Preserved original monolith backups
│   ├── app.py.bak
│   └── db.py.bak
├── requirements.txt        # Python package dependencies
└── uploads/                # Reserved document uploads
```

## Key Architectural & Security Enhancements

1. **MySQL Connection Pooling**: Uses `mysql.connector.pooling.MySQLConnectionPool` with context managers (`get_cursor()`) guaranteeing proper cursor and connection closure and transaction auto-rollback on failure.
2. **Zero Internal HTTP Subrequests**: Eliminated `test_client()` overhead in `/api/daily-study-plan/combined` by calling Python service functions directly.
3. **Strict API Contract Preservation**: All 34 endpoints maintain 100% exact route URLs, HTTP methods, JSON payloads, response keys, and status codes.
4. **Ownership Verification**: Enforces user ownership checks across all mutation endpoints (topics, subjects, exams, semesters, and units).
5. **Safe Error Handling**: Prevents leakage of internal database table names or raw stack traces to API clients.


## 1. Open the backend folder in Windows CMD

```bat
cd /d C:\Users\YOUR_USERNAME\OneDrive\Desktop\intelligent-exam-planner\backend
```

Extract this package into your project's `backend` folder. Back up your current `app.py` and `db.py` before replacing them.

## 2. Create and activate a virtual environment

```bat
python -m venv venv
venv\Scripts\activate
```

## 3. Install dependencies

```bat
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4. Configure MySQL

Copy `.env.example` to `.env` in the same folder as `app.py`, then edit `.env` and enter your own MySQL password. Keep `.env` private and do not upload it to GitHub.

The default database name is `intelligent_exam_planner`. This package assumes your existing database and tables are already created. It does not drop or overwrite your data.

## 5. Start Flask

```bat
python app.py
```

The API should listen at `http://127.0.0.1:5000`.

## 6. Verify the connection

Open this URL in a browser or send a GET request in Postman:

`http://127.0.0.1:5000/api/health`

Expected response when MySQL is available:

```json
{"status":"ok","api":"running","database":"connected"}
```

## Existing API routes in the supplied app.py

| Feature | Method | Route |
|---|---|---|
| Home | GET | `/` |
| Health / DB check | GET | `/api/health` |
| Register | POST | `/api/register` |
| Login | POST | `/api/login` |
| Add subject | POST | `/api/subjects` |
| List user subjects | GET | `/api/subjects/<user_id>` |
| Add topic | POST | `/api/topics` |
| List subject topics | GET | `/api/topics/<subject_id>` |
| Update topic status | PUT | `/api/topics/<topic_id>/status` |
| Add exam | POST | `/api/exams` |
| List user exams | GET | `/api/exams/<user_id>` |
| Study priority | GET | `/api/study-priority/<user_id>` |
| Calculated priority | GET | `/api/calculate_study_priority/<user_id>` |
| Study progress | GET | `/api/study-progress/<user_id>` |
| Daily study plan | GET | `/api/daily-study-plan/<user_id>` |
| Custom daily plan | POST | `/api/daily-study-plan/custom` |
| Study recommendations | GET | `/api/study-recommendations/<user_id>` |
| Combined daily plan | POST | `/api/daily-study-plan/combined` |
| Study-plan history | GET | `/api/study-plan-history/<user_id>` |
| Study-plan history details | GET | `/api/study-plan-history/details/<history_id>` |
| Create semester | POST | `/api/semesters` |
| List semesters | GET | `/api/semesters/<user_id>` |
| Assign subject to semester | PUT | `/api/subjects/<subject_id>/semester` |
| Semester overview | GET | `/api/semester-overview/<user_id>/<semester_id>` |
| Create module | POST | `/api/modules` |
| List modules | GET | `/api/modules/<subject_id>` |
| Create unit | POST | `/api/units` |
| List units | GET | `/api/units/<module_id>` |
| Assign topic to unit | PUT | `/api/topics/<topic_id>/unit` |
| List unit topics | GET | `/api/units/<unit_id>/topics` |
| Topic recommendations | GET | `/api/topic-recommendations/<user_id>/<subject_id>` |
| Update topic confidence | PUT | `/api/topics/<topic_id>/confidence` |
| Recommend next topic | GET | `/api/next-topic/<user_id>/<subject_id>` |
| Automatic semester plan | POST | `/api/semester-study-plan/auto` |
| Upload PDF Document | POST | `/api/documents/upload` |
| List Subject Documents | GET | `/api/documents/<user_id>/<subject_id>` |
| Get Document Details | GET | `/api/documents/details/<document_id>` |
| Delete Document | DELETE | `/api/documents/<document_id>` |
| PYQ Exam Analysis | GET | `/api/pyq/analysis/<user_id>/<subject_id>` |
| Grounded Notes Answer | POST | `/api/pyq/answer` |

## Database Migrations

Apply performance indexes and document schema tables safely and idempotently:

```bat
python database/migrate.py
```

## Running Automated Tests

Run the full automated test suite (security, IDOR, rate limiting, PDF validation, PYQ analysis, resilience, regression):

```bat
python -m unittest discover -s tests -p "test_*.py"
```

## Production WSGI Deployment

### Windows (Waitress Multi-threaded Server)

```bat
pip install waitress
python run_waitress.py
```

### Linux / Container (Gunicorn)

```bash
gunicorn -c gunicorn_config.py wsgi:application
```

## Production Engineering & Security Enhancements

1. **Authentication & Authorization**: Signed bearer token generation via `itsdangerous` with dual-mode IDOR protection and verified user ownership.
2. **Rate Limiting**: In-memory sliding-window limiter on `/api/login`, `/api/register`, and `/api/pyq/answer` to prevent brute force and API abuse.
3. **File Upload Security**: Magic bytes validation (`%PDF-`), file size limits, secure unguessable filename generation, and strict path traversal prevention.
4. **Database Reliability**: MySQL connection pooling with auto-reconnect ping, context-managed transactions with auto-rollback on error, and performance indexes.
5. **Intelligent PYQ & Document Analysis**: Automated PDF text extraction, structured question parsing, exact/semantic duplicate question clustering, syllabus unit mapping, and notes-grounded answer generation without fabrication.
6. **Centralized Logging & Monitoring**: Rotating file logs (`logs/app.log`), sensitive data redaction, request latency tracking, `X-Request-ID` tracing, and diagnostic `/api/health` probe.
7. **HTTP Security Headers**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `X-XSS-Protection: 1; mode=block`, and strict CORS policies.


## Safety notes

- Never paste your MySQL password into chat or commit `.env`.
- If a database password was previously exposed, rotate it in MySQL and update `.env`.
- Keep `FLASK_DEBUG=false` outside local development.
