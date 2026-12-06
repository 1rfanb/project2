"""
Migration 006 Runner: Group Folders & Resource Organization
Applies 006_group_folders.sql, provisions the 8 default folders for any existing groups,
and maps existing group_resources to their corresponding default folders.
"""
import sys
import os
import logging

basedir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, basedir)

from database.connection import get_cursor

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migration_006")

DEFAULT_FOLDERS = [
    ("Notes", "Lecture notes, summary sheets, and class notes", "bi-journal-text"),
    ("Previous Year Questions (PYQs)", "University & board previous year question papers", "bi-file-earmark-text"),
    ("Model Question Papers", "Practice sample papers and mock tests", "bi-file-earmark-ruled"),
    ("Syllabus", "Official curriculum and syllabus breakdowns", "bi-list-columns-reverse"),
    ("Assignments", "Coursework assignments, homework, and problem sets", "bi-clipboard-check"),
    ("Study Materials", "Textbook chapters, reference books, and guides", "bi-book-half"),
    ("Important Questions", "High-yield topics and curated question banks", "bi-patch-question"),
    ("Other Resources", "General documents, cheat sheets, and references", "bi-folder-symlink"),
]


def run_migration_006():
    logger.info("Running Migration 006: Group Folders...")

    # Step 1: Execute SQL migration file statements
    sql_path = os.path.join(os.path.dirname(__file__), "migrations", "006_group_folders.sql")
    with open(sql_path, "r", encoding="utf-8") as f:
        sql_content = f.read()

    # Split on semicolons or execute statements
    with get_cursor() as (cursor, conn):
        for raw_stmt in sql_content.split(";"):
            stmt = raw_stmt.strip()
            if not stmt:
                continue
            try:
                cursor.execute(stmt)
            except Exception as e:
                logger.warning("Statement warning/skip: %s\nError: %s", stmt[:60], e)
        conn.commit()
    logger.info("Schema update for group_folders completed.")

    # Step 2: Auto-provision 8 default folders for every existing study group
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT id, owner_id FROM study_groups")
        groups = cursor.fetchall()
        logger.info("Found %d study groups to check/provision default folders.", len(groups))

        for grp in groups:
            gid = grp["id"]
            owner_id = grp.get("owner_id")

            # Check existing folders for this group
            cursor.execute("SELECT name FROM group_folders WHERE group_id = %s", (gid,))
            existing_names = {r["name"].lower() for r in cursor.fetchall()}

            for name, desc, icon in DEFAULT_FOLDERS:
                if name.lower() not in existing_names:
                    cursor.execute(
                        """
                        INSERT INTO group_folders (group_id, name, description, icon, is_default, created_by)
                        VALUES (%s, %s, %s, %s, TRUE, %s)
                        """,
                        (gid, name, desc, icon, owner_id)
                    )
        conn.commit()
    logger.info("Default folders provisioned.")

    # Step 3: Backfill group_resources with missing folder_id
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT id, group_id, resource_type FROM group_resources WHERE folder_id IS NULL")
        orphaned = cursor.fetchall()
        logger.info("Found %d group resources without folder_id to backfill.", len(orphaned))

        for res in orphaned:
            rid = res["id"]
            gid = res["group_id"]
            rtype = (res.get("resource_type") or "notes").lower()

            target_folder_name = "Notes"
            if rtype == "pyq":
                target_folder_name = "Previous Year Questions (PYQs)"
            elif rtype == "assignment":
                target_folder_name = "Assignments"
            elif rtype in ("guide", "reference"):
                target_folder_name = "Study Materials"

            # Find matching folder
            cursor.execute(
                "SELECT id FROM group_folders WHERE group_id = %s AND (name = %s OR name LIKE %s) LIMIT 1",
                (gid, target_folder_name, f"%{target_folder_name[:5]}%")
            )
            folder_row = cursor.fetchone()
            if folder_row:
                cursor.execute(
                    "UPDATE group_resources SET folder_id = %s WHERE id = %s",
                    (folder_row["id"], rid)
                )
            else:
                # Fallback to Other Resources or any default folder
                cursor.execute(
                    "SELECT id FROM group_folders WHERE group_id = %s ORDER BY id ASC LIMIT 1",
                    (gid,)
                )
                any_folder = cursor.fetchone()
                if any_folder:
                    cursor.execute(
                        "UPDATE group_resources SET folder_id = %s WHERE id = %s",
                        (any_folder["id"], rid)
                    )
        conn.commit()
    logger.info("Migration 006 complete!")


if __name__ == "__main__":
    run_migration_006()
