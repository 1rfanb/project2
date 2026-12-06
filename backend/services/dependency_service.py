"""
Topic Dependency Mapping Service.
Manages prerequisite relationships between curriculum topics.
Provides:
1. Directed dependency graph representation
2. Circular dependency detection (DFS cycle check)
3. Recommended learning order via Topological Sort
4. Incomplete prerequisite warnings
5. Safe AI/heuristic suggestion generation marked with is_ai_suggested=True
"""
import logging
from collections import defaultdict, deque
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def detect_cycle_in_graph(adj_list):
    """Detect if directed graph contains a cycle using DFS coloring."""
    # 0 = unvisited, 1 = visiting, 2 = visited
    state = defaultdict(int)

    def dfs(node):
        state[node] = 1
        for neighbor in adj_list.get(node, []):
            if state[neighbor] == 1:
                return True
            if state[neighbor] == 0:
                if dfs(neighbor):
                    return True
        state[node] = 2
        return False

    for node in list(adj_list.keys()):
        if state[node] == 0:
            if dfs(node):
                return True
    return False


def get_subject_dependency_graph(user_id, subject_id):
    """
    Fetch all topics and their prerequisite relationships for a subject.
    Returns nodes, edges, cycle status, recommended study order, and incomplete prerequisites.
    """
    with get_cursor(dictionary=True) as (cursor, _):
        # Verify subject ownership
        cursor.execute("SELECT id, name FROM subjects WHERE id = %s AND user_id = %s", (subject_id, user_id))
        subject = cursor.fetchone()
        if not subject:
            return None, "Subject not found or unauthorized"

        # Fetch all topics for subject
        cursor.execute("""
            SELECT 
                t.id, t.topic_name, t.difficulty, t.status,
                u.unit_name, m.module_name,
                COALESCE(tm.understanding_score, t.confidence_level, 2) AS score,
                COALESCE(tm.mastery_status, 'not_started') AS mastery_status
            FROM topics t
            LEFT JOIN units u ON t.unit_id = u.id
            LEFT JOIN modules m ON u.module_id = m.id
            LEFT JOIN topic_mastery tm ON tm.topic_id = t.id AND tm.user_id = %s
            WHERE t.subject_id = %s
            ORDER BY t.id ASC
        """, (user_id, subject_id))
        topics = cursor.fetchall()
        topic_map = {t["id"]: t for t in topics}

        # Fetch dependencies
        cursor.execute("""
            SELECT id, topic_id, prerequisite_topic_id, dependency_type, is_ai_suggested
            FROM topic_dependencies
            WHERE subject_id = %s
        """, (subject_id,))
        edges = cursor.fetchall()

    # Build adjacency list: prereq -> topic (learning flow)
    adj = defaultdict(list)
    in_degree = defaultdict(int)
    for t in topics:
        in_degree[t["id"]] = 0

    prereq_lookup = defaultdict(list)
    for edge in edges:
        p_id = edge["prerequisite_topic_id"]
        t_id = edge["topic_id"]
        adj[p_id].append(t_id)
        in_degree[t_id] += 1
        prereq_lookup[t_id].append(p_id)

    # Check for cycles
    has_cycle = detect_cycle_in_graph(adj)

    # Topological Sort for recommended learning order (Kahn's algorithm)
    recommended_order = []
    if not has_cycle:
        queue = deque([tid for tid, deg in in_degree.items() if deg == 0])
        # Sort queue by topic difficulty/order
        while queue:
            curr = queue.popleft()
            if curr in topic_map:
                recommended_order.append({
                    "id": curr,
                    "name": topic_map[curr]["topic_name"],
                    "difficulty": topic_map[curr]["difficulty"],
                    "status": topic_map[curr]["status"]
                })
            for neighbor in adj.get(curr, []):
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

    # Evaluate incomplete prerequisites for each topic
    nodes = []
    for t in topics:
        tid = t["id"]
        prereqs = prereq_lookup.get(tid, [])
        unmet_prereqs = []
        for pid in prereqs:
            p_topic = topic_map.get(pid)
            if p_topic and p_topic["status"] != "completed":
                unmet_prereqs.append({
                    "id": pid,
                    "name": p_topic["topic_name"],
                    "status": p_topic["status"]
                })

        nodes.append({
            **t,
            "prerequisites": prereqs,
            "has_unmet_prerequisites": len(unmet_prereqs) > 0,
            "unmet_prerequisites": unmet_prereqs
        })

    return {
        "subject_id": subject_id,
        "subject_name": subject["name"],
        "has_circular_dependency": has_cycle,
        "nodes": nodes,
        "edges": edges,
        "recommended_learning_order": recommended_order
    }, None


