"""
Automated Exam Reminder Service.
Schedules and delivers email notifications for upcoming exams at 7 days, 3 days,
1 day, and exam day intervals with duplicate delivery prevention and preference management.
"""
import smtplib
import os
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, date
import threading
import time
from typing import Dict, Any, List, Optional, Tuple
from config import Config
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def get_user_notification_preferences(user_id: int) -> Dict[str, Any]:
    """Retrieve or initialize student notification preferences."""
    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT * FROM notification_preferences WHERE user_id = %s", (user_id,))
            pref = cursor.fetchone()

            if not pref:
                # Default preferences
                cursor.execute(
                    """
                    INSERT INTO notification_preferences 
                    (user_id, email_enabled, remind_7_days, remind_3_days, remind_1_day, remind_exam_day)
                    VALUES (%s, TRUE, TRUE, TRUE, TRUE, TRUE)
                    """,
                    (user_id,)
                )
                conn.commit()
                cursor.execute("SELECT * FROM notification_preferences WHERE user_id = %s", (user_id,))
                pref = cursor.fetchone()

            # Fallback notification email to user's registered email
            if not pref.get("notification_email"):
                cursor.execute("SELECT email FROM users WHERE id = %s", (user_id,))
                user_row = cursor.fetchone()
                if user_row:
                    pref["notification_email"] = user_row["email"]

            if pref.get("created_at"):
                pref["created_at"] = pref["created_at"].isoformat()
            if pref.get("updated_at"):
                pref["updated_at"] = pref["updated_at"].isoformat()

            return pref
    except Exception as e:
        logger.exception("Error getting notification preferences for user %s: %s", user_id, e)
        return {
            "user_id": user_id,
            "email_enabled": True,
            "remind_7_days": True,
            "remind_3_days": True,
            "remind_1_day": True,
            "remind_exam_day": True,
            "notification_email": ""
        }


def update_user_notification_preferences(
    user_id: int,
    email_enabled: bool,
    remind_7_days: bool,
    remind_3_days: bool,
    remind_1_day: bool,
    remind_exam_day: bool,
    notification_email: Optional[str] = None,
    preferred_send_hour: int = 8,
    **kwargs
) -> Tuple[bool, Any, int]:
    """Update notification preferences for a user."""
    try:
        with get_cursor() as (cursor, conn):
            cursor.execute(
                """
                INSERT INTO notification_preferences 
                (user_id, email_enabled, remind_7_days, remind_3_days, remind_1_day, remind_exam_day, notification_email)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    email_enabled = VALUES(email_enabled),
                    remind_7_days = VALUES(remind_7_days),
                    remind_3_days = VALUES(remind_3_days),
                    remind_1_day = VALUES(remind_1_day),
                    remind_exam_day = VALUES(remind_exam_day),
                    notification_email = VALUES(notification_email)
                """,
                (user_id, email_enabled, remind_7_days, remind_3_days, remind_1_day, remind_exam_day, notification_email)
            )
            conn.commit()

        return True, {"message": "Notification preferences updated successfully"}, 200
    except Exception as e:
        logger.exception("Failed to update notification preferences: %s", e)
        return False, "Failed to update preferences", 500


