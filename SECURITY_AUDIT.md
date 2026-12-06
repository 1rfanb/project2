# Security Audit & Hardening Report

This report documents the security audit, vulnerability assessment, and defensive engineering practices implemented across the Intelligent Exam Planner platform.

---

## 1. Authentication & Token Security

### Previous Weaknesses Identified
- Signed tokens generated with static payloads could not be invalidated prior to their expiration window.
- Identical tokens issued to the same user within the same clock second produced duplicate hashes.
- Lack of server-side token revocation led to "logout without invalidation".

### Hardening Implemented
1. **Cryptographic Token Revocation (`revoked_tokens`)**:
   - Implemented `POST /api/logout` which calculates the cryptographic SHA-256 hash of the presented token (`hash_token(token)`).
   - The token hash is recorded into `revoked_tokens` with its expiration timestamp.
   - Every protected request checks `is_token_revoked(token)` in constant time against indexed database records.
2. **Per-Session Nonce / Issuance Timestamp (`iat`)**:
   - In `backend/middleware/auth.py`, `generate_auth_token` attaches a float timestamp (`iat: time.time()`) to the serialized payload.
   - This ensures that every login event yields a uniquely signed token, enabling granular single-session revocation without prematurely logging the user out of other active devices.
3. **Password Security**:
   - Passwords are encrypted using salted `werkzeug.security.generate_password_hash` (PBKDF2 with SHA-256).
   - Plaintext passwords are never logged, echoed, or stored.

---

## 2. Role-Based Access Control (RBAC) & Ownership Validation

### Permission Roles
The system enforces strict RBAC via the `@require_auth(allowed_roles=...)` decorator:
- `student`: Standard access to own subjects, syllabus, planner, mock tests, and flashcards.
- `group_admin`: Administrative privileges over specific study groups (invitation management, group settings).
- `admin` (Platform Administrator): Access to platform-wide telemetry, user moderation, and system settings.

### Server-Side Ownership Validation
To eliminate Insecure Direct Object References (IDOR):
- Routes verifying resources (e.g. `GET /api/readiness/<user_id>`, `GET /api/mastery/<user_id>`) compare the path parameter against `g.user_id`.
- If a student attempts to query or mutate another student's diagnostic profile or notes, the request is rejected immediately with `403 Forbidden`:
  ```python
  if user_id != g.user_id and g.user_role != 'admin':
      return jsonify({'error': 'Unauthorized to access this student profile'}), 403
  ```

---

## 3. SQL Injection Prevention

### Defensive Standard
- **Zero raw string interpolation**: All SQL queries across models, services, and routes strictly utilize parameterized placeholder tuples (`%s`) handled by the underlying MySQL client driver.
- Example (`mock_test_service.py`):
  ```python
  cursor.execute(
      "INSERT INTO mock_test_questions (mock_test_id, topic_id, question_text, options_json, correct_option, explanation, marks, order_index) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
      (mock_test_id, topic_id, q_text, json.dumps(opts), correct, explanation, marks, idx)
  )
  ```
- Result: Arbitrary SQL strings embedded in user inputs are escaped and safely bound as literal parameter values, completely mitigating SQL injection attack vectors.

---

## 4. Cross-Site Scripting (XSS) Prevention

### Frontend Sanitization
- All dynamic text insertions in the frontend UI (`flashcards.js`, `mock-tests.js`, `shared-notes.js`, `leaderboard.js`, `mindmaps.js`) run through `escapeHtml()` prior to rendering:
  ```javascript
  function escapeHtml(str) {
    if (!str) return '';
    return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  ```
- User-supplied note content, flashcard prompts, and test questions cannot execute unintended script tags or trigger DOM-based XSS exploits.

---

## 5. Mock Examination Anti-Cheating & Integrity Protection

### Secure Question Delivery
- When a student initiates a mock test via `POST /api/mock-tests/<id>/start`:
  - The endpoint scrubs `correct_option` and `explanation` from the question records before transmitting the payload to the browser.
  - Answers and grading logic are held exclusively on the server.
- Upon submission via `POST /api/mock-tests/attempts/<id>/submit`:
  - The server evaluates submitted options against database truth.
  - Negative marks are applied deterministically server-side.
  - Full explanations and correct answers are unlocked only after attempt completion.

---

## 6. Secure File Uploads & Ingestion

### Protection Against Malicious File Payloads
In `backend/services/document_parser.py`:
- Permitted extensions are restricted to `.pdf`, `.docx`, `.txt`.
- Double-extension and null-byte exploits are blocked via `secure_filename`.
- MIME type and file signature inspection validates file contents.
- Strict upload size cap (`MAX_CONTENT_LENGTH = 16 * 1024 * 1024` — 16MB) protects against Denial of Service (DoS) disk exhaustion attacks.

---

## 7. Centralized Exception Handling & Safe Client Responses

- In `backend/app.py`:
  - 400, 401, 403, 404, 429, and 500 error handlers intercept uncaught exceptions.
  - Generic, actionable messages are returned to the client (e.g. `{"error": "Internal server error"}`).
  - Stack traces, database connection credentials, and SQL syntax errors are strictly logged to internal server logs and never exposed to the frontend.
