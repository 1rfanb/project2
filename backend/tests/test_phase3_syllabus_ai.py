"""
Phase 3 Test Suite: Multi-Format Syllabus Upload, AI/Heuristic Extraction, Staging & Confirmation.
Tests:
1. Multi-format file security and magic byte validation (PDF, DOCX, PNG, JPG).
2. Pydantic syllabus schema validation and deterministic fallback parser.
3. Multi-format document text extraction engine.
4. Auto-staging syllabus analysis on document upload.
5. POST /api/syllabus/analyze/<document_id> endpoint.
6. GET /api/syllabus/analysis/<document_id> review endpoint.
7. PUT /api/syllabus/analysis/<document_id> student editing endpoint.
8. POST /api/syllabus/confirm/<document_id> curriculum synchronization into MySQL modules, units, and topics.
9. Authorization and IDOR protection across all syllabus routes.
"""
import io
import os
import sys
import json
import docx
import unittest
from werkzeug.datastructures import FileStorage

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from config import Config
from database.connection import get_cursor
from middleware.auth import generate_auth_token
from utils.file_security import validate_document_upload, validate_pdf_upload
from services.syllabus_extractor import extract_document_text, extract_text_from_docx
from services.ai_syllabus_service import (
    parse_and_structure_syllabus,
    fallback_parse_syllabus,
    SyllabusExtractionResult,
    UnitItem,
    TopicItem,
)


