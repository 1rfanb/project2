"""
Automatic Visual Mind Map Generation Service.
Transforms database curriculum (Subject -> Modules -> Units -> Topics -> Key Concepts)
into interactive hierarchical mind map tree data.
Attaches completion status, difficulty ratings, and weak topic alerts to nodes.
"""
import json
import logging
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def generate_subject_mindmap(user_id, subject_id):
    """
    Build hierarchical mind map data structure for a subject.
    Structure:
    Root (Subject) -> Children (Modules) -> Children (Units) -> Children (Topics).
    """
    with get_cursor(dictionary=True) as (cursor, _):
        # Fetch subject
        cursor.execute("SELECT id, name, difficulty FROM subjects WHERE id = %s AND user_id = %s", (subject_id, user_id))
        subject = cursor.fetchone()
        if not subject:
            return None, "Subject not found or unauthorized"

        # Fetch modules
        cursor.execute("""
            SELECT id, module_name, module_number
            FROM modules
            WHERE subject_id = %s
            ORDER BY module_number ASC
        """, (subject_id,))
        modules = cursor.fetchall()

        # Fetch units
        cursor.execute("""
            SELECT u.id, u.module_id, u.unit_name, u.unit_number
            FROM units u
            JOIN modules m ON u.module_id = m.id
            WHERE m.subject_id = %s
            ORDER BY u.unit_number ASC
        """, (subject_id,))
        units = cursor.fetchall()

        # Fetch topics with mastery
        cursor.execute("""
            SELECT 
                t.id, t.unit_id, t.topic_name, t.difficulty, t.status,
                COALESCE(tm.mastery_status, 'not_started') AS mastery_status,
                COALESCE(tm.understanding_score, t.confidence_level, 2) AS understanding_score
            FROM topics t
            LEFT JOIN topic_mastery tm ON tm.topic_id = t.id AND tm.user_id = %s
            WHERE t.subject_id = %s
            ORDER BY t.topic_number ASC
        """, (user_id, subject_id))
        topics = cursor.fetchall()

    # Organize topics by unit_id
    topics_by_unit = {}
    for t in topics:
        uid = t["unit_id"]
        if uid not in topics_by_unit:
            topics_by_unit[uid] = []
        topics_by_unit[uid].append({
            "id": f"topic_{t['id']}",
            "topic_id": t["id"],
            "name": t["topic_name"],
            "type": "topic",
            "difficulty": t["difficulty"],
            "status": t["status"],
            "mastery_status": t["mastery_status"],
            "understanding_score": t["understanding_score"],
            "is_weak": (t["understanding_score"] <= 2 or t["mastery_status"] == "needs_improvement")
        })

    # Organize units by module_id
    units_by_module = {}
    for u in units:
        mid = u["module_id"]
        if mid not in units_by_module:
            units_by_module[mid] = []
        u_topics = topics_by_unit.get(u["id"], [])
        units_by_module[mid].append({
            "id": f"unit_{u['id']}",
            "name": f"Unit {u['unit_number']}: {u['unit_name']}",
            "type": "unit",
            "children": u_topics
        })

    # Build modules level
    module_nodes = []
    for m in modules:
        m_units = units_by_module.get(m["id"], [])
        module_nodes.append({
            "id": f"module_{m['id']}",
            "name": f"Module {m['module_number']}: {m['module_name']}",
            "type": "module",
            "children": m_units
        })

    if topics_by_unit.get(None):
        module_nodes.append({
            "id": "module_general",
            "name": "General Topics",
            "type": "module",
            "children": topics_by_unit[None]
        })

    # Root tree
    tree = {
        "id": f"subject_{subject['id']}",
        "name": subject["name"],
        "difficulty": subject["difficulty"],
        "type": "subject",
        "children": module_nodes
    }

    return tree, None


def save_user_mindmap_layout(user_id, subject_id, title, layout_data):
    """Save or update student's customized mind map layout and node positions."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT id FROM subjects WHERE id = %s AND user_id = %s", (subject_id, user_id))
        if not cursor.fetchone():
            return None, "Subject not found or unauthorized"

        layout_json = json.dumps(layout_data) if not isinstance(layout_data, str) else layout_data

        cursor.execute("""
            INSERT INTO mind_maps (user_id, subject_id, title, layout_data)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE 
                title = VALUES(title),
                layout_data = VALUES(layout_data),
                updated_at = NOW()
        """, (user_id, subject_id, title or "Subject Mind Map", layout_json))
        conn.commit()

    return {"success": True, "message": "Mind map layout saved successfully"}, None
