# REST API Reference & Endpoint Specifications

All endpoints communicate via JSON over HTTP/HTTPS. Protected endpoints require the `Authorization: Bearer <token>` header obtained from the authentication endpoints.

---

## 1. Authentication & Session Management (`/api`)

### `POST /api/register`
- **Description**: Registers a new user account.
- **Request Body**:
  ```json
  {
    "full_name": "Jane Doe",
    "email": "jane@example.com",
    "password": "SecurePassword123!",
    "role": "student"
  }
  ```
- **Response `201 Created`**:
  ```json
  {
    "message": "User registered successfully",
    "user_id": 1
  }
  ```

### `POST /api/login`
- **Description**: Authenticates user credentials and issues a secure stateless token.
- **Request Body**:
  ```json
  {
    "email": "jane@example.com",
    "password": "SecurePassword123!"
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "token": "eyJhbGciOiJIUzI1NiIsInR5cCI...",
    "user": {
      "id": 1,
      "full_name": "Jane Doe",
      "email": "jane@example.com",
      "role": "student"
    }
  }
  ```

### `POST /api/logout`
- **Auth Required**: Yes
- **Description**: Securely revokes the active token by calculating its SHA-256 hash and recording it into the `revoked_tokens` blacklist.
- **Response `200 OK`**:
  ```json
  { "message": "Successfully logged out" }
  ```

### `GET /api/profile` / `PUT /api/profile`
- **Auth Required**: Yes
- **Description**: Retrieve or update user profile information.

---

## 2. Topic Mastery & Learning Intelligence (`/api/mastery`)

### `GET /api/mastery/<int:user_id>`
- **Auth Required**: Yes (Ownership verified)
- **Response `200 OK`**:
  ```json
  {
    "summary": {
      "total_topics": 45,
      "mastered": 12,
      "revising": 15,
      "needs_improvement": 8,
      "learning": 7,
      "not_started": 3,
      "mastery_percentage": 60.0
    },
    "topics": [
      {
        "topic_id": 101,
        "topic_name": "Process Synchronization",
        "subject_name": "Operating Systems",
        "mastery_level": "needs_improvement",
        "confidence_score": 0.45,
        "quiz_accuracy": 50.0,
        "revision_count": 2,
        "mistake_count": 3
      }
    ]
  }
  ```

### `POST /api/mastery/update`
- **Auth Required**: Yes
- **Request Body**:
  ```json
  {
    "topic_id": 101,
    "confidence_score": 0.85,
    "user_override": true
  }
  ```
- **Response `200 OK`**:
  ```json
  { "message": "Mastery updated successfully", "new_level": "revising" }
  ```

---

## 3. Dynamic Mock Test & Quiz Engine (`/api/mock-tests`)

### `GET /api/mock-tests`
- **Auth Required**: Yes
- **Query Params**: `subject_id` (optional)
- **Response `200 OK`**: Array of available mock tests.

### `POST /api/mock-tests/generate`
- **Auth Required**: Yes
- **Request Body**:
  ```json
  {
    "subject_id": 1,
    "title": "OS Midterm Assessment",
    "question_count": 10,
    "duration_minutes": 20,
    "negative_marking_rate": 0.25
  }
  ```

### `POST /api/mock-tests/<int:test_id>/start`
- **Auth Required**: Yes
- **Description**: Initializes a test attempt and returns test questions **with correct answers stripped** to prevent client cheating.
- **Response `200 OK`**:
  ```json
  {
    "attempt_id": 14,
    "duration_minutes": 20,
    "questions": [
      {
        "id": 55,
        "question_text": "Which scheduling algorithm is non-preemptive?",
        "options": ["FCFS", "Round Robin", "SRTF", "Priority (Preemptive)"],
        "marks": 1.0
      }
    ]
  }
  ```

### `POST /api/mock-tests/attempts/<int:attempt_id>/submit`
- **Auth Required**: Yes
- **Request Body**:
  ```json
  {
    "answers": {
      "55": "FCFS"
    }
  }
  ```
- **Response `200 OK`**: Full graded results with negative marks deducted, accuracy percentage, and complete question explanations.

---

## 4. Spaced Repetition Flashcards (`/api/flashcards`)

### `GET /api/flashcards/sets`
- **Auth Required**: Yes
- **Response `200 OK`**: List of flashcard sets with `card_count` and `due_count`.