class TestPhase3SyllabusAI(unittest.TestCase):
    doc_id = None
    analysis_id = None

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()

        # Create test users and subjects in MySQL
        with get_cursor(dictionary=True) as (cursor, conn):
            # User 1
            cursor.execute("SELECT id FROM users WHERE email = 'phase3_user1@test.com'")
            u1 = cursor.fetchone()
            if not u1:
                cursor.execute(
                    "INSERT INTO users (name, email, password) VALUES ('Phase3 User1', 'phase3_user1@test.com', 'scrypt:test_hash')"
                )
                cls.user1_id = cursor.lastrowid
            else:
                cls.user1_id = u1["id"]

            # User 2 (for IDOR tests)
            cursor.execute("SELECT id FROM users WHERE email = 'phase3_user2@test.com'")
            u2 = cursor.fetchone()
            if not u2:
                cursor.execute(
                    "INSERT INTO users (name, email, password) VALUES ('Phase3 User2', 'phase3_user2@test.com', 'scrypt:test_hash')"
                )
                cls.user2_id = cursor.lastrowid
            else:
                cls.user2_id = u2["id"]

            # Subject for User 1
            cursor.execute("SELECT id FROM subjects WHERE user_id = %s AND name = 'Cloud Computing'", (cls.user1_id,))
            s1 = cursor.fetchone()
            if not s1:
                cursor.execute(
                    "INSERT INTO subjects (user_id, name) VALUES (%s, 'Cloud Computing')",
                    (cls.user1_id,)
                )
                cls.subject1_id = cursor.lastrowid
            else:
                cls.subject1_id = s1["id"]

            conn.commit()

        # Clean prior test documents, analyses, and topics for clean slate
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("DELETE FROM documents WHERE user_id IN (%s, %s)", (cls.user1_id, cls.user2_id))
            cursor.execute("DELETE FROM topics WHERE subject_id = %s", (cls.subject1_id,))
            cursor.execute("DELETE FROM units WHERE module_id IN (SELECT id FROM modules WHERE subject_id = %s)", (cls.subject1_id,))
            cursor.execute("DELETE FROM modules WHERE subject_id = %s", (cls.subject1_id,))
            conn.commit()

        cls.headers1 = {"Authorization": f"Bearer {generate_auth_token(cls.user1_id, 'phase3_user1@test.com')}"}
        cls.headers2 = {"Authorization": f"Bearer {generate_auth_token(cls.user2_id, 'phase3_user2@test.com')}"}

    def test_01_file_magic_validation(self):
        """Test file validation against magic bytes for PDF, DOCX, PNG, JPG, and rejection of invalid signatures."""
        # 1. Valid PDF
        pdf_file = FileStorage(
            stream=io.BytesIO(b"%PDF-1.4 sample pdf content"),
            filename="syllabus.pdf",
            content_type="application/pdf"
        )
        ok, err = validate_document_upload(pdf_file)
        self.assertTrue(ok)
        self.assertIsNone(err)

        # 2. Valid DOCX
        docx_file = FileStorage(
            stream=io.BytesIO(b"PK\x03\x04\x14\x00\x06\x00mock docx content"),
            filename="syllabus.docx",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        ok, err = validate_document_upload(docx_file)
        self.assertTrue(ok)
        self.assertIsNone(err)

        # 3. Valid PNG
        png_file = FileStorage(
            stream=io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"),
            filename="syllabus_scan.png",
            content_type="image/png"
        )
        ok, err = validate_document_upload(png_file)
        self.assertTrue(ok)
        self.assertIsNone(err)

        # 4. Valid JPEG
        jpg_file = FileStorage(
            stream=io.BytesIO(b"\xff\xd8\xff\xe0\x00\x10JFIF"),
            filename="syllabus_photo.jpg",
            content_type="image/jpeg"
        )
        ok, err = validate_document_upload(jpg_file)
        self.assertTrue(ok)
        self.assertIsNone(err)

        # 5. Invalid extension (e.g. .exe or .sh)
        exe_file = FileStorage(
            stream=io.BytesIO(b"MZ\x90\x00"),
            filename="malicious.exe"
        )
        ok, err = validate_document_upload(exe_file)
        self.assertFalse(ok)
        self.assertIn("File type not permitted", err)

        # 6. Spoofed PDF (extension .pdf but bad header)
        spoofed = FileStorage(
            stream=io.BytesIO(b"NOT_A_PDF"),
            filename="bad.pdf"
        )
        ok, err = validate_document_upload(spoofed)
        self.assertFalse(ok)
        self.assertIn("Header signature does not match", err)

    def test_02_pydantic_schema_and_heuristic_fallback(self):
        """Test syllabus Pydantic parsing and deterministic fallback structuring."""
        raw_syllabus_text = """
        CLOUD COMPUTING SYLLABUS
        UNIT I: Introduction to Cloud Models
        - Cloud Characteristics: On-demand self-service, Broad network access, Resource pooling
        - Deployment Models: Public, Private, Hybrid, Community clouds

        UNIT II: Virtualization and Containerization
        - Virtual Machines: Hypervisors, Hardware virtualization, Emulation
        - Container Architecture: Docker basics, Container runtime, Microservices
        """

        result = parse_and_structure_syllabus(raw_syllabus_text, subject_name="Cloud Computing")
        self.assertIsInstance(result, SyllabusExtractionResult)
        self.assertEqual(len(result.units), 2)

        # Check Unit 1
        unit1 = result.units[0]
        self.assertEqual(unit1.unit_number, 1)
        self.assertIn("Cloud", unit1.unit_name)
        self.assertGreaterEqual(len(unit1.topics), 2)

        topic1 = unit1.topics[0]
        self.assertEqual(topic1.topic_name, "Cloud Characteristics")
        self.assertGreaterEqual(len(topic1.subtopics), 2)
        self.assertGreaterEqual(topic1.difficulty, 1)
        self.assertLessEqual(topic1.difficulty, 5)
        self.assertGreaterEqual(topic1.estimated_duration, 30)

        # Check serialization
        data = result.model_dump()
        self.assertIn("units", data)
        self.assertEqual(data["subject_name"], "Cloud Computing")

    def test_03_docx_extraction(self):
        """Test multi-format extraction from real in-memory DOCX document."""
        doc = docx.Document()
        doc.add_paragraph("UNIT 1: Foundations of Distributed Systems")
        doc.add_paragraph("- Scalability Principles: Horizontal scaling, Vertical scaling")
        doc.add_paragraph("- Consistency Models: Eventual consistency, Strong consistency")

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)

        # Save to temporary file
        temp_docx_path = os.path.join(Config.UPLOAD_FOLDER, "temp_test_syllabus.docx")
        with open(temp_docx_path, "wb") as f:
            f.write(buf.getvalue())

        try:
            text, pages, err = extract_document_text(temp_docx_path, "docx")
            self.assertIsNone(err)
            self.assertIn("Foundations of Distributed Systems", text)
            self.assertIn("Scalability Principles", text)
            self.assertGreaterEqual(pages, 1)
        finally:
            if os.path.exists(temp_docx_path):
                os.remove(temp_docx_path)

    def test_04_syllabus_upload_and_auto_staging(self):
        """Test uploading a syllabus DOCX document and verifying auto-staging in syllabus_analyses."""
        doc = docx.Document()
        doc.add_paragraph("UNIT I: Cloud Infrastructure")
        doc.add_paragraph("- Virtualization Architecture: Full virtualization, Para-virtualization")
        doc.add_paragraph("- Cloud Storage: Object storage, Block storage, File storage")
        doc.add_paragraph("UNIT II: Cloud Security")
        doc.add_paragraph("- Identity Management: IAM policies, Role-based access, MFA")

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)

        data = {
            "user_id": str(self.user1_id),
            "subject_id": str(self.subject1_id),
            "doc_type": "syllabus",
            "file": (buf, "cloud_syllabus.docx")
        }

        resp = self.client.post("/api/documents/upload", data=data, content_type="multipart/form-data", headers=self.headers1)
        self.assertEqual(resp.status_code, 201)
        payload = resp.get_json()

        self.assertIn("document_id", payload)
        self.assertEqual(payload["doc_type"], "syllabus")
        self.assertIn("analysis_id", payload)
        self.assertEqual(payload.get("syllabus_status"), "analyzed")

        TestPhase3SyllabusAI.doc_id = payload["document_id"]
        TestPhase3SyllabusAI.analysis_id = payload["analysis_id"]

        # Verify staging table record in MySQL
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                "SELECT id, status, extracted_data FROM syllabus_analyses WHERE id = %s",
                (self.analysis_id,)
            )
            analysis_row = cursor.fetchone()
            self.assertIsNotNone(analysis_row)
            self.assertEqual(analysis_row["status"], "analyzed")
            staged_json = json.loads(analysis_row["extracted_data"])
            self.assertIn("units", staged_json)
            self.assertGreaterEqual(len(staged_json["units"]), 1)

    def test_05_get_and_put_staged_analysis(self):
        """Test retrieving staged syllabus, editing it via PUT, and verifying updates."""
        # 1. GET analysis
        resp = self.client.get(f"/api/syllabus/analysis/{self.doc_id}?user_id={self.user1_id}", headers=self.headers1)
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["document_id"], self.doc_id)
        self.assertEqual(data["status"], "analyzed")

        extracted = data["extracted_data"]
        units = extracted["units"]
        self.assertGreaterEqual(len(units), 1)

        # 2. Modify staged syllabus (simulate student adding a new topic and editing difficulty)
        units[0]["topics"].append({
            "topic_name": "Serverless Computing & Lambda",
            "subtopics": ["FaaS", "Event-driven architecture"],
            "difficulty": 4,
            "estimated_duration": 90,
            "important_concepts": ["FaaS", "Cold Starts"],
            "learning_objectives": ["Build serverless applications"]
        })

        update_payload = {
            "user_id": self.user1_id,
            "subject_name": "Cloud Computing",
            "units": units
        }

        put_resp = self.client.put(
            f"/api/syllabus/analysis/{self.doc_id}",
            json=update_payload,
            headers=self.headers1
        )
        self.assertEqual(put_resp.status_code, 200)
        put_data = put_resp.get_json()
        self.assertEqual(put_data["message"], "Syllabus analysis updated successfully")

        # 3. Verify updated analysis has the newly added topic
        resp_after = self.client.get(f"/api/syllabus/analysis/{self.doc_id}?user_id={self.user1_id}", headers=self.headers1)
        after_data = resp_after.get_json()
        topic_names = [t["topic_name"] for t in after_data["extracted_data"]["units"][0]["topics"]]
        self.assertIn("Serverless Computing & Lambda", topic_names)

    def test_06_confirm_syllabus_and_curriculum_sync(self):
        """Test approving and confirming staged syllabus into modules, units, and topics in MySQL."""
        confirm_resp = self.client.post(
            f"/api/syllabus/confirm/{self.doc_id}",
            json={"user_id": self.user1_id},
            headers=self.headers1
        )
        self.assertEqual(confirm_resp.status_code, 200)
        confirm_data = confirm_resp.get_json()

        self.assertEqual(confirm_data["status"], "approved")
        self.assertGreaterEqual(confirm_data["topics_created"], 1)

        # Verify topics now exist in topics table for this subject
        topics_resp = self.client.get(f"/api/topics/{self.subject1_id}", headers=self.headers1)
        self.assertEqual(topics_resp.status_code, 200)
        topics_data = topics_resp.get_json()

        topic_names = [t["topic_name"] for t in topics_data["topics"]]
        self.assertIn("Serverless Computing & Lambda", topic_names)

        # Verify duplicate confirmation does not crash or corrupt database
        re_confirm = self.client.post(
            f"/api/syllabus/confirm/{self.doc_id}",
            json={"user_id": self.user1_id},
            headers=self.headers1
        )
        self.assertEqual(re_confirm.status_code, 200)

    def test_07_idor_protection_on_syllabus_endpoints(self):
        """Test IDOR protection: User 2 cannot access, modify, or confirm User 1's syllabus."""
        # 1. User 2 attempts to GET User 1's staged syllabus -> 404/403
        resp = self.client.get(f"/api/syllabus/analysis/{self.doc_id}?user_id={self.user2_id}", headers=self.headers2)
        self.assertIn(resp.status_code, (403, 404))

        # 2. User 2 attempts to PUT User 1's staged syllabus -> 404/403
        put_resp = self.client.put(
            f"/api/syllabus/analysis/{self.doc_id}",
            json={"user_id": self.user2_id, "units": []},
            headers=self.headers2
        )
        self.assertIn(put_resp.status_code, (403, 404))

        # 3. User 2 attempts to CONFIRM User 1's staged syllabus -> 404/403
        conf_resp = self.client.post(
            f"/api/syllabus/confirm/{self.doc_id}",
            json={"user_id": self.user2_id},
            headers=self.headers2
        )
        self.assertIn(conf_resp.status_code, (403, 404))

    def test_08_txt_syllabus_upload_and_extraction(self):
        """Test uploading a .txt syllabus document, text extraction, and auto-analysis."""
        txt_content = (
            "UNIT 1: INTRODUCTION TO MACHINE LEARNING\n"
            "Supervised Learning: Linear Regression, Logistic Regression, Decision Trees\n"
            "Unsupervised Learning: K-Means Clustering, PCA, Hierarchical Clustering\n\n"
            "UNIT 2: DEEP LEARNING & NEURAL NETWORKS\n"
            "Perceptron, Multi-Layer Perceptron, Backpropagation, Gradient Descent\n"
            "Convolutional Neural Networks: Image classification, Feature maps, Pooling\n"
        )
        buf = io.BytesIO(txt_content.encode("utf-8"))

        data = {
            "user_id": str(self.user1_id),
            "subject_id": str(self.subject1_id),
            "doc_type": "syllabus",
            "file": (buf, "ml_syllabus.txt")
        }

        resp = self.client.post("/api/documents/upload", data=data, content_type="multipart/form-data", headers=self.headers1)
        self.assertEqual(resp.status_code, 201)
        payload = resp.get_json()

        self.assertIn("document_id", payload)
        self.assertEqual(payload["doc_type"], "syllabus")
        self.assertIn("analysis_id", payload)

        txt_doc_id = payload["document_id"]
        # Verify staged analysis
        analysis_resp = self.client.get(f"/api/syllabus/analysis/{txt_doc_id}?user_id={self.user1_id}", headers=self.headers1)
        self.assertEqual(analysis_resp.status_code, 200)
        analysis_data = analysis_resp.get_json()
        self.assertGreaterEqual(len(analysis_data["extracted_data"]["units"]), 1)

    def test_09_hierarchy_overview_endpoint(self):
        """Test retrieving structured hierarchy overview (Modules -> Units -> Topics)."""
        resp = self.client.get(f"/api/hierarchy/overview/{self.subject1_id}", headers=self.headers1)
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()

        self.assertEqual(data["subject_id"], self.subject1_id)
        self.assertIn("modules", data)
        self.assertIn("unassigned_topics", data)
        self.assertIn("total_topics", data)
        self.assertGreaterEqual(data["total_topics"], 1)


if __name__ == "__main__":
    unittest.main()
