"""End-to-end API tests for svlexamsaathi (OTP Auth, Admin CRUD, Mock Tests, Two-Way Sync)."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from config import AppConfig
from server import create_server
from tests.test_fixtures import get_seed_questions, seed_test_data


class SvlexamsaathiApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmpdir.name) / "test_svlexamsaathi.db"
        cls.cfg = AppConfig(
            db_backend="sqlite",
            mysql_host="127.0.0.1",
            mysql_port=3306,
            mysql_user="root",
            mysql_password="",
            mysql_database="svlexamsaathi",
            sqlite_path=cls.db_path,
            host="127.0.0.1",
            port=0,
        )
        cls.srv = create_server(cls.cfg)
        seed_test_data(cls.cfg)
        cls.port = cls.srv.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmpdir.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, dict]:
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            try:
                return err.code, json.loads(err.read().decode("utf-8"))
            finally:
                err.close()

    def _login(self, username: str, password: str) -> str:
        status, data = self._req("POST", "/api/auth/login", {"username": username, "password": password})
        self.assertEqual(status, 200)
        return data["token"]

    def test_01_seed_minimum_counts_and_health(self):
        status, health = self._req("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(health["ok"])
        self.assertIn("db_persistent", health)
        self.assertTrue(health["db_persistent"])

        status, qdata = self._req("GET", "/api/questions?scope=verified")
        self.assertEqual(status, 200)
        verified = qdata["questions"]
        self.assertTrue(all(q["status"] == "verified" and q["marks"] == 1 for q in verified))

        gk_qs = [q for q in verified if q["subject"] == "gk"]
        cbse_sci_qs = [
            q for q in verified
            if q["exam_category"] == "school_exam" and q["exam_name"] == "CBSE" and q["grade"] == "Class 10" and q["subject"] == "science"
        ]
        patwari_qs = [q for q in verified if q["exam_name"] == "Patwari"]

        self.assertGreaterEqual(len(gk_qs), 4)
        self.assertGreaterEqual(len(cbse_sci_qs), 4)
        self.assertGreaterEqual(len(patwari_qs), 8)
        self.assertTrue(any(q.get("image_data") for q in verified))
        self.assertTrue(any(q.get("content_gu") for q in verified))

    def test_02_otp_registration_and_password_reset_via_mobile(self):
        # 1. Request registration OTP
        status, otp_res = self._req(
            "POST",
            "/api/auth/send-otp",
            {"mobile_number": "+91 98765 43210", "purpose": "register"},
        )
        self.assertEqual(status, 200)
        otp_code = otp_res["demo_otp"]
        self.assertEqual(len(otp_code), 6)

        # Wrong OTP fails
        status, _ = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "mobile_number": "9876543210",
                "otp_code": "000000",
                "username": "aman_otp",
                "display_name": "Aman Tiwari",
                "preferred_medium": "hi",
                "password": "pass1234",
            },
        )
        self.assertEqual(status, 400)

        # Valid OTP registers & logs in
        status, reg = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "mobile_number": "9876543210",
                "otp_code": otp_code,
                "username": "aman_otp",
                "display_name": "Aman Tiwari",
                "preferred_medium": "hi",
                "password": "pass1234",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(reg["user"]["mobile_number"], "9876543210")

        # Can login using mobile number
        status, mob_login = self._req("POST", "/api/auth/login", {"username": "9876543210", "password": "pass1234"})
        self.assertEqual(status, 200)
        self.assertEqual(mob_login["user"]["username"], "aman_otp")

        # 2. Password reset via Mobile OTP
        status, reset_otp_res = self._req(
            "POST",
            "/api/auth/send-otp",
            {"mobile_number": "9876543210", "purpose": "reset_password"},
        )
        self.assertEqual(status, 200)
        reset_code = reset_otp_res["demo_otp"]

        status, reset_ok = self._req(
            "POST",
            "/api/auth/reset-password-otp",
            {"mobile_number": "9876543210", "otp_code": reset_code, "new_password": "newpass789"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(reset_ok["ok"])

        # Old password must fail; new password succeeds
        status, _ = self._req("POST", "/api/auth/login", {"username": "aman_otp", "password": "pass1234"})
        self.assertEqual(status, 401)
        status, _ = self._req("POST", "/api/auth/login", {"username": "aman_otp", "password": "newpass789"})
        self.assertEqual(status, 200)

    def test_03_admin_user_management_add_deactivate_delete(self):
        admin_token = self._login("admin", "admin123")
        student_token = self._login("student1", "student123")

        # Student cannot access admin users
        status, _ = self._req("GET", "/api/admin/users", token=student_token)
        self.assertEqual(status, 403)

        # Admin creates a new user
        status, created = self._req(
            "POST",
            "/api/admin/users",
            {
                "username": "kavita_01",
                "display_name": "Kavita Joshi",
                "mobile_number": "9123456789",
                "role": "student",
                "preferred_medium": "en",
                "password": "secret123",
            },
            token=admin_token,
        )
        self.assertEqual(status, 201)
        uid = created["user"]["id"]
        self.assertTrue(created["user"]["is_active"])

        # User logs in
        k_token = self._login("kavita_01", "secret123")

        # Admin deactivates user -> existing token invalidated & login blocked
        status, deact = self._req("PATCH", f"/api/admin/users/{uid}", {"is_active": False}, token=admin_token)
        self.assertEqual(status, 200)
        self.assertFalse(deact["user"]["is_active"])

        status, _ = self._req("GET", "/api/auth/me", token=k_token)
        self.assertEqual(status, 401)

        status, _ = self._req("POST", "/api/auth/login", {"username": "kavita_01", "password": "secret123"})
        self.assertEqual(status, 403)

        # Admin reactivates user -> login works again
        status, react = self._req("PATCH", f"/api/admin/users/{uid}", {"is_active": True}, token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(react["user"]["is_active"])
        _ = self._login("kavita_01", "secret123")

        # Admin deletes user
        status, del_res = self._req("DELETE", f"/api/admin/users/{uid}", token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(del_res["ok"])

    def test_04_mock_tests_1_mark_and_review_explanations(self):
        student_token = self._login("student1", "student123")

        # School Exam: CBSE Class 10 Science
        status, cbse_start = self._req(
            "POST",
            "/api/mock-tests/start",
            {
                "exam_category": "school_exam",
                "exam_name": "CBSE",
                "grade": "Class 10",
                "medium": "en",
                "subject": "science",
                "topic": "all",
                "num_questions": 5,
            },
            token=student_token,
        )
        self.assertEqual(status, 201)
        mock_id = cbse_start["mock_test"]["id"]
        qs = cbse_start["questions"]
        self.assertEqual(len(qs), 5)

        _, all_verified = self._req("GET", "/api/questions?scope=verified&exam_name=CBSE")
        ans_lookup = {q["id"]: q for q in all_verified["questions"]}

        answers_payload = {}
        for idx, q in enumerate(qs):
            full_q = ans_lookup[q["id"]]
            if idx < 3:
                if full_q["qtype"] == "objective":
                    answers_payload[str(q["id"])] = {"selectedIndex": full_q["content_en"]["correctIndex"]}
                elif full_q["qtype"] == "true_false":
                    answers_payload[str(q["id"])] = {"selectedBool": full_q["content_en"]["correctBool"]}
                elif full_q["qtype"] in {"one_word", "fill_blank"}:
                    answers_payload[str(q["id"])] = {"text": full_q["content_en"]["answer"]}
                elif full_q["qtype"] == "matching":
                    answers_payload[str(q["id"])] = {"pairs": {str(i): i for i in range(len(full_q["content_en"]["pairs"]))}}
            elif idx == 3:
                if full_q["qtype"] == "objective":
                    answers_payload[str(q["id"])] = {"selectedIndex": (full_q["content_en"]["correctIndex"] + 1) % 4}
                elif full_q["qtype"] == "true_false":
                    answers_payload[str(q["id"])] = {"selectedBool": not full_q["content_en"]["correctBool"]}
                elif full_q["qtype"] in {"one_word", "fill_blank"}:
                    answers_payload[str(q["id"])] = {"text": "wrong_xyz"}
                elif full_q["qtype"] == "matching":
                    n = len(full_q["content_en"]["pairs"])
                    answers_payload[str(q["id"])] = {"pairs": {str(i): (i + 1) % n for i in range(n)}}

        status, submit_res = self._req(
            "POST",
            f"/api/mock-tests/{mock_id}/submit",
            {"answers": answers_payload, "time_taken_sec": 75},
            token=student_token,
        )
        self.assertEqual(status, 200)
        res = submit_res["result"]
        self.assertEqual(res["score"], 3)
        self.assertEqual(res["total_marks"], 5)
        self.assertEqual(res["marks_per_question"], 1)
        self.assertEqual(len(submit_res["review"]), 5)
        for item in submit_res["review"]:
            self.assertIn("explanation", item["question"]["content_en"])

    def test_05_student_submit_admin_verify_modify_delete(self):
        student_token = self._login("student2", "student123")
        admin_token = self._login("admin", "admin123")

        unique_topic = "Heredity & Evolution Review"
        status, created = self._req(
            "POST",
            "/api/questions",
            {
                "qtype": "objective",
                "exam_category": "school_exam",
                "exam_name": "CBSE",
                "grade": "Class 10",
                "subject": "science",
                "topic": unique_topic,
                "difficulty": "easy",
                "publish_immediately": True,
                "content_en": {
                    "prompt": "Who is known as the Father of Genetics?",
                    "options": ["Darwin", "Mendel", "Pasteur", "Hooke"],
                    "correctIndex": 1,
                    "explanation": "Gregor Mendel discovered the laws of inheritance.",
                },
            },
            token=student_token,
        )
        self.assertEqual(status, 201)
        q_id = created["question"]["id"]
        self.assertEqual(created["question"]["status"], "pending")

        # Admin verifies
        status, ver = self._req(
            "POST",
            f"/api/admin/questions/{q_id}/verify",
            {"action": "verify", "admin_note": "Approved"},
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(ver["question"]["status"], "verified")

        # Admin modifies verified question
        status, mod = self._req(
            "PUT",
            f"/api/questions/{q_id}",
            {
                "qtype": "objective",
                "exam_category": "school_exam",
                "exam_name": "CBSE",
                "grade": "Class 10",
                "subject": "science",
                "topic": unique_topic,
                "difficulty": "medium",
                "content_en": {
                    "prompt": "Who is called the Father of Modern Genetics?",
                    "options": ["Charles Darwin", "Gregor Mendel", "Louis Pasteur", "Robert Hooke"],
                    "correctIndex": 1,
                    "explanation": "Gregor Mendel formulated the laws of inheritance using pea plants.",
                },
            },
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(mod["question"]["difficulty"], "medium")

        # Admin deletes question
        status, deleted = self._req("DELETE", f"/api/questions/{q_id}", token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(deleted["ok"])

        # Schema exists and production sql/ has no pre-seeded question files
        root = Path(__file__).resolve().parent.parent
        self.assertTrue((root / "sql" / "schema.sql").is_file())
        self.assertFalse((root / "sql" / "seed_questions.sql").exists())
        self.assertGreaterEqual(len(get_seed_questions(1, 2, 3)), 30)

    def test_06_competitive_negative_marking_gujarati_photo_and_history_review(self):
        student_token = self._login("student1", "student123")
        admin_token = self._login("admin", "admin123")

        # Competitive exam in Gujarati medium -> +1 correct, -1 wrong
        status, comp_start = self._req(
            "POST",
            "/api/mock-tests/start",
            {
                "exam_category": "competitive",
                "exam_name": "General GK",
                "state_name": "National",
                "medium": "gu",
                "subject": "all",
                "topic": "all",
                "num_questions": 4,
            },
            token=student_token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(comp_start["mock_test"]["negative_marks_per_wrong"], 1)
        self.assertEqual(comp_start["mock_test"]["per_question_time_sec"], 60)
        mock_id = comp_start["mock_test"]["id"]
        qs = comp_start["questions"]
        self.assertEqual(len(qs), 4)

        _, all_verified = self._req("GET", "/api/questions?scope=verified&exam_name=General+GK")
        ans_lookup = {q["id"]: q for q in all_verified["questions"]}

        # 1 correct (+1), 2 wrong (-2), 1 skipped (0) => total score = -1
        answers_payload = {}
        for idx, q in enumerate(qs):
            full_q = ans_lookup[q["id"]]
            c_gu = full_q["content_gu"]
            if idx == 0:
                if full_q["qtype"] == "objective":
                    answers_payload[str(q["id"])] = {"selectedIndex": c_gu["correctIndex"]}
                elif full_q["qtype"] == "true_false":
                    answers_payload[str(q["id"])] = {"selectedBool": c_gu["correctBool"]}
                elif full_q["qtype"] in {"one_word", "fill_blank"}:
                    answers_payload[str(q["id"])] = {"text": c_gu["answer"]}
                elif full_q["qtype"] == "matching":
                    answers_payload[str(q["id"])] = {"pairs": {str(i): i for i in range(len(c_gu["pairs"]))}}
            elif idx in (1, 2):
                if full_q["qtype"] == "objective":
                    answers_payload[str(q["id"])] = {"selectedIndex": (c_gu["correctIndex"] + 1) % 4}
                elif full_q["qtype"] == "true_false":
                    answers_payload[str(q["id"])] = {"selectedBool": not c_gu["correctBool"]}
                elif full_q["qtype"] in {"one_word", "fill_blank"}:
                    answers_payload[str(q["id"])] = {"text": "wrong_xyz"}
                elif full_q["qtype"] == "matching":
                    n = len(c_gu["pairs"])
                    answers_payload[str(q["id"])] = {"pairs": {str(i): (i + 1) % n for i in range(n)}}

        status, submit_res = self._req(
            "POST",
            f"/api/mock-tests/{mock_id}/submit",
            {"answers": answers_payload, "time_taken_sec": 95},
            token=student_token,
        )
        self.assertEqual(status, 200)
        res = submit_res["result"]
        self.assertEqual(res["score"], -1)
        self.assertEqual(res["correct_count"], 1)
        self.assertEqual(res["wrong_count"], 2)
        self.assertEqual(res["unanswered_count"], 1)

        # Check history summary and detail review endpoint
        status, hist = self._req("GET", "/api/mock-tests/history", token=student_token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(hist["summary"]["total_exams"], 2)
        self.assertIn("overall_percentage", hist["summary"])

        status, detail = self._req("GET", f"/api/mock-tests/{mock_id}", token=student_token)
        self.assertEqual(status, 200)
        self.assertEqual(detail["result"]["score"], -1)
        self.assertEqual(len(detail["review"]), 4)

        # Photo recognition objective question + fill_blank creation by Admin
        status, photo_q = self._req(
            "POST",
            "/api/questions",
            {
                "qtype": "objective",
                "exam_category": "school_exam",
                "exam_name": "GBSE",
                "grade": "Class 12",
                "stream": "Science",
                "subject": "physics",
                "topic": "Ray Optics",
                "difficulty": "easy",
                "publish_immediately": True,
                "image_data": "data:image/svg+xml;utf8,%3Csvg%20xmlns%3D%27http%3A//www.w3.org/2000/svg%27%20width%3D%2740%27%20height%3D%2740%27/%3E",
                "content_gu": {
                    "prompt": "દર્શાવેલ લેન્સનો પ્રકાર ઓળખો.",
                    "options": ["બહિર્ગોળ", "અંતર્ગોળ", "સમતલ", "નળાકાર"],
                    "correctIndex": 0,
                    "explanation": "મધ્યમાંથી જાડો લેન્સ બહિર્ગોળ હોય છે.",
                },
            },
            token=admin_token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(photo_q["question"]["exam_name"], "GBSE")
        self.assertEqual(photo_q["question"]["stream"], "Science")
        self.assertTrue(photo_q["question"]["image_data"].startswith("data:image/svg+xml"))

    def test_07_ip_subject_class_11_12_all_streams_and_pending_queue(self):
        admin_token = self._login("admin", "admin123")

        # Verify newly seeded pending questions are present for admin confirmation
        status, pending = self._req("GET", "/api/questions?scope=admin_queue&status=pending", token=admin_token)
        self.assertEqual(status, 200)
        ip_pending = [q for q in pending["questions"] if q["subject"] == "ip"]
        self.assertGreaterEqual(len(ip_pending), 6)
        self.assertGreaterEqual(len(pending["questions"]), 14)

        # Verify an IP question with stream='All' works across Science, Commerce, and Humanities mock tests
        sample_ip = ip_pending[0]
        status, ver = self._req(
            "POST",
            f"/api/admin/questions/{sample_ip['id']}/verify",
            {"action": "verify", "admin_note": "Verified IP"},
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(ver["question"]["status"], "verified")

        for stream_name in ("Science", "Commerce", "Humanities"):
            status, mock_ip = self._req(
                "POST",
                "/api/mock-tests/start",
                {
                    "exam_category": "school_exam",
                    "exam_name": sample_ip["exam_name"],
                    "grade": sample_ip["grade"],
                    "stream": stream_name,
                    "medium": "en",
                    "subject": "ip",
                    "topic": "all",
                    "num_questions": 5,
                },
                token=admin_token,
            )
            self.assertEqual(status, 201)
            self.assertGreaterEqual(len(mock_ip["questions"]), 1)

    def test_08_cbse_it_402_class10_pending_questions(self):
        admin_token = self._login("admin", "admin123")
        status, pending = self._req("GET", "/api/questions?scope=admin_queue&status=pending", token=admin_token)
        self.assertEqual(status, 200)
        it_qs = [q for q in pending["questions"] if q["subject"] == "it_402" and q["grade"] == "Class 10"]
        self.assertEqual(len(it_qs), 10)

    def test_09_cbse_class10_maths_standard_40_pyqs_and_svlexamsaathi_branding(self):
        admin_token = self._login("admin", "admin123")
        status, pending = self._req("GET", "/api/questions?scope=admin_queue&status=pending", token=admin_token)
        self.assertEqual(status, 200)
        maths_10 = [
            q for q in pending["questions"]
            if q["exam_name"] == "CBSE" and q["grade"] == "Class 10" and q["subject"] == "math"
        ]
        self.assertGreaterEqual(len(maths_10), 40)
        self.assertGreaterEqual(len(pending["questions"]), 63)

        root = Path(__file__).resolve().parent.parent
        html_text = (root / "static" / "index.html").read_text(encoding="utf-8")
        manifest_text = (root / "static" / "manifest.json").read_text(encoding="utf-8")
        self.assertIn("svlexamsaathi", html_text)
        self.assertIn("svlexamsaathi", manifest_text)

    def test_10_admin_all_questions_filters_custom_fields_status_and_bulk_verify(self):
        admin_token = self._login("admin", "admin123")

        # 1. Admin queue with status=all returns both verified and pending questions
        status, all_q = self._req("GET", "/api/questions?scope=admin_queue&status=all", token=admin_token)
        self.assertEqual(status, 200)
        statuses = {q["status"] for q in all_q["questions"]}
        self.assertIn("verified", statuses)
        self.assertIn("pending", statuses)

        # 2. Admin adds a question with custom exam_name, state_name, subject, and medium
        status, created = self._req(
            "POST",
            "/api/questions",
            {
                "qtype": "objective",
                "exam_category": "competitive",
                "exam_name": "MPSC",
                "state_name": "Maharashtra",
                "grade": "Graduate",
                "stream": "All",
                "subject": "marathi",
                "topic": "Marathi Grammar",
                "difficulty": "medium",
                "publish_immediately": False,
                "content_en": {
                    "prompt": "Identify the Sandhi type in 'सूर्योदय'.",
                    "options": ["Dirgha", "Guna", "Vriddhi", "Yan"],
                    "correctIndex": 1,
                    "explanation": "Surya + Udaya = Suryodaya (Guna Sandhi).",
                },
            },
            token=admin_token,
        )
        self.assertEqual(status, 201)
        qid = created["question"]["id"]
        self.assertEqual(created["question"]["state_name"], "Maharashtra")
        self.assertEqual(created["question"]["subject"], "marathi")

        # 3. Admin filters by state_name, subject, and search
        status, filtered = self._req(
            "GET",
            "/api/questions?scope=admin_queue&status=all&state_name=Maharashtra&subject=marathi&search=Suryodaya",
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(filtered["questions"]), 1)
        self.assertEqual(filtered["questions"][0]["id"], qid)

        # 4. Admin modifies all fields including exam_name, state_name, subject, medium, and status
        status, updated = self._req(
            "PUT",
            f"/api/questions/{qid}",
            {
                "qtype": "objective",
                "exam_category": "school_exam",
                "exam_name": "ICSE",
                "state_name": "All",
                "grade": "Class 9",
                "stream": "All",
                "subject": "sanskrit",
                "topic": "Sandhi",
                "difficulty": "easy",
                "status": "verified",
                "admin_note": "Updated by Admin",
                "content_en": {
                    "prompt": "Identify the Sandhi in 'सूर्योदय'.",
                    "options": ["Dirgha", "Guna", "Vriddhi", "Yan"],
                    "correctIndex": 1,
                    "explanation": "a + u = o (Guna Sandhi).",
                },
                "content_hi": {
                    "prompt": "'सूर्योदय' में कौन सी संधि है?",
                    "options": ["दीर्घ", "गुण", "वृद्धि", "यण"],
                    "correctIndex": 1,
                    "explanation": "अ + उ = ओ (गुण संधि)।",
                },
            },
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["question"]["exam_name"], "ICSE")
        self.assertEqual(updated["question"]["subject"], "sanskrit")
        self.assertEqual(updated["question"]["status"], "verified")
        self.assertIsNotNone(updated["question"]["content_hi"])

        # 5. Bulk verify two pending questions
        status, pending_res = self._req("GET", "/api/questions?scope=admin_queue&status=pending", token=admin_token)
        self.assertEqual(status, 200)
        sample_ids = [q["id"] for q in pending_res["questions"][:2]]
        status, bulk_res = self._req(
            "POST",
            "/api/admin/questions/verify-bulk",
            {"question_ids": sample_ids, "action": "verify"},
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(bulk_res["updated_count"], 2)

        # Clean up created test question
        status, del_res = self._req("DELETE", f"/api/questions/{qid}", token=admin_token)
        self.assertEqual(status, 200)

    def test_11_admin_excel_export_topic_filter_template_and_import(self):
        import base64
        import io
        from openpyxl import Workbook, load_workbook

        admin_token = self._login("admin", "admin123")
        student_token = self._login("student1", "student123")

        def _get_bytes(path: str, token: str) -> tuple[int, bytes]:
            req = urllib.request.Request(f"{self.base_url}{path}", headers={"Authorization": f"Bearer {token}"})
            try:
                with urllib.request.urlopen(req) as resp:
                    return resp.status, resp.read()
            except urllib.error.HTTPError as err:
                try:
                    return err.code, err.read()
                finally:
                    err.close()

        # Student forbidden
        s_code, _ = _get_bytes("/api/admin/questions/export.xlsx?status=all", student_token)
        self.assertEqual(s_code, 403)

        # Export all questions
        code, all_xlsx = _get_bytes("/api/admin/questions/export.xlsx?status=all", admin_token)
        self.assertEqual(code, 200)
        wb_all = load_workbook(io.BytesIO(all_xlsx), data_only=True)
        ws_all = wb_all["Questions"]
        self.assertGreaterEqual(ws_all.max_row - 1, 150)

        # Export selected topic only
        code, topic_xlsx = _get_bytes(
            "/api/admin/questions/export.xlsx?status=all&topic=Database+Management+System",
            admin_token,
        )
        self.assertEqual(code, 200)
        wb_topic = load_workbook(io.BytesIO(topic_xlsx), data_only=True)
        ws_topic = wb_topic["Questions"]
        self.assertEqual(ws_topic.max_row - 1, 9)

        # Download template
        code, tpl_xlsx = _get_bytes("/api/admin/questions/template.xlsx", admin_token)
        self.assertEqual(code, 200)
        wb_tpl = load_workbook(io.BytesIO(tpl_xlsx), data_only=True)
        self.assertGreaterEqual(wb_tpl["Questions"].max_row, 3)

        # Build an upload workbook: 1 new MCQ + 1 new matching + 1 existing update
        first_data_row = list(ws_topic.iter_rows(min_row=2, max_row=2, values_only=True))[0]
        headers = [c for c in list(ws_topic.iter_rows(min_row=1, max_row=1, values_only=True))[0]]
        existing_id = int(first_data_row[0])
        orig_topic = first_data_row[headers.index("topic")]

        wb_up = Workbook()
        ws_up = wb_up.active
        ws_up.title = "Questions"
        ws_up.append(headers)

        updated_row = list(first_data_row)
        updated_row[headers.index("topic")] = "DBMS Updated Excel"
        ws_up.append(updated_row)

        new_mcq = {
            "exam_category": "competitive",
            "exam_name": "UPSC",
            "state_name": "Delhi",
            "grade": "Graduate",
            "stream": "All",
            "subject": "polity",
            "topic": "Excel Upload Topic",
            "qtype": "objective",
            "difficulty": "medium",
            "correct_answer": "B",
            "prompt_en": "Which Article of the Indian Constitution provides for the Election Commission?",
            "option_a_en": "Article 280",
            "option_b_en": "Article 324",
            "option_c_en": "Article 356",
            "option_d_en": "Article 368",
            "explanation_en": "Article 324 vests superintendence of elections in the Election Commission.",
        }
        ws_up.append([new_mcq.get(col, "") for col in headers])

        new_match = {
            "exam_category": "school_exam",
            "exam_name": "CBSE",
            "state_name": "All",
            "grade": "Class 10",
            "stream": "All",
            "subject": "math",
            "topic": "Excel Upload Topic",
            "qtype": "matching",
            "difficulty": "easy",
            "correct_answer": "x = 2 => Linear | x^2 = 4 => Quadratic",
            "prompt_en": "Match equations with their degree type via Excel upload:",
            "explanation_en": "x = 2 is degree 1; x^2 = 4 is degree 2.",
        }
        ws_up.append([new_match.get(col, "") for col in headers])

        buf = io.BytesIO()
        wb_up.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        status, imp_res = self._req(
            "POST",
            "/api/admin/questions/import-excel",
            {"file_base64": b64, "default_status": "verified"},
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(imp_res["inserted"], 2)
        self.assertEqual(imp_res["updated"], 1)
        self.assertEqual(imp_res["error_count"], 0)

        # Verify uploaded questions exist and update applied
        _, check_res = self._req(
            "GET",
            "/api/questions?scope=admin_queue&status=all&topic=Excel+Upload+Topic",
            token=admin_token,
        )
        self.assertEqual(len(check_res["questions"]), 2)

        # Restore original topic on updated row & delete inserted test rows
        updated_row[headers.index("topic")] = orig_topic
        wb_restore = Workbook()
        ws_res = wb_restore.active
        ws_res.title = "Questions"
        ws_res.append(headers)
        ws_res.append(updated_row)
        rbuf = io.BytesIO()
        wb_restore.save(rbuf)
        self._req(
            "POST",
            "/api/admin/questions/import-excel",
            {"file_base64": base64.b64encode(rbuf.getvalue()).decode("ascii"), "default_status": "pending"},
            token=admin_token,
        )
        for q in check_res["questions"]:
            self._req("DELETE", f"/api/questions/{q['id']}", token=admin_token)
        self.assertIsNotNone(existing_id)

    def test_12_catalog_returns_difficulty_and_qtype_from_verified_db(self):
        status, cat_res = self._req("GET", "/api/catalog")
        self.assertEqual(status, 200)
        items = cat_res.get("items") or []
        self.assertTrue(len(items) > 0)
        for row in items:
            self.assertIn("difficulty", row)
            self.assertIn("qtype", row)
            self.assertIn("exam_name", row)
            self.assertIn("state_name", row)
            self.assertIn("grade", row)
            self.assertIn("stream", row)
            self.assertIn("subject", row)
            self.assertIn("topic", row)
        difficulties = {r["difficulty"] for r in items}
        self.assertNotIn("hard", difficulties)

    def test_13_admin_bulk_delete_filtered_and_all_records(self):
        import base64

        admin_token = self._login("admin", "admin123")
        student_token = self._login("student1", "student123")

        # Export all first so we can restore after testing delete-all
        req = urllib.request.Request(
            f"{self.base_url}/api/admin/questions/export.xlsx?status=all",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        with urllib.request.urlopen(req) as resp:
            backup_bytes = resp.read()
        backup_b64 = base64.b64encode(backup_bytes).decode("ascii")

        # Student forbidden
        code, _ = self._req("POST", "/api/admin/questions/delete-bulk", {"mode": "all"}, token=student_token)
        self.assertEqual(code, 403)

        # Delete filtered subset (e.g. 2 specific IDs)
        code, qres = self._req("GET", "/api/questions?scope=admin_queue&status=all", token=admin_token)
        self.assertEqual(code, 200)
        before_total = len(qres["questions"])
        del_ids = [qres["questions"][0]["id"], qres["questions"][1]["id"]]
        code, del_sub = self._req(
            "POST",
            "/api/admin/questions/delete-bulk",
            {"mode": "ids", "question_ids": del_ids},
            token=admin_token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(del_sub["deleted_count"], 2)

        # Delete all records
        code, del_all = self._req("POST", "/api/admin/questions/delete-bulk", {"mode": "all"}, token=admin_token)
        self.assertEqual(code, 200)
        self.assertEqual(del_all["deleted_count"], before_total - 2)

        code, after_empty = self._req("GET", "/api/questions?scope=admin_queue&status=all", token=admin_token)
        self.assertEqual(code, 200)
        self.assertEqual(len(after_empty["questions"]), 0)

        # Restore all records directly from exported Excel backup without clearing IDs
        code, imp_res = self._req(
            "POST",
            "/api/admin/questions/import-excel",
            {"file_base64": backup_b64, "default_status": "verified"},
            token=admin_token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(imp_res["inserted"], before_total)
        self.assertEqual(imp_res["error_count"], 0)

    def test_14_spoken_tutorial_libreoffice_impress_95_questions(self):
        admin_token = self._login("admin", "admin123")
        status, res = self._req(
            "GET",
            "/api/questions?scope=verified&exam_category=competitive&exam_name=Spoken+Tutorial&subject=libreoffice_impress_6_3",
        )
        self.assertEqual(status, 200)
        qs = res.get("questions") or []
        self.assertEqual(len(qs), 95)
        self.assertEqual(sum(1 for q in qs if q["qtype"] == "true_false"), 28)
        self.assertEqual(sum(1 for q in qs if q["qtype"] == "objective"), 67)

        status, cat = self._req("GET", "/api/catalog")
        self.assertEqual(status, 200)
        st_rows = [r for r in cat["items"] if r["exam_name"] == "Spoken Tutorial"]
        self.assertTrue(len(st_rows) > 0)
        self.assertEqual(sum(int(r["cnt"]) for r in st_rows), 95)

        # Ensure admin token works for start test on LibreOffice Impress 6.3
        code, mock_res = self._req(
            "POST",
            "/api/mock-tests/start",
            {
                "exam_category": "competitive",
                "exam_name": "Spoken Tutorial",
                "state_name": "National",
                "grade": "all",
                "stream": "all",
                "medium": "en",
                "subject": "libreoffice_impress_6_3",
                "topic": "all",
                "num_questions": 20,
            },
            token=admin_token,
        )
        self.assertEqual(code, 200 + 1)
        self.assertEqual(len(mock_res["questions"]), 20)

    def test_15_email_otp_registration_login_and_password_reset(self):
        # 1. Health reports OTP fields
        status, health = self._req("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertIn("email_otp_configured", health)
        self.assertIn("sms_otp_configured", health)

        # 2. Request registration OTP via Email
        status, otp_res = self._req(
            "POST",
            "/api/auth/send-otp",
            {"email": "Priya.Sharma@Example.com", "purpose": "register", "channel": "email"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(otp_res["channel"], "email")
        self.assertEqual(otp_res["email"], "priya.sharma@example.com")
        otp_code = otp_res["demo_otp"]
        self.assertEqual(len(otp_code), 6)

        # 3. Verify OTP & Register
        status, reg = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "email": "priya.sharma@example.com",
                "otp_channel": "email",
                "otp_code": otp_code,
                "username": "priya_email",
                "display_name": "Priya Sharma",
                "preferred_medium": "hi",
                "password": "emailpass123",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(reg["user"]["email"], "priya.sharma@example.com")

        # 4. Login using email address
        status, email_login = self._req(
            "POST",
            "/api/auth/login",
            {"username": "PRIYA.SHARMA@example.com", "password": "emailpass123"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(email_login["user"]["username"], "priya_email")

        # 5. Reset password via Email OTP
        status, reset_otp = self._req(
            "POST",
            "/api/auth/send-otp",
            {"email": "priya.sharma@example.com", "purpose": "reset_password", "channel": "email"},
        )
        self.assertEqual(status, 200)
        reset_code = reset_otp["demo_otp"]

        status, reset_ok = self._req(
            "POST",
            "/api/auth/reset-password-otp",
            {
                "email": "priya.sharma@example.com",
                "otp_channel": "email",
                "otp_code": reset_code,
                "new_password": "newemailpass99",
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(reset_ok["ok"])

        status, _ = self._req("POST", "/api/auth/login", {"username": "priya.sharma@example.com", "password": "emailpass123"})
        self.assertEqual(status, 401)
        status, _ = self._req("POST", "/api/auth/login", {"username": "priya.sharma@example.com", "password": "newemailpass99"})
        self.assertEqual(status, 200)

    def test_16_dispatch_email_otp_providers(self):
        from unittest.mock import MagicMock, patch
        from auth import dispatch_email_otp

        class _FakeResp:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        # Brevo
        brevo_cfg = AppConfig(
            db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
            sqlite_path=self.db_path, host="127.0.0.1", port=0, brevo_api_key="xkeysib-test", email_from="noreply@examsetu.in",
        )
        with patch("urllib.request.urlopen", return_value=_FakeResp()) as mock_open:
            self.assertEqual(dispatch_email_otp("user@example.com", "654321", "register", brevo_cfg), "brevo")
            req_obj = mock_open.call_args[0][0]
            self.assertEqual(req_obj.full_url, "https://api.brevo.com/v3/smtp/email")

        # Resend
        resend_cfg = AppConfig(
            db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
            sqlite_path=self.db_path, host="127.0.0.1", port=0, resend_api_key="re_test",
        )
        with patch("urllib.request.urlopen", return_value=_FakeResp()) as mock_open:
            self.assertEqual(dispatch_email_otp("user@example.com", "654321", "register", resend_cfg), "resend")
            req_obj = mock_open.call_args[0][0]
            self.assertEqual(req_obj.full_url, "https://api.resend.com/emails")

        # SMTP (Gmail)
        smtp_cfg = AppConfig(
            db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
            sqlite_path=self.db_path, host="127.0.0.1", port=0,
            smtp_host="smtp.gmail.com", smtp_port=587, smtp_user="app@gmail.com", smtp_password="app-password",
        )
        mock_smtp = MagicMock()
        mock_smtp.__enter__.return_value = mock_smtp
        with patch("smtplib.SMTP", return_value=mock_smtp):
            self.assertEqual(dispatch_email_otp("user@example.com", "654321", "reset_password", smtp_cfg), "smtp")
            mock_smtp.starttls.assert_called_once()
            mock_smtp.login.assert_called_once_with("app@gmail.com", "app-password")
            mock_smtp.send_message.assert_called_once()

    def test_17_admin_temporary_block_auto_unblock_and_self_guard(self):
        from datetime import datetime, timedelta, timezone
        from db import get_connection

        admin_token = self._login("admin", "admin123")
        status, created = self._req(
            "POST",
            "/api/admin/users",
            {
                "username": "temp_block_user",
                "display_name": "Temp Block User",
                "mobile_number": "9111222333",
                "email": "tempblock@example.com",
                "role": "student",
                "preferred_medium": "en",
                "password": "userpass123",
            },
            token=admin_token,
        )
        self.assertEqual(status, 201)
        uid = created["user"]["id"]
        user_token = self._login("temp_block_user", "userpass123")

        # Cannot temp-block own Admin account
        status, users_res = self._req("GET", "/api/admin/users", token=admin_token)
        self.assertEqual(status, 200)
        admin_row = next(u for u in users_res["users"] if u["username"] == "admin")
        status, _ = self._req(
            "PATCH",
            f"/api/admin/users/{admin_row['id']}",
            {"block_duration_minutes": 60, "block_reason": "self"},
            token=admin_token,
        )
        self.assertEqual(status, 400)

        # Admin temporarily blocks user for 60 minutes with reason
        status, blk = self._req(
            "PATCH",
            f"/api/admin/users/{uid}",
            {"block_duration_minutes": 60, "block_reason": "Spam submissions"},
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertFalse(blk["user"]["is_active"])
        self.assertTrue(blk["user"]["is_blocked"])
        self.assertTrue(blk["user"]["is_temporarily_blocked"])
        self.assertIsNotNone(blk["user"]["blocked_until"])
        self.assertEqual(blk["user"]["block_reason"], "Spam submissions")

        # Existing session is invalidated and login returns 403 with block details
        status, _ = self._req("GET", "/api/auth/me", token=user_token)
        self.assertEqual(status, 401)
        status, login_err = self._req("POST", "/api/auth/login", {"username": "temp_block_user", "password": "userpass123"})
        self.assertEqual(status, 403)
        self.assertIn("temporarily blocked", login_err["error"].lower())
        self.assertIn("Spam submissions", login_err["error"])

        # Reset password OTP is also blocked while temporarily blocked
        status, otp_err = self._req(
            "POST",
            "/api/auth/send-otp",
            {"email": "tempblock@example.com", "purpose": "reset_password", "channel": "email"},
        )
        self.assertEqual(status, 400)

        # Admin manually unblocks user -> login works again
        status, unblk = self._req(
            "PATCH",
            f"/api/admin/users/{uid}",
            {"unblock": True},
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertTrue(unblk["user"]["is_active"])
        self.assertFalse(unblk["user"]["is_blocked"])
        self.assertIsNone(unblk["user"]["blocked_until"])
        self.assertEqual(unblk["user"]["block_reason"], "")
        _ = self._login("temp_block_user", "userpass123")

        # Custom future blocked_until works, and once expired in DB, user auto-unblocks
        future_iso = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        status, custom_blk = self._req(
            "PATCH",
            f"/api/admin/users/{uid}",
            {"blocked_until": future_iso, "block_reason": "Cooldown"},
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertTrue(custom_blk["user"]["is_temporarily_blocked"])

        # Simulate elapsed expiry in DB
        past_str = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        conn = get_connection(self.cfg)
        try:
            conn.execute("UPDATE users SET blocked_until = ? WHERE id = ?", (past_str, uid))
            conn.commit()
        finally:
            conn.close()

        # Login succeeds automatically after expiry and clears block metadata
        _ = self._login("temp_block_user", "userpass123")
        status, after_users = self._req("GET", "/api/admin/users", token=admin_token)
        self.assertEqual(status, 200)
        refreshed = next(u for u in after_users["users"] if u["id"] == uid)
        self.assertTrue(refreshed["is_active"])
        self.assertFalse(refreshed["is_blocked"])
        self.assertIsNone(refreshed["blocked_until"])

        # Clean up
        status, _ = self._req("DELETE", f"/api/admin/users/{uid}", token=admin_token)
        self.assertEqual(status, 200)

    def test_18_admin_reset_password_session_invalidation_and_username_edit(self):
        admin_token = self._login("admin", "admin123")
        student_token = self._login("student1", "student123")

        # Create a test user
        status, created = self._req(
            "POST",
            "/api/admin/users",
            {
                "username": "pw_reset_user",
                "display_name": "PW Reset User",
                "mobile_number": "9888777666",
                "email": "pwreset@example.com",
                "role": "student",
                "preferred_medium": "en",
                "password": "oldpass123",
            },
            token=admin_token,
        )
        self.assertEqual(status, 201)
        uid = created["user"]["id"]
        user_token = self._login("pw_reset_user", "oldpass123")

        # Student cannot call admin reset-password
        status, _ = self._req(
            "POST",
            f"/api/admin/users/{uid}/reset-password",
            {"new_password": "hacked123"},
            token=student_token,
        )
        self.assertEqual(status, 403)

        # Short password rejected
        status, _ = self._req(
            "POST",
            f"/api/admin/users/{uid}/reset-password",
            {"new_password": "123"},
            token=admin_token,
        )
        self.assertEqual(status, 400)

        # Admin resets password -> invalidates active sessions
        status, rst = self._req(
            "POST",
            f"/api/admin/users/{uid}/reset-password",
            {"new_password": "newpass456"},
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertTrue(rst["ok"])

        status, _ = self._req("GET", "/api/auth/me", token=user_token)
        self.assertEqual(status, 401)
        status, _ = self._req("POST", "/api/auth/login", {"username": "pw_reset_user", "password": "oldpass123"})
        self.assertEqual(status, 401)
        new_token = self._login("pw_reset_user", "newpass456")

        # Admin updates username + password via PATCH -> also invalidates active sessions
        status, upd = self._req(
            "PATCH",
            f"/api/admin/users/{uid}",
            {"username": "pw_reset_v2", "display_name": "PW Reset V2", "password": "patchpass789"},
            token=admin_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(upd["user"]["username"], "pw_reset_v2")
        self.assertIn("questions_count", upd["user"])
        self.assertIn("mock_tests_count", upd["user"])

        status, _ = self._req("GET", "/api/auth/me", token=new_token)
        self.assertEqual(status, 401)
        _ = self._login("pw_reset_v2", "patchpass789")

        # Admin cannot delete self; deleting target user works
        status, users_res = self._req("GET", "/api/admin/users", token=admin_token)
        admin_row = next(u for u in users_res["users"] if u["username"] == "admin")
        status, _ = self._req("DELETE", f"/api/admin/users/{admin_row['id']}", token=admin_token)
        self.assertEqual(status, 400)

        status, _ = self._req("DELETE", f"/api/admin/users/{uid}", token=admin_token)
        self.assertEqual(status, 200)
        status, _ = self._req("POST", "/api/auth/login", {"username": "pw_reset_v2", "password": "patchpass789"})
        self.assertEqual(status, 401)

    def test_19_registration_with_name_surname_email_city_district_state(self):
        # 1. Request Mobile OTP for new registration
        status, otp_res = self._req(
            "POST",
            "/api/auth/send-otp",
            {"mobile_number": "9777666555", "purpose": "register", "channel": "mobile"},
        )
        self.assertEqual(status, 200)
        otp_code = otp_res["demo_otp"]

        # Missing required email or location when full profile fields are submitted -> 400
        status, _ = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "otp_channel": "mobile",
                "mobile_number": "9777666555",
                "otp_code": otp_code,
                "username": "neha_desai",
                "first_name": "Neha",
                "surname": "Desai",
                "email": "",
                "city": "Surat",
                "district": "Surat",
                "state_name": "Gujarat",
                "password": "pass1234",
            },
        )
        self.assertEqual(status, 400)

        status, _ = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "otp_channel": "mobile",
                "mobile_number": "9777666555",
                "otp_code": otp_code,
                "username": "neha_desai",
                "first_name": "Neha",
                "surname": "Desai",
                "email": "neha.desai@example.com",
                "city": "",
                "district": "Surat",
                "state_name": "Gujarat",
                "password": "pass1234",
            },
        )
        self.assertEqual(status, 400)

        # 2. Successful registration with name, surname, email, city, district, state_name
        status, reg = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "otp_channel": "mobile",
                "mobile_number": "9777666555",
                "otp_code": otp_code,
                "username": "neha_desai",
                "first_name": "Neha",
                "surname": "Desai",
                "email": "Neha.Desai@Example.com",
                "city": "Surat",
                "district": "Surat",
                "state_name": "Gujarat",
                "preferred_medium": "gu",
                "password": "pass1234",
            },
        )
        self.assertEqual(status, 201)
        user = reg["user"]
        token = reg["token"]
        self.assertEqual(user["display_name"], "Neha Desai")
        self.assertEqual(user["first_name"], "Neha")
        self.assertEqual(user["surname"], "Desai")
        self.assertEqual(user["email"], "neha.desai@example.com")
        self.assertEqual(user["city"], "Surat")
        self.assertEqual(user["district"], "Surat")
        self.assertEqual(user["state_name"], "Gujarat")

        # 3. /api/auth/me returns full profile fields and supports updating them
        status, me_res = self._req("GET", "/api/auth/me", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(me_res["user"]["city"], "Surat")
        self.assertEqual(me_res["user"]["state_name"], "Gujarat")

        status, patch_res = self._req(
            "PATCH",
            "/api/auth/me",
            {"city": "Vadodara", "district": "Vadodara"},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(patch_res["user"]["city"], "Vadodara")
        self.assertEqual(patch_res["user"]["district"], "Vadodara")

        # 4. Admin users list exposes new profile fields
        admin_token = self._login("admin", "admin123")
        status, admin_users = self._req("GET", "/api/admin/users", token=admin_token)
        self.assertEqual(status, 200)
        neha_row = next(u for u in admin_users["users"] if u["username"] == "neha_desai")
        self.assertEqual(neha_row["first_name"], "Neha")
        self.assertEqual(neha_row["surname"], "Desai")
        self.assertEqual(neha_row["city"], "Vadodara")
        self.assertEqual(neha_row["state_name"], "Gujarat")

        # Clean up
        status, _ = self._req("DELETE", f"/api/admin/users/{user['id']}", token=admin_token)
        self.assertEqual(status, 200)

    def test_20_duplicate_question_blocked_on_form_update_and_user_excel(self):
        import base64
        import io
        from openpyxl import Workbook

        admin_token = self._login("admin", "admin123")
        student_token = self._login("student1", "student123")

        payload1 = {
            "qtype": "objective",
            "exam_category": "competitive",
            "exam_name": "General GK",
            "subject": "gk",
            "topic": "Duplicate Guard Test",
            "difficulty": "easy",
            "content_en": {
                "prompt": "Which planet is known as the Red Planet?",
                "options": ["Earth", "Mars", "Venus", "Jupiter"],
                "correctIndex": 1,
                "explanation": "Iron oxide gives Mars a reddish look.",
            },
        }
        status, created1 = self._req("POST", "/api/questions", payload1, token=student_token)
        self.assertEqual(status, 201)
        q1_id = created1["question"]["id"]

        # Exact or whitespace/case duplicate via POST /api/questions must be rejected (409) and not stored
        dup_payload = {
            **payload1,
            "content_en": {
                **payload1["content_en"],
                "prompt": "  which PLANET is known as the red planet?  ",
            },
        }
        status, dup_res = self._req("POST", "/api/questions", dup_payload, token=admin_token)
        self.assertEqual(status, 409)
        self.assertIn("already exists", dup_res["error"].lower())
        self.assertEqual(dup_res["duplicate_id"], q1_id)

        # Create a second distinct question, then try editing it into a duplicate of q1
        payload2 = {
            **payload1,
            "content_en": {
                "prompt": "Which gas do plants absorb during photosynthesis?",
                "options": ["Oxygen", "Nitrogen", "Carbon Dioxide", "Argon"],
                "correctIndex": 2,
                "explanation": "Plants absorb CO2.",
            },
        }
        status, created2 = self._req("POST", "/api/questions", payload2, token=student_token)
        self.assertEqual(status, 201)
        q2_id = created2["question"]["id"]

        status, put_dup = self._req("PUT", f"/api/questions/{q2_id}", dup_payload, token=student_token)
        self.assertEqual(put_dup["duplicate_id"], q1_id)
        self.assertEqual(status, 409)

        # Editing q2 with its own prompt still succeeds
        status, put_ok = self._req(
            "PUT",
            f"/api/questions/{q2_id}",
            {**payload2, "topic": "Updated Topic"},
            token=student_token,
        )
        self.assertEqual(status, 200)

        # Student/User Excel upload (/api/questions/import-excel):
        # - Row 2: duplicate of q1 (already in DB) -> skipped
        # - Row 3: brand new question -> inserted as pending
        # - Row 4: duplicate of Row 3 in same Excel file -> skipped
        wb = Workbook()
        ws = wb.active
        ws.title = "Questions"
        ws.append(
            [
                "exam_category", "exam_name", "subject", "topic", "qtype", "difficulty",
                "correct_answer", "prompt_en", "option_a_en", "option_b_en", "option_c_en", "option_d_en",
                "status",
            ]
        )
        ws.append(
            [
                "competitive", "General GK", "gk", "Duplicate Guard Test", "objective", "easy",
                "B", "Which planet is known as the Red Planet?", "Earth", "Mars", "Venus", "Jupiter",
                "verified",
            ]
        )
        ws.append(
            [
                "competitive", "General GK", "gk", "Duplicate Guard Test", "objective", "easy",
                "A", "What is the largest ocean on Earth?", "Pacific", "Atlantic", "Indian", "Arctic",
                "verified",
            ]
        )
        ws.append(
            [
                "competitive", "General GK", "gk", "Duplicate Guard Test", "objective", "easy",
                "A", "what is the LARGEST ocean on earth?", "Pacific", "Atlantic", "Indian", "Arctic",
                "verified",
            ]
        )
        buf = io.BytesIO()
        wb.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        status, user_imp = self._req(
            "POST",
            "/api/questions/import-excel",
            {"file_base64": b64},
            token=student_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(user_imp["inserted"], 1)
        self.assertEqual(user_imp["duplicates_skipped"], 2)
        self.assertEqual(user_imp["error_count"], 2)
        self.assertTrue(any("Duplicate question" in e for e in user_imp["errors"]))

        # Verify student Excel upload forced status='pending' and only 1 new row was stored
        _, topic_qs = self._req(
            "GET",
            "/api/questions?scope=admin_queue&status=all&topic=Duplicate+Guard+Test",
            token=admin_token,
        )
        ocean_rows = [q for q in topic_qs["questions"] if "largest ocean" in q["content_en"]["prompt"].lower()]
        self.assertEqual(len(ocean_rows), 1)
        self.assertEqual(ocean_rows[0]["status"], "pending")

        # Clean up
        for q in topic_qs["questions"]:
            self._req("DELETE", f"/api/questions/{q['id']}", token=admin_token)
        self._req("DELETE", f"/api/questions/{q2_id}", token=admin_token)

    def test_20b_admin_excel_strict_duplicate_blocking_and_twisted_allowed(self):
        import base64
        import io
        from openpyxl import Workbook

        admin_token = self._login("admin", "admin123")

        def _upload_rows(rows: list[list]) -> tuple[int, dict]:
            wb = Workbook()
            ws = wb.active
            ws.title = "Questions"
            ws.append(
                [
                    "id", "exam_category", "exam_name", "grade", "subject", "topic",
                    "qtype", "difficulty", "correct_answer",
                    "prompt_en", "option_a_en", "option_b_en", "option_c_en", "option_d_en",
                    "prompt_hi", "option_a_hi", "option_b_hi", "option_c_hi", "option_d_hi",
                    "status", "explanation_en",
                ]
            )
            for r in rows:
                ws.append(r)
            buf = io.BytesIO()
            wb.save(buf)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return self._req(
                "POST",
                "/api/admin/questions/import-excel",
                {"file_base64": b64, "default_status": "verified"},
                token=admin_token,
            )

        topic = "Strict Dedup Admin Test"
        # Seed 2 baseline questions via admin Excel upload (1 EN objective, 1 EN math objective, 1 HI objective)
        st, init_imp = _upload_rows([
            ["", "school_exam", "CBSE", "Class 10", "it_402", topic, "objective", "easy", "C",
             "Which of the following is an open-source operating system? (CBSE 2016)",
             "Windows 11", "macOS", "Ubuntu Linux", "iOS",
             "", "", "", "", "", "verified", ""],
            ["", "school_exam", "CBSE", "Class 9", "math", topic, "objective", "medium", "A",
             "If x + 1/x = 4, then x² + 1/x² is equal to:",
             "14", "16", "18", "12",
             "", "", "", "", "", "verified", ""],
            ["", "school_exam", "CBSE", "Class 9", "hindi", topic, "objective", "easy", "A",
             "", "", "", "", "",
             "संज्ञा के कितने भेद होते हैं?", "तीन", "चार", "पाँच", "छह", "verified", ""],
        ])
        self.assertEqual(st, 200)
        self.assertEqual(init_imp["inserted"], 3)
        self.assertEqual(init_imp["duplicates_skipped"], 0)

        _, seeded = self._req(
            "GET",
            "/api/questions?scope=admin_queue&status=all&topic=Strict+Dedup+Admin+Test",
            token=admin_token,
        )
        os_q = next(q for q in seeded["questions"] if q["subject"] == "it_402")
        math_q = next(q for q in seeded["questions"] if q["subject"] == "math")
        os_id = os_q["id"]

        # Upload a batch containing:
        # 1. Exact duplicate with existing ID (unchanged) -> skipped, NOT updated
        # 2. Duplicate existing ID repeated in same Excel -> skipped
        # 3. Trailing exam tag removed + different option text -> blocked as duplicate
        # 4. Leading numbering + smart quotes + NBSP/ZWSP + punctuation variant -> blocked as duplicate
        # 5. Hindi prompt with different punctuation (danda/extra spaces) -> blocked as duplicate
        # 6. Twisted math question (x - 1/x = 4 instead of x + 1/x = 4) -> ALLOWED
        # 7. Twisted concept question ("NOT") -> ALLOWED
        # 8. Brand-new fill-in-the-blank + duplicate with longer blank in same file -> 1 inserted, 1 skipped
        st, batch_imp = _upload_rows([
            [os_id, "school_exam", "CBSE", "Class 10", "it_402", topic, "objective", "easy", "C",
             "Which of the following is an open-source operating system? (CBSE 2016)",
             "Windows 11", "macOS", "Ubuntu Linux", "iOS",
             "", "", "", "", "", "verified", ""],
            [os_id, "school_exam", "CBSE", "Class 10", "it_402", "Changed Topic", "objective", "easy", "C",
             "Which of the following is an open-source operating system? (CBSE 2016)",
             "Windows 11", "macOS", "Ubuntu Linux", "iOS",
             "", "", "", "", "", "verified", ""],
            ["", "school_exam", "CBSE", "Class 10", "it_402", topic, "objective", "easy", "C",
             "Which of the following is an open-source operating system?",
             "Windows 11", "macOS", "Linux", "MS-DOS",
             "", "", "", "", "", "verified", ""],
            ["", "school_exam", "CBSE", "Class 10", "it_402", topic, "objective", "easy", "C",
             "Q1.\u200b Which of the following is an open-source\xa0operating system?! [CBSE Board 2024]",
             "Ubuntu Linux", "Windows 11", "macOS", "iOS",
             "", "", "", "", "", "verified", ""],
            ["", "school_exam", "CBSE", "Class 9", "hindi", topic, "objective", "easy", "A",
             "", "", "", "", "",
             "1) संज्ञा के कितने भेद होते हैं।", "तीन", "चार", "पाँच", "छह", "verified", ""],
            ["", "school_exam", "CBSE", "Class 9", "math", topic, "objective", "medium", "C",
             "If x - 1/x = 4, then x² + 1/x² is equal to:",
             "14", "16", "18", "12",
             "", "", "", "", "", "verified", ""],
            ["", "school_exam", "CBSE", "Class 9", "math", topic, "objective", "medium", "B",
             "If x + 1/x = 4, then x² + 1/x² is NOT equal to:",
             "14", "16", "7+7", "2×7",
             "", "", "", "", "", "verified", ""],
            ["", "school_exam", "CBSE", "Class 9", "science", topic, "fill_blank", "easy", "Photosynthesis",
             "Plants make food by ___.", "", "", "", "",
             "", "", "", "", "", "verified", ""],
            ["", "school_exam", "CBSE", "Class 9", "science", topic, "fill_blank", "easy", "Photosynthesis",
             "Plants make food by ______", "", "", "", "",
             "", "", "", "", "", "verified", ""],
        ])
        self.assertEqual(st, 200)
        self.assertEqual(batch_imp["updated"], 0, batch_imp)
        self.assertEqual(batch_imp["inserted"], 3, batch_imp)
        self.assertEqual(batch_imp["duplicates_skipped"], 6, batch_imp)

        # Admin verify endpoint with `updates` creating a duplicate must return 409
        st, v_dup = self._req(
            "POST",
            f"/api/admin/questions/{math_q['id']}/verify",
            {
                "action": "verify",
                "updates": {
                    "qtype": "objective",
                    "exam_category": "school_exam",
                    "exam_name": "CBSE",
                    "grade": "Class 10",
                    "subject": "it_402",
                    "topic": topic,
                    "difficulty": "easy",
                    "content_en": {
                        "prompt": "Which of the following is an open-source operating system?",
                        "options": ["Windows", "macOS", "Linux", "DOS"],
                        "correctIndex": 2,
                        "explanation": "",
                    },
                },
            },
            token=admin_token,
        )
        self.assertEqual(st, 409)
        self.assertEqual(v_dup["duplicate_id"], os_id)

        # Clean up
        _, all_created = self._req(
            "GET",
            "/api/questions?scope=admin_queue&status=all&topic=Strict+Dedup+Admin+Test",
            token=admin_token,
        )
        for q in all_created["questions"]:
            self._req("DELETE", f"/api/questions/{q['id']}", token=admin_token)

    def test_21_exam_history_user_isolation_and_admin_only_delete(self):
        admin_token = self._login("admin", "admin123")
        s1_token = self._login("student1", "student123")
        s2_token = self._login("student2", "student123")

        def _take_mock(token: str, exam_category: str = "school_exam", exam_name: str = "CBSE", grade: str = "Class 10", subject: str = "science") -> int:
            st, started = self._req(
                "POST",
                "/api/mock-tests/start",
                {
                    "exam_category": exam_category,
                    "exam_name": exam_name,
                    "grade": grade,
                    "medium": "en",
                    "subject": subject,
                    "topic": "all",
                    "num_questions": 2,
                },
                token=token,
            )
            self.assertEqual(st, 201)
            mid = started["mock_test"]["id"]
            st, submitted = self._req(
                "POST",
                f"/api/mock-tests/{mid}/submit",
                {"answers": {}, "time_taken_sec": 30},
                token=token,
            )
            self.assertEqual(st, 200)
            self.assertEqual(submitted["result"]["mock_test_id"], mid)
            return mid

        m1 = _take_mock(s1_token)
        m2 = _take_mock(s2_token)

        # Student 1 only sees their own history (never Student 2's exam)
        st, h1 = self._req("GET", "/api/mock-tests/history", token=s1_token)
        self.assertEqual(st, 200)
        h1_ids = [r["id"] for r in h1["history"]]
        self.assertIn(m1, h1_ids)
        self.assertNotIn(m2, h1_ids)
        self.assertIn("best_percentage", h1["summary"])
        self.assertIn("total_time_sec", h1["summary"])

        # Student 2 only sees their own history (never Student 1's exam)
        st, h2 = self._req("GET", "/api/mock-tests/history", token=s2_token)
        self.assertEqual(st, 200)
        h2_ids = [r["id"] for r in h2["history"]]
        self.assertIn(m2, h2_ids)
        self.assertNotIn(m1, h2_ids)

        # Cross-user detail view is forbidden for students, allowed for admin
        st, _ = self._req("GET", f"/api/mock-tests/{m1}", token=s2_token)
        self.assertEqual(st, 403)
        st, _ = self._req("GET", f"/api/mock-tests/{m2}", token=s1_token)
        self.assertEqual(st, 403)
        st, adm_detail = self._req("GET", f"/api/mock-tests/{m1}", token=admin_token)
        self.assertEqual(st, 200)
        self.assertEqual(adm_detail["result"]["mock_test_id"], m1)
        self.assertIsNotNone(adm_detail["result"]["user_display_name"])

        # Anonymous/unowned completed mock test cannot be viewed by a regular student
        from db import get_connection
        st, anon_start = self._req(
            "POST",
            "/api/mock-tests/start",
            {
                "exam_category": "school_exam",
                "exam_name": "CBSE",
                "grade": "Class 10",
                "medium": "en",
                "subject": "science",
                "topic": "all",
                "num_questions": 2,
            },
        )
        self.assertEqual(st, 201)
        anon_id = anon_start["mock_test"]["id"]
        st, _ = self._req("POST", f"/api/mock-tests/{anon_id}/submit", {"answers": {}, "time_taken_sec": 10})
        self.assertEqual(st, 200)
        st, _ = self._req("GET", f"/api/mock-tests/{anon_id}", token=s1_token)
        self.assertEqual(st, 403)

        # Students cannot view admin all-users history or delete ANY history record
        st, _ = self._req("GET", "/api/admin/mock-tests/history", token=s1_token)
        self.assertEqual(st, 403)
        st, del_err1 = self._req("DELETE", f"/api/admin/mock-tests/{m1}", token=s1_token)
        self.assertEqual(st, 403)
        self.assertIn("admin", del_err1["error"].lower())
        st, del_err2 = self._req("DELETE", f"/api/mock-tests/{m1}", token=s1_token)
        self.assertEqual(st, 403)
        self.assertIn("admin", del_err2["error"].lower())
        st, _ = self._req("POST", "/api/admin/mock-tests/delete-bulk", {"mode": "ids", "mock_test_ids": [m1]}, token=s1_token)
        self.assertEqual(st, 403)
        st, _ = self._req("POST", "/api/admin/mock-tests/delete-bulk", {"mode": "all"}, token=s1_token)
        self.assertEqual(st, 403)

        # Admin CAN list all users' exam history & filter by user/search
        st, all_h = self._req("GET", "/api/admin/mock-tests/history", token=admin_token)
        self.assertEqual(st, 200)
        all_ids = [r["id"] for r in all_h["history"]]
        self.assertIn(m1, all_ids)
        self.assertIn(m2, all_ids)
        self.assertIn(anon_id, all_ids)
        self.assertGreaterEqual(all_h["summary"]["total_students"], 2)

        s1_uid = next(r["user_id"] for r in all_h["history"] if r["id"] == m1)
        st, filt_h = self._req("GET", f"/api/admin/mock-tests/history?user_id={s1_uid}", token=admin_token)
        self.assertEqual(st, 200)
        self.assertTrue(all(r["user_id"] == s1_uid for r in filt_h["history"]))

        # Admin CAN delete single history record
        st, del_ok = self._req("DELETE", f"/api/admin/mock-tests/{m1}", token=admin_token)
        self.assertEqual(st, 200)
        self.assertTrue(del_ok["ok"])
        st, h1_after = self._req("GET", "/api/mock-tests/history", token=s1_token)
        self.assertNotIn(m1, [r["id"] for r in h1_after["history"]])

        # Verify mock_test_answers rows for deleted test were cleaned up
        conn = get_connection(self.cfg)
        try:
            rem = conn.execute("SELECT COUNT(*) AS cnt FROM mock_test_answers WHERE mock_test_id = ?", (m1,)).fetchone()["cnt"]
            self.assertEqual(int(rem), 0)
        finally:
            conn.close()

        # Admin CAN bulk delete by IDs
        st, bulk_ok = self._req(
            "POST",
            "/api/admin/mock-tests/delete-bulk",
            {"mode": "ids", "mock_test_ids": [m2, anon_id]},
            token=admin_token,
        )
        self.assertEqual(st, 200)
        self.assertEqual(bulk_ok["deleted_count"], 2)

    def test_22_teacher_and_student_class_scoped_registration(self):
        admin_token = self._login("admin", "admin123")

        # 1. Student registration with explicit user_category='student' requires student_class
        st, otp_s = self._req("POST", "/api/auth/send-otp", {"mobile_number": "9666555444", "purpose": "register"})
        self.assertEqual(st, 200)
        st, err_cls = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "mobile_number": "9666555444",
                "otp_code": otp_s["demo_otp"],
                "username": "rohan_cls10",
                "display_name": "Rohan Patel",
                "user_category": "student",
                "student_class": "",
                "preferred_medium": "en",
                "password": "pass1234",
            },
        )
        self.assertEqual(st, 400)
        self.assertIn("class", err_cls["error"].lower())

        # 2. Valid Student registration for Class 10
        st, reg_s = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "mobile_number": "9666555444",
                "otp_code": otp_s["demo_otp"],
                "username": "rohan_cls10",
                "display_name": "Rohan Patel",
                "user_category": "student",
                "student_class": "Class 10",
                "preferred_medium": "en",
                "password": "pass1234",
            },
        )
        self.assertEqual(st, 201)
        self.assertEqual(reg_s["user"]["user_category"], "student")
        self.assertEqual(reg_s["user"]["student_class"], "Class 10")
        s_token = reg_s["token"]
        s_uid = reg_s["user"]["id"]

        # 3. Student ONLY sees Class 10 content in catalog, questions, and stats
        st, s_cat = self._req("GET", "/api/catalog", token=s_token)
        self.assertEqual(st, 200)
        self.assertTrue(len(s_cat["items"]) > 0)
        self.assertTrue(all(it["grade"] == "Class 10" for it in s_cat["items"]))

        st, s_qs = self._req("GET", "/api/questions?scope=verified", token=s_token)
        self.assertEqual(st, 200)
        self.assertTrue(len(s_qs["questions"]) > 0)
        self.assertTrue(all(q["grade"] == "Class 10" for q in s_qs["questions"]))

        # Even if student passes grade=All or another class, backend forces Class 10
        st, s_qs_try = self._req("GET", "/api/questions?scope=verified&grade=Class+12", token=s_token)
        self.assertEqual(st, 200)
        self.assertTrue(all(q["grade"] == "Class 10" for q in s_qs_try["questions"]))

        # Mock test start forces student's class (cannot start competitive or other class)
        st, s_mock = self._req(
            "POST",
            "/api/mock-tests/start",
            {
                "exam_category": "competitive",
                "exam_name": "General GK",
                "grade": "All",
                "medium": "en",
                "subject": "all",
                "topic": "all",
                "num_questions": 5,
            },
            token=s_token,
        )
        self.assertEqual(st, 404)

        # Student cannot self-escalate to teacher or change student_class via PATCH /api/auth/me
        st, me_upd = self._req(
            "PATCH",
            "/api/auth/me",
            {"user_category": "teacher", "student_class": "Class 12"},
            token=s_token,
        )
        self.assertEqual(st, 200)
        self.assertEqual(me_upd["user"]["user_category"], "student")
        self.assertEqual(me_upd["user"]["student_class"], "Class 10")

        # 4. Teacher registration (no class needed) sees ALL classes & competitive exams
        st, otp_t = self._req("POST", "/api/auth/send-otp", {"mobile_number": "9555444333", "purpose": "register"})
        self.assertEqual(st, 200)
        st, reg_t = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "mobile_number": "9555444333",
                "otp_code": otp_t["demo_otp"],
                "username": "meera_teacher",
                "display_name": "Meera Nair",
                "user_category": "teacher",
                "student_class": "Class 10",  # should be cleared for teachers
                "preferred_medium": "en",
                "password": "pass1234",
            },
        )
        self.assertEqual(st, 201)
        self.assertEqual(reg_t["user"]["user_category"], "teacher")
        self.assertEqual(reg_t["user"]["student_class"], "")
        self.assertEqual(reg_t["user"]["role"], "student")  # NOT admin privileges
        t_token = reg_t["token"]
        t_uid = reg_t["user"]["id"]

        st, t_cat = self._req("GET", "/api/catalog", token=t_token)
        self.assertEqual(st, 200)
        grades_seen = {it["grade"] for it in t_cat["items"]}
        self.assertIn("Class 10", grades_seen)
        self.assertTrue(len(grades_seen) > 1)

        st, s_stats = self._req("GET", "/api/stats", token=s_token)
        st, t_stats = self._req("GET", "/api/stats", token=t_token)
        self.assertGreater(t_stats["total_verified"], s_stats["total_verified"])

        # Teacher still cannot access admin-only endpoints
        st, _ = self._req("GET", "/api/admin/users", token=t_token)
        self.assertEqual(st, 403)

        # Admin can switch student to teacher and verify they now see all classes
        st, adm_upd = self._req(
            "PATCH",
            f"/api/admin/users/{s_uid}",
            {"user_category": "teacher"},
            token=admin_token,
        )
        self.assertEqual(st, 200)
        self.assertEqual(adm_upd["user"]["user_category"], "teacher")
        self.assertEqual(adm_upd["user"]["student_class"], "")
        st, s_stats_after = self._req("GET", "/api/stats", token=s_token)
        self.assertEqual(s_stats_after["total_verified"], t_stats["total_verified"])

        # Clean up test users
        self._req("DELETE", f"/api/admin/users/{s_uid}", token=admin_token)
        self._req("DELETE", f"/api/admin/users/{t_uid}", token=admin_token)

    def test_23_multi_class_questions_up_to_10_catalog_filter_merge_and_excel(self):
        import base64
        import io
        from openpyxl import Workbook, load_workbook

        st, admin_login = self._req("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
        self.assertEqual(st, 200)
        admin_token = admin_login["token"]

        st, stu_login = self._req("POST", "/api/auth/login", {"username": "student1", "password": "student123"})
        self.assertEqual(st, 200)
        student_token = stu_login["token"]

        # 1. Admin creates a question spanning 10 classes (max allowed)
        ten_classes = [f"Class {i}" for i in range(1, 11)]
        payload_10 = {
            "qtype": "true_false",
            "exam_category": "school_exam",
            "exam_name": "CBSE",
            "state_name": "All",
            "grades": ten_classes,
            "stream": "All",
            "subject": "math",
            "topic": "MultiClass Guard",
            "difficulty": "easy",
            "publish_immediately": True,
            "content_en": {
                "prompt": "Zero is neither positive nor negative.",
                "correctBool": True,
                "explanation": "Zero is the additive identity.",
            },
        }
        st, created_10 = self._req("POST", "/api/questions", payload_10, token=admin_token)
        self.assertEqual(st, 201)
        q10 = created_10["question"]
        q10_id = q10["id"]
        self.assertEqual(q10["grade"], ", ".join(ten_classes))
        self.assertEqual(q10["grades"], ten_classes)

        # 2. 11 classes must be rejected (400)
        eleven_classes = [f"Class {i}" for i in range(1, 12)]
        payload_11 = {
            **payload_10,
            "grades": eleven_classes,
            "content_en": {
                "prompt": "One multiplied by any number equals the same number.",
                "correctBool": True,
                "explanation": "Multiplicative identity.",
            },
        }
        st, err_11 = self._req("POST", "/api/questions", payload_11, token=admin_token)
        self.assertEqual(st, 400)
        self.assertIn("at most 10", err_11["error"].lower())

        # 3. Exact token filter: Class 1 matches q10, does NOT match Class 10-only questions
        st, q_c1 = self._req("GET", "/api/questions?scope=verified&grade=Class+1&topic=MultiClass+Guard")
        self.assertEqual(st, 200)
        self.assertEqual([q["id"] for q in q_c1["questions"]], [q10_id])

        st, q_c1_all = self._req("GET", "/api/questions?scope=verified&grade=Class+1")
        self.assertEqual(st, 200)
        self.assertTrue(all("Class 1" in q["grades"] for q in q_c1_all["questions"]))

        # 4. Catalog expands q10 into each individual class bucket
        st, cat = self._req("GET", "/api/catalog")
        self.assertEqual(st, 200)
        mc_grades = {it["grade"] for it in cat["items"] if it["topic"] == "MultiClass Guard"}
        self.assertEqual(mc_grades, set(ten_classes))

        # 5. Student locked to Class 9 sees q10 in catalog (only Class 9 bucket), questions, and mock test
        st, otp_s = self._req("POST", "/api/auth/send-otp", {"mobile_number": "9666111222", "purpose": "register"})
        self.assertEqual(st, 200)
        st, reg_s = self._req(
            "POST",
            "/api/auth/verify-otp-register",
            {
                "mobile_number": "9666111222",
                "otp_code": otp_s["demo_otp"],
                "username": "mc_student9",
                "display_name": "Class9 Student",
                "user_category": "student",
                "student_class": "Class 9",
                "preferred_medium": "en",
                "password": "pass1234",
            },
        )
        self.assertEqual(st, 201)
        s9_token = reg_s["token"]
        s9_uid = reg_s["user"]["id"]

        st, s9_cat = self._req("GET", "/api/catalog", token=s9_token)
        self.assertEqual(st, 200)
        self.assertTrue(all(it["grade"] == "Class 9" for it in s9_cat["items"]))
        self.assertTrue(any(it["topic"] == "MultiClass Guard" for it in s9_cat["items"]))

        st, s9_qs = self._req("GET", "/api/questions?scope=verified&topic=MultiClass+Guard", token=s9_token)
        self.assertEqual(st, 200)
        self.assertEqual([q["id"] for q in s9_qs["questions"]], [q10_id])

        st, s9_mock = self._req(
            "POST",
            "/api/mock-tests/start",
            {
                "exam_category": "school_exam",
                "exam_name": "CBSE",
                "grade": "Class 9",
                "medium": "en",
                "subject": "math",
                "topic": "MultiClass Guard",
                "num_questions": 1,
            },
            token=s9_token,
        )
        self.assertEqual(st, 201)
        self.assertEqual([q["id"] for q in s9_mock["questions"]], [q10_id])

        # 6. Duplicate question with a NEW class:
        #    - Create a 2-class question (Class 6, Class 7)
        #    - Admin re-submits with Class 8 -> auto-merges to Class 6, Class 7, Class 8 (200)
        #    - Admin re-submits with Class 7 (already present) -> rejected (409)
        #    - Student re-submits with Class 9 -> rejected (409)
        dup_payload = {
            **{k: v for k, v in payload_10.items() if k != "grades"},
            "grade": "Class 6, Class 7",
            "content_en": {
                "prompt": "A triangle has exactly three sides.",
                "correctBool": True,
                "explanation": "Basic polygon definition.",
            },
        }
        st, q_tri = self._req("POST", "/api/questions", dup_payload, token=admin_token)
        self.assertEqual(st, 201)
        q_tri_id = q_tri["question"]["id"]
        self.assertEqual(q_tri["question"]["grade"], "Class 6, Class 7")

        st, merged_res = self._req(
            "POST",
            "/api/questions",
            {**dup_payload, "grade": "Class 8"},
            token=admin_token,
        )
        self.assertEqual(st, 200)
        self.assertTrue(merged_res["merged_classes"])
        self.assertEqual(merged_res["added_classes"], ["Class 8"])
        self.assertEqual(merged_res["question"]["grade"], "Class 6, Class 7, Class 8")

        st, still_dup = self._req(
            "POST",
            "/api/questions",
            {**dup_payload, "grade": "Class 7"},
            token=admin_token,
        )
        self.assertEqual(st, 409)

        st, stu_dup = self._req(
            "POST",
            "/api/questions",
            {**dup_payload, "grade": "Class 9"},
            token=student_token,
        )
        self.assertEqual(st, 409)

        # 7. Admin Excel import strictly rejects cross-class duplicates (no merge/update) and preserves multi-class on export
        wb = Workbook()
        ws = wb.active
        ws.title = "Questions"
        ws.append(["exam_category", "exam_name", "grade", "subject", "topic", "qtype", "difficulty", "correct_answer", "prompt_en", "status"])
        ws.append(["school_exam", "CBSE", "Class 9, Class 10", "math", "MultiClass Guard", "true_false", "easy", "TRUE", "A triangle has exactly three sides.", "verified"])
        ws.append(["school_exam", "CBSE", "Class 5, Class 6, Class 7", "math", "MultiClass Guard", "true_false", "easy", "TRUE", "A square has four equal sides.", "verified"])
        buf = io.BytesIO()
        wb.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        st, imp = self._req(
            "POST",
            "/api/admin/questions/import-excel",
            {"file_base64": b64, "default_status": "verified"},
            token=admin_token,
        )
        self.assertEqual(st, 200)
        self.assertEqual(imp["classes_merged"], 0)
        self.assertEqual(imp["updated"], 0)
        self.assertEqual(imp["duplicates_skipped"], 1)
        self.assertEqual(imp["inserted"], 1)

        st, check_tri = self._req("GET", f"/api/questions?scope=verified&topic=MultiClass+Guard", token=admin_token)
        self.assertEqual(st, 200)
        by_id = {q["id"]: q for q in check_tri["questions"]}
        self.assertEqual(by_id[q_tri_id]["grade"], "Class 6, Class 7, Class 8")

        # Export Excel and confirm multi-class string is preserved
        req = urllib.request.Request(
            f"{self.base_url}/api/admin/questions/export.xlsx?topic=MultiClass+Guard",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        with urllib.request.urlopen(req) as resp:
            xlsx_bytes = resp.read()
        exp_wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
        exp_ws = exp_wb["Questions"]
        headers = [c for c in next(exp_ws.iter_rows(values_only=True))]
        grade_idx = headers.index("grade")
        exported_grades = {r[grade_idx] for r in exp_ws.iter_rows(min_row=2, values_only=True) if r[grade_idx]}
        self.assertIn(", ".join(ten_classes), exported_grades)
        self.assertIn("Class 6, Class 7, Class 8", exported_grades)
        self.assertIn("Class 5, Class 6, Class 7", exported_grades)

        # Clean up
        for q in check_tri["questions"]:
            self._req("DELETE", f"/api/questions/{q['id']}", token=admin_token)
        self._req("DELETE", f"/api/admin/users/{s9_uid}", token=admin_token)

    def test_24_difficulty_filter_in_practice_and_mock_test(self):
        admin_token = self._login("admin", "admin123")
        student_token = self._login("student1", "student123")
        created_q_ids = []
        created_test_ids = []

        try:
            for diff, prompt in [
                ("easy", "DifficultyTest Easy: What is 2 + 2?"),
                ("medium", "DifficultyTest Medium: What is 15 * 4?"),
                ("hard", "DifficultyTest Hard: What is 17 * 19?"),
            ]:
                status, res = self._req(
                    "POST",
                    "/api/questions",
                    {
                        "qtype": "objective",
                        "exam_category": "school_exam",
                        "exam_name": "DiffBoard",
                        "state_name": "All",
                        "grade": "Class 10",
                        "stream": "All",
                        "subject": "math",
                        "topic": "DiffTopic",
                        "difficulty": diff,
                        "publish_immediately": True,
                        "content_en": {
                            "prompt": prompt,
                            "options": ["Option A", "Option B", "Option C", "Option D"],
                            "correctIndex": 0,
                            "explanation": f"Explanation for {diff}",
                        },
                    },
                    token=admin_token,
                )
                self.assertEqual(status, 201, res)
                created_q_ids.append(res["question"]["id"])

            # Practice filter by difficulty
            for diff in ("easy", "medium", "hard"):
                st, qres = self._req(
                    "GET",
                    f"/api/questions?scope=verified&exam_name=DiffBoard&topic=DiffTopic&difficulty={diff}",
                    token=student_token,
                )
                self.assertEqual(st, 200)
                self.assertEqual(len(qres["questions"]), 1)
                self.assertEqual(qres["questions"][0]["difficulty"], diff)

            # Invalid difficulty fails validation
            st, err = self._req(
                "POST",
                "/api/mock-tests/start",
                {
                    "exam_category": "school_exam",
                    "exam_name": "DiffBoard",
                    "difficulty": "impossible",
                    "num_questions": 5,
                },
                token=student_token,
            )
            self.assertEqual(st, 400)
            self.assertIn("difficulty", err["error"].lower())

            # Mock test filtered to 'hard' returns only hard question and records difficulty
            st, start_hard = self._req(
                "POST",
                "/api/mock-tests/start",
                {
                    "exam_category": "school_exam",
                    "exam_name": "DiffBoard",
                    "grade": "Class 10",
                    "subject": "math",
                    "topic": "DiffTopic",
                    "medium": "en",
                    "difficulty": "hard",
                    "num_questions": 10,
                },
                token=student_token,
            )
            self.assertEqual(st, 201, start_hard)
            self.assertEqual(start_hard["mock_test"]["difficulty"], "hard")
            self.assertEqual(len(start_hard["questions"]), 1)
            self.assertEqual(start_hard["questions"][0]["difficulty"], "hard")
            hard_tid = start_hard["mock_test"]["id"]
            created_test_ids.append(hard_tid)

            # Submit hard mock test
            qid = start_hard["questions"][0]["id"]
            st, sub_res = self._req(
                "POST",
                f"/api/mock-tests/{hard_tid}/submit",
                {"answers": {str(qid): {"selectedIndex": 0}}, "time_taken_sec": 25},
                token=student_token,
            )
            self.assertEqual(st, 200, sub_res)
            self.assertEqual(sub_res["result"]["difficulty"], "hard")
            self.assertEqual(sub_res["result"]["score"], 1)

            # History & detail preserve difficulty
            st, hist_res = self._req("GET", "/api/mock-tests/history", token=student_token)
            self.assertEqual(st, 200)
            matched_hist = [h for h in hist_res["history"] if h["id"] == hard_tid]
            self.assertEqual(len(matched_hist), 1)
            self.assertEqual(matched_hist[0]["difficulty"], "hard")

            st, admin_hist = self._req("GET", "/api/admin/mock-tests/history?difficulty=hard", token=admin_token)
            self.assertEqual(st, 200)
            self.assertTrue(any(h["id"] == hard_tid for h in admin_hist["history"]))

            st, detail_res = self._req("GET", f"/api/mock-tests/{hard_tid}", token=student_token)
            self.assertEqual(st, 200)
            self.assertEqual(detail_res["result"]["difficulty"], "hard")

            # Mock test with 'all' includes all 3 difficulties
            st, start_all = self._req(
                "POST",
                "/api/mock-tests/start",
                {
                    "exam_category": "school_exam",
                    "exam_name": "DiffBoard",
                    "grade": "Class 10",
                    "subject": "math",
                    "topic": "DiffTopic",
                    "medium": "en",
                    "difficulty": "all",
                    "num_questions": 10,
                },
                token=student_token,
            )
            self.assertEqual(st, 201, start_all)
            self.assertEqual(start_all["mock_test"]["difficulty"], "all")
            self.assertEqual({q["difficulty"] for q in start_all["questions"]}, {"easy", "medium", "hard"})
            created_test_ids.append(start_all["mock_test"]["id"])

            # Mock test with no matching difficulty returns 404
            st, _ = self._req(
                "POST",
                "/api/mock-tests/start",
                {
                    "exam_category": "school_exam",
                    "exam_name": "CBSE",
                    "difficulty": "hard",
                    "num_questions": 5,
                },
                token=student_token,
            )
            self.assertEqual(st, 404)
        finally:
            for tid in created_test_ids:
                self._req("DELETE", f"/api/admin/mock-tests/{tid}", token=admin_token)
            for qid in created_q_ids:
                self._req("DELETE", f"/api/questions/{qid}", token=admin_token)

    def test_25_admin_rename_field_and_nism_va_migration(self):
        from db import get_connection, init_db

        admin_token = self._login("admin", "admin123")
        student_token = self._login("student1", "student123")
        created_ids: list[int] = []
        try:
            # Create two NISM questions with old subject values + one with V-A directly
            for idx, subj in enumerate(["mutual_fund_distributors", "v_a", "V-A"]):
                st, res = self._req(
                    "POST",
                    "/api/questions",
                    {
                        "qtype": "true_false",
                        "exam_category": "competitive",
                        "exam_name": "NISM Rename Test",
                        "subject": subj,
                        "topic": "Rename Topic Old",
                        "difficulty": "easy",
                        "publish_immediately": True,
                        "content_en": {
                            "prompt": f"NISM rename check statement #{idx} is true.",
                            "correctBool": True,
                            "explanation": "Test statement.",
                        },
                    },
                    token=admin_token,
                )
                self.assertEqual(st, 201, res)
                created_ids.append(res["question"]["id"])
                if subj == "V-A":
                    self.assertEqual(res["question"]["subject"], "V-A")

            # Student cannot call rename-field
            st, _ = self._req(
                "POST",
                "/api/admin/questions/rename-field",
                {"field": "subject", "from_values": ["Mutual Fund Distributors", "V a"], "to_value": "V-A"},
                token=student_token,
            )
            self.assertEqual(st, 403)

            # Preview mode counts matches without modifying DB
            st, prev = self._req(
                "POST",
                "/api/admin/questions/rename-field",
                {
                    "field": "subject",
                    "from_values": ["Mutual Fund Distributors", "V a"],
                    "to_value": "V-A",
                    "preview_only": True,
                },
                token=admin_token,
            )
            self.assertEqual(st, 200)
            self.assertEqual(prev["matching_count"], 2)
            self.assertEqual(prev["updated_count"], 0)

            # Execute subject merge/rename
            st, upd = self._req(
                "POST",
                "/api/admin/questions/rename-field",
                {
                    "field": "subject",
                    "from_values": ["Mutual Fund Distributors", "V a"],
                    "to_value": "V-A",
                },
                token=admin_token,
            )
            self.assertEqual(st, 200)
            self.assertEqual(upd["updated_count"], 2)

            # Verify all 3 now have subject == "V-A"
            st, check = self._req(
                "GET",
                "/api/questions?scope=admin_queue&status=all&exam_name=NISM+Rename+Test",
                token=admin_token,
            )
            self.assertEqual(st, 200)
            self.assertEqual({q["subject"] for q in check["questions"]}, {"V-A"})

            # Also verify renaming topic works
            st, t_upd = self._req(
                "POST",
                "/api/admin/questions/rename-field",
                {"field": "topic", "from_value": "Rename Topic Old", "to_value": "Rename Topic New"},
                token=admin_token,
            )
            self.assertEqual(st, 200)
            self.assertEqual(t_upd["updated_count"], 3)

            # Verify one-time migration in init_db is idempotent and does not revert later admin rename
            st, _ = self._req(
                "POST",
                "/api/admin/questions/rename-field",
                {"field": "subject", "from_value": "V-A", "to_value": "NISM-VA"},
                token=admin_token,
            )
            self.assertEqual(st, 200)
            init_db(self.cfg)
            conn = get_connection(self.cfg)
            try:
                subjs = {
                    r["subject"]
                    for r in conn.execute(
                        "SELECT subject FROM questions WHERE exam_name = ?", ("NISM Rename Test",)
                    ).fetchall()
                }
            finally:
                conn.close()
            self.assertEqual(subjs, {"NISM-VA"})
        finally:
            for qid in created_ids:
                self._req("DELETE", f"/api/questions/{qid}", token=admin_token)


class SvlexamsaathiDefaultCatalogTestCase(unittest.TestCase):
    """Verify default DB init never seeds demo exams/students and drop_and_recreate_db resets cleanly."""

    def test_default_init_excludes_demo_exams_and_does_not_reseed_deleted(self):
        import os
        from unittest.mock import patch
        from db import drop_and_recreate_db, get_connection, init_db

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "default_svlexamsaathi.db"
            cfg = AppConfig(
                db_backend="sqlite",
                mysql_host="127.0.0.1",
                mysql_port=3306,
                mysql_user="root",
                mysql_password="",
                mysql_database="svlexamsaathi",
                sqlite_path=db_path,
                host="127.0.0.1",
                port=0,
            )
            srv = create_server(cfg)
            port = srv.server_address[1]
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                import contextlib
                import sqlite3

                # Even if EXAMSETU_SEED_DEMO=1 is set in env, fresh init creates ONLY admin and 0 questions
                with patch.dict(os.environ, {"EXAMSETU_SEED_DEMO": "1"}):
                    init_db(cfg)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/catalog") as resp:
                    cat = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(cat["items"], [])
                with contextlib.closing(sqlite3.connect(str(db_path))) as raw_conn:
                    tbls = {
                        r[0]
                        for r in raw_conn.execute(
                            "SELECT name FROM sqlite_master WHERE type='table'"
                        ).fetchall()
                    }
                    u_names = [r[0] for r in raw_conn.execute("SELECT username FROM users").fetchall()]
                self.assertNotIn("cbse_it_class10_20yr_pyq", tbls)
                self.assertEqual(u_names, ["admin"])

                # Admin logs in and can delete-all / restart without any auto-restoration
                login_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/auth/login",
                    data=json.dumps({"username": "admin", "password": "admin123"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(login_req) as resp:
                    token = json.loads(resp.read().decode("utf-8"))["token"]

                del_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/admin/questions/delete-bulk",
                    data=json.dumps({"mode": "all"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
                    method="POST",
                )
                with urllib.request.urlopen(del_req) as resp:
                    self.assertEqual(resp.status, 200)

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/catalog") as resp:
                    cat_after = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(cat_after["items"], [])

                # Restarting init_db when 0 questions remain must NOT re-seed deleted questions
                init_db(cfg)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/catalog") as resp:
                    cat_after_restart = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(cat_after_restart["items"], [])
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/stats") as resp:
                    stats_after_restart = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(stats_after_restart["total_verified"], 0)

                # Add a custom question and verify only that exam appears in catalog
                add_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/questions",
                    data=json.dumps({
                        "qtype": "true_false",
                        "exam_category": "competitive",
                        "exam_name": "My Stored Exam",
                        "state_name": "National",
                        "grade": "All",
                        "stream": "All",
                        "subject": "computer",
                        "topic": "Basics",
                        "difficulty": "easy",
                        "publish_immediately": True,
                        "content_en": {"prompt": "CPU is the brain of computer.", "correctBool": True, "explanation": "Yes."},
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
                    method="POST",
                )
                with urllib.request.urlopen(add_req) as resp:
                    self.assertEqual(resp.status, 201)

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/catalog") as resp:
                    cat_custom = json.loads(resp.read().decode("utf-8"))
                self.assertEqual({item["exam_name"] for item in cat_custom["items"]}, {"My Stored Exam"})

                # Re-running init_db with existing data must not inject demo exams
                init_db(cfg)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/catalog") as resp:
                    cat_reinit = json.loads(resp.read().decode("utf-8"))
                self.assertEqual({item["exam_name"] for item in cat_reinit["items"]}, {"My Stored Exam"})

                # Add a school_exam question in Hindi only and verify cascading catalog + medium='all' mock test
                add_school_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/questions",
                    data=json.dumps({
                        "qtype": "true_false",
                        "exam_category": "school_exam",
                        "exam_name": "My Board",
                        "state_name": "All",
                        "grade": "Class 10",
                        "stream": "All",
                        "subject": "science",
                        "topic": "Light",
                        "difficulty": "easy",
                        "publish_immediately": True,
                        "content_hi": {"prompt": "प्रकाश सीधी रेखा में चलता है।", "correctBool": True, "explanation": "सही।"},
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
                    method="POST",
                )
                with urllib.request.urlopen(add_school_req) as resp:
                    self.assertEqual(resp.status, 201)

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/catalog") as resp:
                    cat_both = json.loads(resp.read().decode("utf-8"))["items"]
                school_rows = [r for r in cat_both if r["exam_category"] == "school_exam"]
                self.assertEqual(len(school_rows), 1)
                self.assertEqual(school_rows[0]["exam_name"], "My Board")
                self.assertEqual(school_rows[0]["grade"], "Class 10")
                self.assertEqual(school_rows[0]["subject"], "science")
                self.assertEqual(school_rows[0]["topic"], "Light")
                self.assertFalse(school_rows[0]["has_en"])
                self.assertTrue(school_rows[0]["has_hi"])

                start_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/mock-tests/start",
                    data=json.dumps({
                        "exam_category": "school_exam",
                        "exam_name": "My Board",
                        "grade": "Class 10",
                        "subject": "science",
                        "medium": "all",
                        "topic": "Light",
                        "num_questions": 1,
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
                    method="POST",
                )
                with urllib.request.urlopen(start_req) as resp:
                    self.assertEqual(resp.status, 201)
                    mock_started = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(mock_started["questions"]), 1)
                qid = str(mock_started["questions"][0]["id"])
                mid = mock_started["mock_test"]["id"]

                sub_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/mock-tests/{mid}/submit",
                    data=json.dumps({"answers": {qid: {"selectedBool": True}}, "time_taken_sec": 5}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
                    method="POST",
                )
                with urllib.request.urlopen(sub_req) as resp:
                    self.assertEqual(resp.status, 200)
                    sub_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(sub_res["result"]["score"], 1)
                self.assertEqual(sub_res["result"]["medium"], "all")

                # Frontend JS must not hardcode unstored demo exam names like Bank PRO, JEE, Patwari
                root = Path(__file__).resolve().parent.parent
                for rel in ("static/js/app.js", "static/js/components.js"):
                    js_text = (root / rel).read_text(encoding="utf-8")
                    for unstored in ("Bank PRO", "Patwari", '"JEE"'):
                        self.assertNotIn(unstored, js_text, f"{unstored} should not be hardcoded in {rel}")

                # drop_and_recreate_db completely wipes all added questions/users and restores clean admin-only state
                drop_and_recreate_db(cfg)
                c = get_connection(cfg)
                try:
                    self.assertEqual(c.execute("SELECT COUNT(*) AS cnt FROM questions").fetchone()["cnt"], 0)
                    u_rows = c.execute("SELECT username FROM users").fetchall()
                    self.assertEqual([r["username"] for r in u_rows], ["admin"])
                finally:
                    c.close()
            finally:
                srv.shutdown()
                srv.server_close()


class SvlexamsaathiConfigAndPersistenceTestCase(unittest.TestCase):
    def test_postgres_url_auto_detection_overrides_volatile_tmp_sqlite(self):
        import os
        from unittest.mock import patch
        from config import get_config, is_ephemeral_db

        env_patch = {
            "DATABASE_URL": "postgres://user:pass@pg.example.com:5432/svlexamsaathi",
            "SVLEXAMSAATHI_DB_BACKEND": "sqlite",
            "SVLEXAMSAATHI_SQLITE_PATH": "/tmp/svlexamsaathi.db",
            "EXAMSETU_DB_BACKEND": "sqlite",
            "EXAMSETU_SQLITE_PATH": "/tmp/examsetu.db",
            "RENDER": "true",
        }
        with patch.dict(os.environ, env_patch, clear=False):
            cfg = get_config()
            self.assertEqual(cfg.db_backend, "postgres")
            self.assertEqual(cfg.postgres_url, "postgresql://user:pass@pg.example.com:5432/svlexamsaathi")
            self.assertFalse(is_ephemeral_db(cfg))

    def test_ephemeral_sqlite_detection(self):
        import os
        from unittest.mock import patch
        from config import is_ephemeral_db

        tmp_cfg = AppConfig(
            db_backend="sqlite",
            mysql_host="127.0.0.1",
            mysql_port=3306,
            mysql_user="root",
            mysql_password="",
            mysql_database="svlexamsaathi",
            sqlite_path=Path("/tmp/svlexamsaathi.db"),
            host="0.0.0.0",
            port=8080,
        )
        self.assertTrue(is_ephemeral_db(tmp_cfg))

        local_cfg = AppConfig(
            db_backend="sqlite",
            mysql_host="127.0.0.1",
            mysql_port=3306,
            mysql_user="root",
            mysql_password="",
            mysql_database="svlexamsaathi",
            sqlite_path=Path("C:/svlexamsaathi_dev.db"),
            host="0.0.0.0",
            port=8080,
        )
        with patch.dict(os.environ, {"RENDER": "", "RAILWAY_ENVIRONMENT": "", "DYNO": ""}, clear=False):
            self.assertFalse(is_ephemeral_db(local_cfg))
        with patch.dict(os.environ, {"RENDER": "true"}, clear=False):
            self.assertTrue(is_ephemeral_db(local_cfg))
        with patch.dict(os.environ, {"RENDER": "true", "EXAMSETU_PERSISTENT_SQLITE": "1"}, clear=False):
            self.assertFalse(is_ephemeral_db(local_cfg))

    def test_postgres_dbconnection_insert_returning_id(self):
        from db import DbConnection

        captured = []

        class FakeCursor:
            def fetchone(self):
                return {"id": 42}

            def fetchall(self):
                return []

        class FakeRawConn:
            def execute(self, sql, params):
                captured.append((sql, params))
                return FakeCursor()

            def commit(self):
                pass

            def close(self):
                pass

        conn = DbConnection(FakeRawConn(), "postgres")
        cur = conn.execute("INSERT INTO questions (author_id, topic) VALUES (?, ?)", (1, "Optics"))
        self.assertEqual(cur.lastrowid, 42)
        self.assertIn("%s", captured[0][0])
        self.assertTrue(captured[0][0].endswith("RETURNING id"))
        self.assertEqual(captured[0][1], (1, "Optics"))

    def test_email_webhook_provider_and_http_error_detail(self):
        import io
        from unittest.mock import patch
        from auth import dispatch_email_otp

        class _FakeResp:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        webhook_cfg = AppConfig(
            db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
            sqlite_path=Path("C:/svlexamsaathi_dev.db"), host="127.0.0.1", port=0,
            email_webhook_url="https://script.google.com/macros/s/test/exec", email_webhook_key="sec123",
        )
        with patch("urllib.request.urlopen", return_value=_FakeResp()) as mock_open:
            self.assertEqual(dispatch_email_otp("user@example.com", "112233", "register", webhook_cfg), "webhook")
            req_obj = mock_open.call_args[0][0]
            self.assertEqual(req_obj.full_url, "https://script.google.com/macros/s/test/exec")
            self.assertIsNone(req_obj.get_header("Authorization"))
            sent_payload = json.loads(req_obj.data.decode("utf-8"))
            self.assertEqual(sent_payload["secret"], "sec123")
            self.assertEqual(sent_payload["to"], "user@example.com")
            self.assertEqual(sent_payload["otp_code"], "112233")

        generic_webhook_cfg = AppConfig(
            db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
            sqlite_path=Path("C:/svlexamsaathi_dev.db"), host="127.0.0.1", port=0,
            email_webhook_url="https://mail-hook.example.com/send", email_webhook_key="sec123",
        )
        with patch("urllib.request.urlopen", return_value=_FakeResp()) as mock_open:
            self.assertEqual(dispatch_email_otp("user@example.com", "112233", "register", generic_webhook_cfg), "webhook")
            req_obj = mock_open.call_args[0][0]
            self.assertEqual(req_obj.full_url, "https://mail-hook.example.com/send")
            self.assertEqual(req_obj.get_header("Authorization"), "Bearer sec123")

        err = urllib.error.HTTPError(
            "https://api.brevo.com/v3/smtp/email",
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"message":"IP not authorized"}'),
        )
        brevo_cfg = AppConfig(
            db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
            sqlite_path=Path("C:/svlexamsaathi_dev.db"), host="127.0.0.1", port=0, brevo_api_key="xkeysib-bad",
        )
        with patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(RuntimeError) as ctx:
                dispatch_email_otp("user@example.com", "112233", "register", brevo_cfg)
            self.assertIn("IP not authorized", str(ctx.exception))

    def test_cloud_otp_disables_demo_fallback_and_mobile_otp(self):
        from unittest.mock import patch

        class _FakeResp:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        def _req(base_url: str, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
            data = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {"Content-Type": "application/json"} if body is not None else {}
            req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                try:
                    return err.code, json.loads(err.read().decode("utf-8"))
                finally:
                    err.close()

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "cloud_otp.db"
            # 1. Cloud mode with NO gateway configured: never return demo_otp
            cfg_unconfigured = AppConfig(
                db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
                sqlite_path=db_path, host="127.0.0.1", port=0, allow_demo_otp=False,
            )
            srv = create_server(cfg_unconfigured)
            base_url = f"http://127.0.0.1:{srv.server_address[1]}"
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                status, health = _req(base_url, "GET", "/api/health")
                self.assertEqual(status, 200)
                self.assertFalse(health["demo_otp_enabled"])
                self.assertFalse(health["email_otp_configured"])
                self.assertFalse(health["sms_otp_configured"])

                status, mob_res = _req(
                    base_url, "POST", "/api/auth/send-otp",
                    {"mobile_number": "9876500001", "purpose": "register", "channel": "mobile"},
                )
                self.assertEqual(status, 400)
                self.assertNotIn("demo_otp", mob_res)

                status, email_res = _req(
                    base_url, "POST", "/api/auth/send-otp",
                    {"email": "cloud@example.com", "purpose": "register", "channel": "email"},
                )
                self.assertEqual(status, 503)
                self.assertNotIn("demo_otp", email_res)
            finally:
                srv.shutdown()
                srv.server_close()

            # 2. Configured gateway failing must return 502 error (never demo_otp); succeeding returns email_sent=True
            cfg_brevo = AppConfig(
                db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
                sqlite_path=db_path, host="127.0.0.1", port=0, brevo_api_key="xkeysib-test", allow_demo_otp=False,
            )
            srv2 = create_server(cfg_brevo)
            base_url2 = f"http://127.0.0.1:{srv2.server_address[1]}"
            th2 = threading.Thread(target=srv2.serve_forever, daemon=True)
            th2.start()
            try:
                with patch("server.dispatch_email_otp", side_effect=TimeoutError("timed out")):
                    status, fail_res = _req(
                        base_url2, "POST", "/api/auth/send-otp",
                        {"email": "cloud@example.com", "purpose": "register", "channel": "email"},
                    )
                    self.assertEqual(status, 502)
                    self.assertNotIn("demo_otp", fail_res)
                    self.assertIn("Failed to send Email OTP", fail_res["error"])

                with patch("server.dispatch_email_otp", return_value="brevo"):
                    status, ok_res = _req(
                        base_url2, "POST", "/api/auth/send-otp",
                        {"email": "cloud@example.com", "purpose": "register", "channel": "email"},
                    )
                    self.assertEqual(status, 200)
                    self.assertTrue(ok_res["email_sent"])
                    self.assertEqual(ok_res["provider"], "brevo")
                    self.assertNotIn("demo_otp", ok_res)
            finally:
                srv2.shutdown()
                srv2.server_close()


class SvlexamsaathiTwoWaySyncTestCase(unittest.TestCase):
    """End-to-end tests for two-way Laptop <-> Website sync including direct SQL changes and tombstones."""

    def test_two_way_sync_website_upload_and_direct_laptop_db_changes(self):
        from db import get_connection
        from sync_engine import sync_once

        def _req(base_url: str, method: str, path: str, body: dict | None = None, token: str = "", sync_key: str = ""):
            headers = {}
            data = None
            if body is not None:
                data = json.dumps(body, ensure_ascii=False).encode("utf-8")
                headers["Content-Type"] = "application/json"
            if token:
                headers["Authorization"] = f"Bearer {token}"
            if sync_key:
                headers["X-Sync-Key"] = sync_key
            req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                try:
                    return err.code, json.loads(err.read().decode("utf-8"))
                finally:
                    err.close()

        with tempfile.TemporaryDirectory() as tmp:
            web_db = Path(tmp) / "website.db"
            laptop_db = Path(tmp) / "laptop.db"
            secret = "test_sync_secret_123"

            web_cfg = AppConfig(
                db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
                sqlite_path=web_db, host="127.0.0.1", port=0, sync_secret=secret,
            )
            srv = create_server(web_cfg)
            web_url = f"http://127.0.0.1:{srv.server_address[1]}"
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()

            laptop_cfg = AppConfig(
                db_backend="sqlite", mysql_host="", mysql_port=3306, mysql_user="", mysql_password="", mysql_database="",
                sqlite_path=laptop_db, host="127.0.0.1", port=0, sync_secret=secret, sync_remote_url=web_url,
            )

            try:
                # 1. Sync endpoints reject unauthorized calls
                st, _ = _req(web_url, "GET", "/api/sync/status")
                self.assertEqual(st, 401)
                st, sync_st = _req(web_url, "GET", "/api/sync/status", sync_key=secret)
                self.assertEqual(st, 200)
                self.assertEqual(sync_st["questions_count"], 0)

                # 2. User registers and uploads a question on the WEBSITE
                st, otp = _req(web_url, "POST", "/api/auth/send-otp", {"mobile_number": "9111122222", "purpose": "register"})
                self.assertEqual(st, 200)
                st, reg = _req(
                    web_url,
                    "POST",
                    "/api/auth/verify-otp-register",
                    {
                        "mobile_number": "9111122222",
                        "otp_code": otp["demo_otp"],
                        "username": "web_user1",
                        "display_name": "Web Student",
                        "preferred_medium": "en",
                        "password": "password123",
                    },
                )
                self.assertEqual(st, 201)
                web_user_token = reg["token"]

                st, created_q = _req(
                    web_url,
                    "POST",
                    "/api/questions",
                    {
                        "qtype": "true_false",
                        "exam_category": "competitive",
                        "exam_name": "General GK",
                        "subject": "gk",
                        "topic": "Sync Web Topic",
                        "difficulty": "easy",
                        "content_en": {"prompt": "Earth orbits the Sun.", "correctBool": True, "explanation": "Basic astronomy."},
                    },
                    token=web_user_token,
                )
                self.assertEqual(st, 201)
                web_q_id = created_q["question"]["id"]

                # 3. Laptop sync pulls website user + question into laptop DB
                res1 = sync_once(laptop_cfg)
                self.assertEqual(res1["pulled_questions"], 1)
                self.assertGreaterEqual(res1["pulled_users"], 1)

                l_conn = get_connection(laptop_cfg)
                try:
                    l_q = l_conn.execute("SELECT * FROM questions WHERE topic = 'Sync Web Topic'").fetchone()
                    self.assertIsNotNone(l_q)
                    self.assertEqual(l_q["status"], "pending")
                    l_u = l_conn.execute("SELECT * FROM users WHERE username = 'web_user1'").fetchone()
                    self.assertIsNotNone(l_u)

                    # 4. Owner inserts a NEW verified question directly into LAPTOP DB via raw SQL (without sync_uuid!)
                    admin_row = l_conn.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
                    l_conn.execute(
                        """
                        INSERT INTO questions (
                            author_id, qtype, exam_category, exam_name, state_name, grade, stream,
                            subject, topic, difficulty, marks, available_mediums, content_en,
                            status, admin_note, created_at, updated_at
                        ) VALUES (?, 'true_false', 'school_exam', 'CBSE', 'All', 'Class 10', 'All',
                                  'science', 'Direct DB Upload', 'easy', 1, 'en', ?, 'verified', '',
                                  '2026-12-18 07:00:00', '2026-12-18 07:00:00')
                        """,
                        (
                            admin_row["id"],
                            json.dumps({"prompt": "Water boils at 100C.", "correctBool": True, "explanation": "At 1 atm."}),
                        ),
                    )
                    # Also directly verify the pulled web question in SQL WITHOUT changing updated_at!
                    l_conn.execute("UPDATE questions SET status = 'verified' WHERE topic = 'Sync Web Topic'")
                    l_conn.commit()
                finally:
                    l_conn.close()

                # 5. Next sync pushes BOTH the direct SQL insert AND the direct SQL status update to WEBSITE
                res2 = sync_once(laptop_cfg)
                self.assertEqual(res2["pushed_questions"], 2)

                st, web_verified = _req(web_url, "GET", "/api/questions?scope=verified")
                self.assertEqual(st, 200)
                topics = {q["topic"] for q in web_verified["questions"]}
                self.assertIn("Direct DB Upload", topics)
                self.assertIn("Sync Web Topic", topics)

                # 6. Deleting on website propagates to laptop
                st, admin_login = _req(web_url, "POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
                self.assertEqual(st, 200)
                admin_token = admin_login["token"]
                st, _ = _req(web_url, "DELETE", f"/api/questions/{web_q_id}", token=admin_token)
                self.assertEqual(st, 200)

                res3 = sync_once(laptop_cfg)
                self.assertEqual(res3["pulled_deleted"], 1)
                l_conn = get_connection(laptop_cfg)
                try:
                    self.assertIsNone(l_conn.execute("SELECT id FROM questions WHERE topic = 'Sync Web Topic'").fetchone())
                    # 7. Deleting directly in laptop SQL propagates deletion to website
                    l_conn.execute("DELETE FROM questions WHERE topic = 'Direct DB Upload'")
                    l_conn.commit()
                finally:
                    l_conn.close()

                res4 = sync_once(laptop_cfg)
                self.assertEqual(res4["pushed_deleted"], 1)
                st, web_after_del = _req(web_url, "GET", "/api/questions?scope=verified")
                self.assertEqual(st, 200)
                self.assertEqual(web_after_del["questions"], [])

                # 8. Full resync works cleanly and blank email/mobile_number normalize to NULL
                from sync_engine import apply_sync_bundle
                l_conn = get_connection(laptop_cfg)
                try:
                    apply_sync_bundle(
                        l_conn,
                        {
                            "users": [
                                {
                                    "sync_uuid": "11111111-1111-1111-1111-111111111111",
                                    "username": "blank_contact_1",
                                    "display_name": "Blank 1",
                                    "mobile_number": "",
                                    "email": "",
                                    "password_hash": "x",
                                    "salt": "y",
                                },
                                {
                                    "sync_uuid": "22222222-2222-2222-2222-222222222222",
                                    "username": "blank_contact_2",
                                    "display_name": "Blank 2",
                                    "mobile_number": "",
                                    "email": "",
                                    "password_hash": "x",
                                    "salt": "y",
                                },
                            ]
                        },
                    )
                finally:
                    l_conn.close()

                res5 = sync_once(laptop_cfg, full_resync=True)
                self.assertTrue(res5["ok"])
                self.assertGreaterEqual(res5["pushed_users"], 2)
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