### `POST /api/flashcards/sets`
- **Auth Required**: Yes
- **Request Body**:
  ```json
  {
    "subject_id": 1,
    "title": "DBMS Normalization Cards",
    "description": "1NF through BCNF definitions and key examples"
  }
  ```

### `POST /api/flashcards/cards/<int:card_id>/review`
- **Auth Required**: Yes
- **Description**: Submits active recall quality rating to recalculate review intervals via SuperMemo SM-2.
- **Request Body**:
  ```json
  {
    "rating": "easy"  // Options: 'forgotten', 'hard', 'medium', 'easy'
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "message": "Review logged",
    "next_review_date": "2026-11-30",
    "interval_days": 7,
    "easiness_factor": 2.6
  }
  ```

---

## 5. Visual Mind Maps (`/api/mindmaps`)

### `GET /api/mindmaps/<int:subject_id>`
- **Auth Required**: Yes
- **Response `200 OK`**: Hierarchical tree containing subject root, modules, and subtopics for SVG visualization.

### `POST /api/mindmaps/<int:subject_id>/layout`
- **Auth Required**: Yes
- **Request Body**: `{ "layout_data": { "nodes": [...] } }`

---

## 6. Academic Calendar & Schedule Sync (`/api/calendar`)

### `GET /api/calendar/events`
- **Auth Required**: Yes
- **Query Params**: `start_date`, `end_date`, `event_type`

### `POST /api/calendar/events`
- **Auth Required**: Yes
- **Request Body**:
  ```json
  {
    "title": "Compiler Design Final Exam",
    "event_type": "exam",
    "subject_id": 2,
    "start_time": "2026-12-10 09:00:00",
    "end_time": "2026-12-10 12:00:00",
    "reminder_minutes": 120
  }
  ```

### `GET /api/calendar/export.ics`
- **Auth Required**: Yes
- **Response `200 OK`**: RFC 5545 `.ics` file stream with MIME type `text/calendar`.

---

## 7. Exam Readiness Diagnostics (`/api/readiness`)

### `GET /api/readiness/<int:user_id>`
- **Auth Required**: Yes
- **Response `200 OK`**:
  ```json
  {
    "user_id": 1,
    "overall_readiness_score": 82.5,
    "confidence_rating": "High",
    "disclaimer": "Diagnostic estimate based on syllabus coverage, mock test scores, revision frequency, and focus time. Not a guarantee of exam results.",
    "breakdown": {
      "syllabus_completion_weight": 0.35,
      "syllabus_completion_score": 90.0,
      "mock_test_weight": 0.30,
      "mock_test_score": 80.0,
      "spaced_repetition_weight": 0.20,
      "spaced_repetition_score": 75.0,
      "focus_consistency_weight": 0.15,
      "focus_consistency_score": 85.0
    },
    "subjects_readiness": [
      {
        "subject_id": 1,
        "subject_name": "Operating Systems",
        "readiness_score": 85.0,
        "days_remaining": 14,
        "status": "Ready"
      }
    ],
    "recommendations": [
      "Practice mock tests for Database Systems",
      "Review scheduled SM-2 flashcards"
    ]
  }
  ```

---

## 8. Focus Study Timer (`/api/focus`)

### `POST /api/focus/log`
- **Auth Required**: Yes
- **Request Body**:
  ```json
  {
    "duration_minutes": 25,
    "session_type": "pomodoro",
    "subject_id": 1,
    "completed": true,
    "notes": "Focused on CPU scheduling"
  }
  ```

### `GET /api/focus/stats`
- **Auth Required**: Yes
- **Response `200 OK`**: Aggregated focus minutes, completed sessions, and subject breakdown.

---

## 9. Gamification & Leaderboard (`/api/gamification`)

### `GET /api/gamification/profile`
- **Auth Required**: Yes
- **Response `200 OK`**: Points total, current streak, platform rank, and unlocked achievements list.

### `GET /api/gamification/leaderboard`
- **Auth Required**: Yes
- **Query Params**: `limit` (default: 20)
- **Response `200 OK`**: Top ranked students sorted by total points.

---

## 10. Global Search (`/api/search`)

### `GET /api/search?q=<query>`
- **Auth Required**: Yes
- **Response `200 OK`**:
  ```json
  {
    "query": "process",
    "results": {
      "subjects": [],
      "topics": [{ "id": 12, "title": "Process Control Block", "subject_name": "Operating Systems" }],
      "documents": [],
      "flashcards": [{ "id": 4, "question": "What is a PCB?", "answer": "Process Control Block..." }],
      "study_groups": []
    }
  }
  ```