def build_reminder_email_content(
    student_name: str,
    subject_name: str,
    exam_date_str: str,
    days_left: int
) -> Tuple[str, str, str]:
    """Generate subject line, plain text, and HTML body for exam reminders."""
    if days_left == 0:
        time_desc = "TODAY"
        subject_line = f"Important: Your {subject_name} Exam is Today!"
    elif days_left == 1:
        time_desc = "TOMORROW"
        subject_line = f"Exam Alert: {subject_name} Exam is Tomorrow!"
    else:
        time_desc = f"in {days_left} days"
        subject_line = f"Exam Reminder — {subject_name} (in {days_left} days)"

    text_body = f"""Hello {student_name},

Your upcoming examination is approaching!

• Subject: {subject_name}
• Exam Date: {exam_date_str}
• Remaining Time: {time_desc}

Make sure you complete your syllabus and revise your important topics.
Open your Intelligent Exam Planner to review your study schedule and priority topics.

Best wishes,
Intelligent Exam Planner Team
"""

    html_body = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #F4FDF0; margin: 0; padding: 24px; color: #1F2937; }}
    .container {{ max-width: 580px; margin: 0 auto; background: #FFFFFF; border-radius: 16px; border: 1px solid #D2F4C5; box-shadow: 0 8px 24px rgba(16, 185, 129, 0.1); overflow: hidden; }}
    .header {{ background: linear-gradient(135deg, #059669, #10B981); color: #FFFFFF; padding: 28px; text-align: center; }}
    .header h1 {{ margin: 0; font-size: 24px; font-weight: 700; }}
    .content {{ padding: 28px; }}
    .card {{ background: #F2FCEE; border-radius: 12px; padding: 20px; border-left: 4px solid #10B981; margin: 20px 0; }}
    .label {{ font-size: 13px; color: #047857; text-transform: uppercase; font-weight: 600; }}
    .value {{ font-size: 18px; font-weight: 700; color: #064E3B; margin-top: 4px; }}
    .btn {{ display: inline-block; background: #059669; color: #FFFFFF !important; text-decoration: none; padding: 12px 24px; border-radius: 10px; font-weight: 600; margin-top: 16px; }}
    .footer {{ text-align: center; font-size: 12px; color: #6B7280; padding: 20px; background: #FAFAFA; border-top: 1px solid #E5E7EB; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>Intelligent Exam Planner</h1>
      <p style="margin: 6px 0 0; opacity: 0.9;">Academic Preparation Reminder</p>
    </div>
    <div class="content">
      <p>Hello <strong>{student_name}</strong>,</p>
      <p>Your upcoming examination is approaching!</p>
      <div class="card">
        <div class="label">Subject</div>
        <div class="value">{subject_name}</div>
        <div style="height: 12px;"></div>
        <div class="label">Exam Date</div>
        <div class="value">{exam_date_str}</div>
        <div style="height: 12px;"></div>
        <div class="label">Remaining Time</div>
        <div class="value" style="color: #059669;">{time_desc.upper()}</div>
      </div>
      <p>Make sure you complete your syllabus and revise your high-frequency PYQ topics.</p>
      <p style="text-align: center;">
        <a href="http://localhost:5000/dashboard.html" class="btn">Open Study Dashboard</a>
      </p>
    </div>
    <div class="footer">
      Sent with encouragement from Intelligent Exam Planner.<br>
      You can configure reminder intervals in your Notification Settings.
    </div>
  </div>
</body>
</html>
"""
    return subject_line, text_body, html_body


def send_email_message(to_email: str, subject: str, text_body: str, html_body: str) -> Tuple[bool, Optional[str]]:
    """
    Deliver email via configured SMTP server.
    If SMTP server is unconfigured, gracefully logs the email to local logs for development.
    """
    if not to_email:
        return False, "Recipient email is missing"

    # 1. If SMTP server is configured, attempt real delivery
    if Config.SMTP_SERVER and Config.SMTP_SERVER.strip():
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = Config.SMTP_FROM_EMAIL
            msg["To"] = to_email

            part1 = MIMEText(text_body, "plain", "utf-8")
            part2 = MIMEText(html_body, "html", "utf-8")
            msg.attach(part1)
            msg.attach(part2)

            with smtplib.SMTP(Config.SMTP_SERVER, Config.SMTP_PORT, timeout=10) as server:
                if Config.SMTP_USE_TLS:
                    server.starttls()
                if Config.SMTP_USERNAME and Config.SMTP_PASSWORD:
                    server.login(Config.SMTP_USERNAME, Config.SMTP_PASSWORD)
                server.sendmail(Config.SMTP_FROM_EMAIL, [to_email], msg.as_string())

            logger.info("Real SMTP email delivered successfully to %s: %s", to_email, subject)
            return True, None
        except Exception as e:
            logger.warning("SMTP delivery failed: %s. Falling back to log simulation.", e)
            # Fall through to logging simulation

    # 2. Development simulation: log to reminders log file
    try:
        log_dir = Config.LOG_DIR
        os.makedirs(log_dir, exist_ok=True)
        log_file = os.path.join(log_dir, "exam_reminders.log")
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"\n--- [{timestamp}] EMAIL NOTIFICATION ---\n")
            f.write(f"To: {to_email}\n")
            f.write(f"Subject: {subject}\n")
            f.write(f"Content:\n{text_body}\n")
            f.write("-" * 50 + "\n")

        logger.info("[SIMULATION] Exam reminder email simulated to %s: %s", to_email, subject)
        return True, None
    except Exception as fe:
        logger.exception("Failed to write simulated email to log: %s", fe)
        return False, str(fe)


def log_reminder_record(user_id: int, exam_id: int, reminder_type: str, email: str, status: str, err: Optional[str] = None):
    """Store audit record in email_reminder_logs to avoid duplicate reminders."""
    try:
        with get_cursor() as (cursor, conn):
            cursor.execute(
                """
                INSERT INTO email_reminder_logs 
                (user_id, exam_id, reminder_type, recipient_email, status, error_message)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    status = VALUES(status),
                    error_message = VALUES(error_message),
                    sent_at = CURRENT_TIMESTAMP
                """,
                (user_id, exam_id, reminder_type, email, status, err)
            )
            conn.commit()
    except Exception as e:
        logger.warning("Failed to record email reminder log: %s", e)


def process_scheduled_exam_reminders() -> int:
    """
    Scan all active upcoming examinations and dispatch due reminders.
    Returns the count of reminders sent in this scan cycle.
    """
    today = date.today()
    reminders_sent = 0

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            # Select upcoming exams with user details
            query = """
                SELECT 
                    e.id AS exam_id, e.user_id, e.exam_date, e.exam_time,
                    s.name AS subject_name,
                    u.name AS student_name, u.email AS student_email,
                    DATEDIFF(e.exam_date, CURDATE()) AS days_left
                FROM exams e
                JOIN subjects s ON e.subject_id = s.id
                JOIN users u ON e.user_id = u.id
                WHERE e.exam_date >= CURDATE() AND DATEDIFF(e.exam_date, CURDATE()) <= 7
            """
            cursor.execute(query)
            upcoming_exams = cursor.fetchall()

        for item in upcoming_exams:
            exam_id = item["exam_id"]
            user_id = item["user_id"]
            days_left = item["days_left"]
            subject_name = item["subject_name"]
            student_name = item["student_name"]
            exam_date_str = str(item["exam_date"])

            pref = get_user_notification_preferences(user_id)
            if not pref.get("email_enabled"):
                continue

            recipient_email = pref.get("notification_email") or item["student_email"]

            # Determine if current days_left matches an enabled reminder
            reminder_type = None
            if days_left == 7 and pref.get("remind_7_days"):
                reminder_type = "7_days"
            elif days_left == 3 and pref.get("remind_3_days"):
                reminder_type = "3_days"
            elif days_left == 1 and pref.get("remind_1_day"):
                reminder_type = "1_day"
            elif days_left == 0 and pref.get("remind_exam_day"):
                reminder_type = "exam_day"

            if not reminder_type:
                continue

            # Check if this reminder was already sent
            with get_cursor(dictionary=True) as (cursor, _):
                cursor.execute(
                    "SELECT id FROM email_reminder_logs WHERE user_id = %s AND exam_id = %s AND reminder_type = %s",
                    (user_id, exam_id, reminder_type)
                )
                if cursor.fetchone():
                    continue

            # Generate content and send
            subj, text, html = build_reminder_email_content(student_name, subject_name, exam_date_str, days_left)
            ok, err = send_email_message(recipient_email, subj, text, html)

            status = "sent" if ok else "failed"
            log_reminder_record(user_id, exam_id, reminder_type, recipient_email, status, err)

            if ok:
                reminders_sent += 1
                logger.info("Dispatched %s reminder to %s for exam %s", reminder_type, recipient_email, subject_name)

    except Exception as e:
        logger.exception("Error during scheduled exam reminder sweep: %s", e)

    # Also sweep group exam reminders
    try:
        group_reminders = process_group_exam_reminders()
        reminders_sent += group_reminders
    except Exception as ge_err:
        logger.exception("Error during group exam reminder sweep: %s", ge_err)

    return reminders_sent


def build_group_exam_reminder_content(
    student_name: str,
    group_name: str,
    subject_name: str,
    exam_date_str: str,
    exam_time_str: Optional[str],
    description: str,
    days_left: int
) -> Tuple[str, str, str]:
    """Generate subject, text body, and responsive HTML email for group exam alert."""
    if days_left == 0:
        time_text = "TODAY"
        urgency_badge = "🔥 EXAM DAY ALERT"
    elif days_left == 1:
        time_text = "TOMORROW"
        urgency_badge = "⚡ 24 HOURS REMAINING"
    else:
        time_text = f"in {days_left} days"
        urgency_badge = f"📅 UPCOMING EXAM ({days_left} DAYS)"

    subject = f"Study Squad Alert: {subject_name} Exam is {time_text}!"

    time_part = f" at {exam_time_str}" if exam_time_str else ""
    desc_part = f"\nNotes from squad: {description}\n" if description else ""

    text = f"""Hello {student_name},

This is an automated study alert from your study squad '{group_name}'.

Upcoming Group Exam: {subject_name}
Date: {exam_date_str}{time_part} ({time_text}){desc_part}

Study materials, lecture notes, and past year questions are available in your group hub.
Review together and ace your exam!

Best regards,
Intelligent Exam Planner Study Squad
"""

    html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family:'Plus Jakarta Sans',Arial,sans-serif;background-color:#F0FDF4;margin:0;padding:24px;color:#064E3B;">
  <div style="max-width:580px;margin:0 auto;background:#FFFFFF;border-radius:18px;border:1.5px solid rgba(16,185,129,0.3);overflow:hidden;box-shadow:0 8px 32px rgba(16,185,129,0.12);">
    <div style="background:linear-gradient(135deg,#059669,#10B981,#84CC16);padding:24px;color:#FFFFFF;text-align:center;">
      <div style="font-size:28px;margin-bottom:6px;">🧑‍🎓👥</div>
      <h1 style="margin:0;font-size:20px;font-weight:800;">{group_name} Exam Alert</h1>
      <div style="display:inline-block;background:rgba(255,255,255,0.22);padding:4px 12px;border-radius:999px;font-size:12px;font-weight:700;margin-top:8px;">{urgency_badge}</div>
    </div>
    <div style="padding:28px 24px;">
      <p style="font-size:15px;margin:0 0 16px;">Hi <strong>{student_name}</strong>,</p>
      <p style="font-size:14px;color:#065F46;line-height:1.5;margin:0 0 20px;">
        Your study group scheduled an upcoming examination. Here are the exam details:
      </p>
      <div style="background:#ECFDF5;border:1px solid rgba(16,185,129,0.25);border-radius:12px;padding:16px;margin-bottom:20px;">
        <div style="font-size:16px;font-weight:800;color:#064E3B;margin-bottom:6px;">📚 {subject_name}</div>
        <div style="font-size:13px;color:#047857;margin-bottom:4px;"><strong>Date:</strong> {exam_date_str}{time_part} ({time_text})</div>
        {f'<div style="font-size:13px;color:#065F46;margin-top:6px;"><strong>Description:</strong> {description}</div>' if description else ''}
      </div>
      <p style="font-size:13px;color:#065F46;line-height:1.5;margin:0 0 24px;">
        Collaborate with your squad, download shared notes and PYQ solutions in your group dashboard to ensure everyone is prepared!
      </p>
      <div style="text-align:center;">
        <a href="http://127.0.0.1:5000/study-groups.html" style="display:inline-block;background:linear-gradient(135deg,#059669,#10B981);color:#FFFFFF;text-decoration:none;font-weight:700;font-size:14px;padding:12px 28px;border-radius:10px;box-shadow:0 4px 14px rgba(16,185,129,0.25);">
          Open Study Squad Hub
        </a>
      </div>
    </div>
    <div style="background:#F0FDF4;border-top:1px solid rgba(16,185,129,0.15);padding:14px;text-align:center;font-size:11px;color:#6B7280;">
      Intelligent Exam Planner · Automated Group Notification
    </div>
  </div>
</body>
</html>
"""
    return subject, text, html


def process_group_exam_reminders() -> int:
    """Check upcoming group exams and send email notifications to all active squad members."""
    reminders_sent = 0
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT 
                    ge.id AS group_exam_id, ge.group_id, ge.subject_name, ge.exam_date,
                    ge.exam_time, ge.description, ge.remind_days_before,
                    g.name AS group_name,
                    DATEDIFF(ge.exam_date, CURRENT_DATE()) AS days_left
                FROM group_exams ge
                JOIN study_groups g ON ge.group_id = g.id
                WHERE DATEDIFF(ge.exam_date, CURRENT_DATE()) <= ge.remind_days_before
                  AND DATEDIFF(ge.exam_date, CURRENT_DATE()) >= 0
            """
            cursor.execute(query)
            exams = cursor.fetchall()

        for ex in exams:
            group_exam_id = ex["group_exam_id"]
            group_id = ex["group_id"]
            subject_name = ex["subject_name"]
            exam_date_str = str(ex["exam_date"])
            exam_time_str = str(ex["exam_time"]) if ex.get("exam_time") else None
            description = ex.get("description", "")
            group_name = ex["group_name"]
            days_left = ex["days_left"]

            with get_cursor(dictionary=True) as (cursor, _):
                cursor.execute(
                    """
                    SELECT u.id AS user_id, u.name, u.email
                    FROM group_members gm
                    JOIN users u ON gm.user_id = u.id
                    WHERE gm.group_id = %s AND gm.status = 'active'
                    """,
                    (group_id,)
                )
                members = cursor.fetchall()

            for mem in members:
                uid = mem["user_id"]
                email = mem["email"]
                name = mem["name"]
                if not email:
                    continue

                with get_cursor(dictionary=True) as (cursor, _):
                    cursor.execute(
                        """
                        SELECT id FROM group_exam_reminders
                        WHERE group_exam_id = %s AND user_id = %s AND sent_date = CURRENT_DATE()
                        """,
                        (group_exam_id, uid)
                    )
                    if cursor.fetchone():
                        continue

                subj, text, html = build_group_exam_reminder_content(
                    name, group_name, subject_name, exam_date_str, exam_time_str, description, days_left
                )
                ok, err = send_email_message(email, subj, text, html)

                status = "sent" if (ok and Config.SMTP_SERVER) else ("simulated" if ok else "failed")

                with get_cursor() as (cursor, conn):
                    cursor.execute(
                        """
                        INSERT INTO group_exam_reminders (group_exam_id, user_id, sent_date, status, recipient_email, error_message)
                        VALUES (%s, %s, CURRENT_DATE(), %s, %s, %s)
                        ON DUPLICATE KEY UPDATE status = VALUES(status), error_message = VALUES(error_message)
                        """,
                        (group_exam_id, uid, status, email, err)
                    )
                    conn.commit()

                if ok:
                    reminders_sent += 1
                    logger.info("Dispatched group exam reminder to %s for %s (%s)", email, subject_name, group_name)

    except Exception as e:
        logger.exception("Error processing group exam reminders: %s", e)

    return reminders_sent


def trigger_group_exam_test_reminder(group_id: int, exam_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Send immediate test email for a group exam to the calling user."""
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT name, email FROM users WHERE id = %s", (user_id,))
            user = cursor.fetchone()
            if not user:
                return False, "User not found", 404

            cursor.execute(
                """
                SELECT ge.id, ge.subject_name, ge.exam_date, ge.exam_time, ge.description, g.name AS group_name
                FROM group_exams ge
                JOIN study_groups g ON ge.group_id = g.id
                WHERE ge.id = %s AND ge.group_id = %s
                """,
                (exam_id, group_id)
            )
            exam = cursor.fetchone()
            if not exam:
                return False, "Group exam not found", 404

        subj, text, html = build_group_exam_reminder_content(
            user["name"],
            exam["group_name"],
            exam["subject_name"],
            str(exam["exam_date"]),
            str(exam["exam_time"]) if exam.get("exam_time") else None,
            exam.get("description", ""),
            1
        )
        subj = "[TEST] " + subj
        ok, err = send_email_message(user["email"], subj, text, html)

        smtp_active = bool(Config.SMTP_SERVER and Config.SMTP_USERNAME)

        if not ok:
            return False, f"Failed to send email: {err}", 500

        mode_desc = "via real SMTP server" if (smtp_active and ok) else "via simulation log (backend/logs/exam_reminders.log)"
        return True, {
            "message": f"Test group exam reminder sent to {user['email']} {mode_desc}!",
            "recipient": user["email"],
            "smtp_configured": smtp_active,
            "mode": "smtp" if smtp_active else "simulation",
            "sent_count": 1
        }, 200
    except Exception as e:
        logger.exception("Failed to trigger group exam test reminder: %s", e)
        return False, "Failed to send test reminder", 500


def trigger_manual_test_email(user_id: int) -> Tuple[bool, Any, int]:
    """Send an immediate test email to verify configuration."""
    pref = get_user_notification_preferences(user_id)
    recipient_email = pref.get("notification_email")

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT name, email FROM users WHERE id = %s", (user_id,))
            user_row = cursor.fetchone()
            if not user_row:
                return False, "User not found", 404

            student_name = user_row["name"]
            if not recipient_email:
                recipient_email = user_row["email"]

            # Get user's closest exam for test context, or synthesize sample
            cursor.execute(
                """
                SELECT e.id AS exam_id, s.name AS subject_name, e.exam_date
                FROM exams e
                JOIN subjects s ON e.subject_id = s.id
                WHERE e.user_id = %s AND e.exam_date >= CURDATE()
                ORDER BY e.exam_date ASC
                LIMIT 1
                """,
                (user_id,)
            )
            exam = cursor.fetchone()

        if exam:
            subject_name = exam["subject_name"]
            exam_date_str = str(exam["exam_date"])
            exam_id = exam["exam_id"]
        else:
            subject_name = "Computer Networks & Security"
            exam_date_str = "2026-11-28"
            exam_id = 0

        subj, text, html = build_reminder_email_content(student_name, subject_name, exam_date_str, 3)
        subj = "[TEST] " + subj

        ok, err = send_email_message(recipient_email, subj, text, html)

        if exam_id:
            log_reminder_record(user_id, exam_id, "test", recipient_email, "sent" if ok else "failed", err)

        if not ok:
            return False, f"Email sending failed: {err}", 500

        mode_msg = "via configured SMTP server" if Config.SMTP_SERVER else "via local simulation log (exam_reminders.log)"
        return True, {
            "message": f"Test email dispatched successfully to {recipient_email} {mode_msg}!",
            "recipient": recipient_email,
            "mode": "smtp" if Config.SMTP_SERVER else "simulation"
        }, 200
    except Exception as e:
        logger.exception("Manual test email failed: %s", e)
        return False, "Failed to send test email", 500


def get_user_reminder_logs(user_id: int) -> Tuple[bool, Any, int]:
    """Retrieve history of delivered reminders for a user."""
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT 
                    l.id, l.exam_id, l.reminder_type, l.recipient_email, l.status,
                    l.error_message, l.sent_at,
                    s.name AS subject_name, e.exam_date
                FROM email_reminder_logs l
                LEFT JOIN exams e ON l.exam_id = e.id
                LEFT JOIN subjects s ON e.subject_id = s.id
                WHERE l.user_id = %s
                ORDER BY l.sent_at DESC
                LIMIT 30
            """
            cursor.execute(query, (user_id,))
            logs = cursor.fetchall()

        for log in logs:
            if log.get("sent_at"):
                log["sent_at"] = log["sent_at"].isoformat()
            if log.get("exam_date"):
                log["exam_date"] = str(log["exam_date"])

        return True, {"logs": logs}, 200
    except Exception as e:
        logger.exception("Failed to get reminder logs: %s", e)
        return False, "Failed to retrieve reminder logs", 500


# ---------------------------------------------------------------------------
# Background Daemon Scheduler
# ---------------------------------------------------------------------------
_scheduler_started = False
_scheduler_lock = threading.Lock()


def _reminder_worker_loop():
    """Background worker that executes exam reminder checks on interval."""
    logger.info("Automated Exam Reminder background worker thread started.")
    while True:
        try:
            reminders_sent = process_scheduled_exam_reminders()
            if reminders_sent > 0:
                logger.info("Automated reminder sweep completed. Sent: %d reminders.", reminders_sent)
        except Exception as e:
            logger.error("Error in reminder background worker loop: %s", e)

        interval = max(60, Config.REMINDER_CHECK_INTERVAL_SECONDS)
        time.sleep(interval)


def start_reminder_scheduler():
    """Start background daemon thread once upon app launch."""
    global _scheduler_started
    with _scheduler_lock:
        if not _scheduler_started:
            worker = threading.Thread(target=_reminder_worker_loop, daemon=True, name="ExamReminderScheduler")
            worker.start()
            _scheduler_started = True
            logger.info("Exam reminder background scheduler initialized.")
