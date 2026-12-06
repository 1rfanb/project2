"""
Exam Readiness Prediction & Diagnostic Service.
Calculates an explainable, transparent readiness indicator based on:
1. Syllabus Completion (25%)
2. Student Confidence & Understanding (20%)
3. Mock Examination Accuracy (25%)
4. Revision Frequency & Consistency (15%)
5. Remaining Time vs. Unstudied Content (15%)
Provides subject-wise, module-wise breakdown, strong/weak areas, and clear educational disclaimers.
"""
from datetime import date
from database.connection import get_cursor

DISCLAIMER_TEXT = (
    "Educational Notice: The Exam Readiness Indicator is an analytical study preparation diagnostic "
    "based on syllabus progress, mock test accuracy, and revision consistency. It is designed to guide "
    "study prioritization and does not constitute a guaranteed examination score or result."
)


def compute_exam_readiness(user_id, subject_id=None):
    """Calculate comprehensive exam readiness index for user and subjects."""
    today = date.today()

    with get_cursor(dictionary=True) as (cursor, _):
        # 1. Fetch subjects
        params = [user_id]
        subj_clause = ""
        if subject_id:
            subj_clause = "AND s.id = %s"
            params.append(subject_id)

        cursor.execute(f"""
            SELECT s.id, s.name, s.difficulty,
                   (SELECT MIN(exam_date) FROM exams e WHERE e.subject_id = s.id AND e.user_id = %s) AS exam_date
            FROM subjects s
            WHERE s.user_id = %s {subj_clause}
        """, (user_id, *params))
        subjects = cursor.fetchall()

        if not subjects:
            return {
                "overall_readiness_score": 0,
                "readiness_tier": "Not Started",
                "disclaimer": DISCLAIMER_TEXT,
                "subjects": [],
                "strong_topics": [],
                "weak_topics": [],
                "urgent_actions": []
            }

        subject_summaries = []
        all_strong = []
        all_weak = []
        all_urgent = []

        total_weighted_score = 0.0

        for subj in subjects:
            sid = subj["id"]
            sname = subj["name"]
            exam_d = subj["exam_date"]

            days_left = (exam_d - today).days if exam_d else None

            # Fetch topics for subject
            cursor.execute("""
                SELECT 
                    t.id, t.topic_name, t.difficulty, t.status,
                    COALESCE(t.confidence_level, 2) AS confidence_level,
                    COALESCE(tm.understanding_score, t.confidence_level, 2) AS score,
                    COALESCE(tm.quiz_accuracy, 0.0) AS quiz_acc,
                    COALESCE(tm.mock_test_attempts, 0) AS attempts,
                    COALESCE(tm.revision_count, 0) AS rev_count,
                    COALESCE(tm.mastery_status, 'not_started') AS mastery_status
                FROM topics t
                LEFT JOIN topic_mastery tm ON tm.topic_id = t.id AND tm.user_id = %s
                WHERE t.subject_id = %s
            """, (user_id, sid))
            topics = cursor.fetchall()

            total_t = len(topics)
            if total_t == 0:
                subject_summaries.append({
                    "subject_id": sid,
                    "subject_name": sname,
                    "readiness_score": 0,
                    "syllabus_completion_pct": 0,
                    "avg_confidence": 0,
                    "mock_accuracy_pct": 0,
                    "revision_score": 0,
                    "days_until_exam": days_left
                })
                continue

            completed_t = sum(1 for t in topics if t["status"] == "completed")
            completion_pct = round((completed_t / total_t) * 100, 1)

            avg_conf = round(sum(t["score"] for t in topics) / total_t, 2)
            conf_pct = round((avg_conf / 5.0) * 100, 1)

            # Mock test accuracy for subject
            cursor.execute("""
                SELECT AVG(accuracy_percentage) AS avg_acc, COUNT(*) AS cnt
                FROM mock_test_attempts a
                JOIN mock_tests m ON a.mock_test_id = m.id
                WHERE a.user_id = %s AND m.subject_id = %s AND a.status = 'completed'
            """, (user_id, sid))
            mock_row = cursor.fetchone() or {}
            mock_acc = float(mock_row.get("avg_acc") or 0.0)
            has_mocks = int(mock_row.get("cnt") or 0) > 0

            # Revision score
            revised_count = sum(1 for t in topics if t["rev_count"] >= 1)
            revision_pct = round((revised_count / total_t) * 100, 1)

            # Countdown factor: urgency penalty if exam close and completion low
            time_factor = 100.0
            if days_left is not None:
                if days_left <= 3 and completion_pct < 60:
                    time_factor = 40.0
                elif days_left <= 7 and completion_pct < 75:
                    time_factor = 60.0
                elif days_left <= 14:
                    time_factor = 80.0

            # Weighted Formula:
            # Completion (25%) + Confidence (20%) + Mock Accuracy (25%) + Revision (15%) + Time factor (15%)
            # If no mock exams taken yet, rebalance weights smoothly:
            if not has_mocks:
                score = (completion_pct * 0.35) + (conf_pct * 0.30) + (revision_pct * 0.20) + (time_factor * 0.15)
            else:
                score = (completion_pct * 0.25) + (conf_pct * 0.20) + (mock_acc * 0.25) + (revision_pct * 0.15) + (time_factor * 0.15)

            score = max(0.0, min(100.0, round(score, 1)))
            total_weighted_score += score

            # Identify strong and weak
            for t in topics:
                if t["score"] >= 4 and (t["status"] == "completed" or t["quiz_acc"] >= 80):
                    all_strong.append({"topic_name": t["topic_name"], "subject_name": sname, "score": t["score"]})
                elif t["score"] <= 2 or (t["attempts"] > 0 and t["quiz_acc"] < 60):
                    all_weak.append({"topic_name": t["topic_name"], "subject_name": sname, "score": t["score"]})

            if days_left is not None and days_left <= 5 and completion_pct < 70:
                all_urgent.append({
                    "subject_name": sname,
                    "message": f"Exam in {days_left} days! Syllabus completion is {completion_pct}%. Focus on high-yield topics."
                })

            subject_summaries.append({
                "subject_id": sid,
                "subject_name": sname,
                "readiness_score": score,
                "syllabus_completion_pct": completion_pct,
                "avg_confidence": avg_conf,
                "mock_accuracy_pct": round(mock_acc, 1),
                "revision_pct": revision_pct,
                "days_until_exam": days_left
            })

    overall = round(total_weighted_score / len(subjects), 1) if subjects else 0.0

    if overall >= 85:
        tier = "Excellent Preparedness"
    elif overall >= 70:
        tier = "Good Progress"
    elif overall >= 50:
        tier = "Moderate — Needs Acceleration"
    else:
        tier = "Critical Attention Required"

    return {
        "overall_readiness_score": overall,
        "readiness_tier": tier,
        "factors": {
            "syllabus_completion_weight": "25%",
            "student_confidence_weight": "20%",
            "mock_accuracy_weight": "25%",
            "revision_consistency_weight": "15%",
            "exam_countdown_weight": "15%"
        },
        "disclaimer": DISCLAIMER_TEXT,
        "subjects": subject_summaries,
        "strong_topics": all_strong[:8],
        "weak_topics": all_weak[:8],
        "urgent_actions": all_urgent
    }