def add_topic_dependency(user_id, subject_id, topic_id, prerequisite_topic_id, dependency_type="required", is_ai=False):
    """Add a dependency relationship, preventing self-references and cycles."""
    if topic_id == prerequisite_topic_id:
        return None, "A topic cannot be a prerequisite of itself"

    with get_cursor(dictionary=True) as (cursor, conn):
        # Verify ownership
        cursor.execute("SELECT id FROM subjects WHERE id = %s AND user_id = %s", (subject_id, user_id))
        if not cursor.fetchone():
            return None, "Subject not found or unauthorized"

        # Check existing edges to ensure adding this won't create a cycle
        cursor.execute("SELECT prerequisite_topic_id, topic_id FROM topic_dependencies WHERE subject_id = %s", (subject_id,))
        existing_edges = cursor.fetchall()

        adj = defaultdict(list)
        for e in existing_edges:
            adj[e["prerequisite_topic_id"]].append(e["topic_id"])
        adj[prerequisite_topic_id].append(topic_id)

        if detect_cycle_in_graph(adj):
            return None, "Cannot add dependency: It introduces a circular dependency cycle."

        cursor.execute("""
            INSERT INTO topic_dependencies (subject_id, topic_id, prerequisite_topic_id, dependency_type, is_ai_suggested)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE dependency_type = VALUES(dependency_type)
        """, (subject_id, topic_id, prerequisite_topic_id, dependency_type, bool(is_ai)))
        edge_id = cursor.lastrowid
        conn.commit()

    return {"id": edge_id, "topic_id": topic_id, "prerequisite_topic_id": prerequisite_topic_id}, None


def remove_topic_dependency(user_id, dependency_id):
    """Remove a topic dependency relationship."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("""
            SELECT td.id FROM topic_dependencies td
            JOIN subjects s ON td.subject_id = s.id
            WHERE td.id = %s AND s.user_id = %s
        """, (dependency_id, user_id))
        if not cursor.fetchone():
            return None, "Dependency not found or unauthorized"

        cursor.execute("DELETE FROM topic_dependencies WHERE id = %s", (dependency_id,))
        conn.commit()

    return {"success": True, "message": "Dependency removed"}, None


def generate_suggested_dependencies(user_id, subject_id):
    """
    Generate heuristic-based curriculum prerequisite suggestions.
    Links sequential topics in the same unit or lower-difficulty topics to higher-difficulty topics.
    Clearly marks records with is_ai_suggested=True.
    """
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute("""
            SELECT t.id, t.topic_name, t.difficulty, t.unit_id
            FROM topics t
            JOIN subjects s ON t.subject_id = s.id
            WHERE s.id = %s AND s.user_id = %s
            ORDER BY t.unit_id ASC, t.difficulty ASC, t.id ASC
        """, (subject_id, user_id))
        topics = cursor.fetchall()

    created_suggestions = []
    # Link sequential topics within each unit
    unit_groups = defaultdict(list)
    for t in topics:
        unit_groups[t["unit_id"]].append(t)

    for uid, u_topics in unit_groups.items():
        for i in range(len(u_topics) - 1):
            prereq = u_topics[i]
            target = u_topics[i + 1]
            res, err = add_topic_dependency(user_id, subject_id, target["id"], prereq["id"], "recommended", is_ai=True)
            if not err:
                created_suggestions.append({
                    "prerequisite": prereq["topic_name"],
                    "target": target["topic_name"],
                    "is_ai_suggested": True
                })

    return {"suggestions_created": len(created_suggestions), "suggestions": created_suggestions}, None
