"""HTTP REST API and static PWA server for svlexamsaathi (MySQL / PostgreSQL / SQLite)."""

import argparse
import base64
import json
import mimetypes
import random
import re
import sys
import threading
import time
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from auth import (
    create_otp_code,
    create_session,
    delete_session,
    delete_user_sessions,
    dispatch_email_otp,
    dispatch_sms_otp,
    format_block_message,
    get_user_by_token,
    hash_password,
    normalize_mobile,
    parse_utc_dt,
    sync_user_block_state,
    utc_now_str,
    verify_and_consume_otp,
    verify_password,
)
from config import (
    AppConfig,
    allow_demo_otp,
    get_config,
    is_email_otp_configured,
    is_ephemeral_db,
    is_sms_otp_configured,
)
from db import DbConnection, ensure_sync_uuids, get_connection, init_db, is_integrity_error
from excel_io import build_template_xlsx, export_questions_xlsx, parse_questions_xlsx
from sync_engine import (
    apply_sync_bundle,
    export_sync_bundle,
    record_tombstone,
    sync_once,
    verify_sync_secret,
)
from validators import (
    ValidationError,
    _clean_str,
    validate_email,
    validate_mock_start_payload,
    validate_mobile_number,
    validate_question_payload,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY_BYTES = 1024 * 1024
MAX_EXCEL_IMPORT_BYTES = 16 * 1024 * 1024
MAX_SYNC_IMPORT_BYTES = 32 * 1024 * 1024


def _decode_json_col(val):
    if val is None:
        return None
    if isinstance(val, (dict, list)):
        return val
    return json.loads(val)


def _format_dt(val) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.isoformat()
    return str(val)


def _serialize_user(row: dict) -> dict:
    is_active = bool(row.get("is_active", 1))
    blocked_until = _format_dt(row.get("blocked_until"))
    is_blocked = (not is_active) or bool(blocked_until)
    data = {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "first_name": row.get("first_name") or "",
        "surname": row.get("surname") or "",
        "mobile_number": row.get("mobile_number"),
        "email": row.get("email"),
        "city": row.get("city") or "",
        "district": row.get("district") or "",
        "state_name": row.get("state_name") or "",
        "role": row["role"],
        "is_active": is_active,
        "blocked_until": blocked_until,
        "block_reason": row.get("block_reason") or "",
        "is_blocked": is_blocked,
        "is_temporarily_blocked": bool(blocked_until),
        "preferred_medium": row["preferred_medium"],
        "created_at": _format_dt(row.get("created_at")),
    }
    if "questions_count" in row:
        data["questions_count"] = int(row.get("questions_count") or 0)
    if "mock_tests_count" in row:
        data["mock_tests_count"] = int(row.get("mock_tests_count") or 0)
    return data


def _extract_user_profile_fields(body: dict, existing: dict | None = None, require_full_profile: bool = False) -> dict:
    """Validate and normalize name, surname, display_name, city, district, and state_name."""
    has_name = "first_name" in body or "name" in body
    has_surname = "surname" in body
    has_display = "display_name" in body

    if has_name:
        raw_name = body.get("first_name") if "first_name" in body else body.get("name")
        first_name = _clean_str(raw_name, "Name", required=True, max_len=60)
    elif existing is not None:
        first_name = str(existing.get("first_name") or "")
    else:
        first_name = ""

    if has_surname:
        surname = _clean_str(body.get("surname"), "Surname", required=require_full_profile, max_len=60)
    elif existing is not None:
        surname = str(existing.get("surname") or "")
    else:
        surname = ""

    if require_full_profile:
        if not first_name:
            raise ValidationError("Name is required.")
        if not surname:
            raise ValidationError("Surname is required.")

    raw_display = str(body.get("display_name") or "").strip() if has_display else ""
    if raw_display:
        display_name = _clean_str(raw_display, "display_name", required=True, max_len=80)
    elif has_name or has_surname:
        display_name = f"{first_name} {surname}".strip()[:80]
        if not display_name:
            raise ValidationError("Name and surname are required.")
    elif existing is not None:
        display_name = existing["display_name"]
    else:
        raise ValidationError("Name and surname (or display_name) are required.")

    if existing is None and not has_name and not has_surname and display_name:
        parts = display_name.split(None, 1)
        first_name = parts[0][:60]
        surname = parts[1][:60] if len(parts) > 1 else ""

    if "city" in body:
        city = _clean_str(body.get("city"), "City", required=require_full_profile, max_len=80)
    elif existing is not None:
        city = str(existing.get("city") or "")
    else:
        city = ""

    if "district" in body:
        district = _clean_str(body.get("district"), "District", required=require_full_profile, max_len=80)
    elif existing is not None:
        district = str(existing.get("district") or "")
    else:
        district = ""

    has_state = "state_name" in body or "state" in body
    if has_state:
        raw_state = body.get("state_name") if "state_name" in body else body.get("state")
        state_name = _clean_str(raw_state, "State", required=require_full_profile, max_len=80)
    elif existing is not None:
        state_name = str(existing.get("state_name") or "")
    else:
        state_name = ""

    if require_full_profile:
        if not city:
            raise ValidationError("City is required.")
        if not district:
            raise ValidationError("District is required.")
        if not state_name:
            raise ValidationError("State is required.")

    return {
        "first_name": first_name,
        "surname": surname,
        "display_name": display_name,
        "city": city,
        "district": district,
        "state_name": state_name,
    }


def _serialize_question(row: dict, include_answers: bool = True) -> dict:
    content_en = _decode_json_col(row.get("content_en"))
    content_hi = _decode_json_col(row.get("content_hi"))
    content_gu = _decode_json_col(row.get("content_gu"))

    if not include_answers:
        content_en = _strip_answer(row["qtype"], content_en) if content_en else None
        content_hi = _strip_answer(row["qtype"], content_hi) if content_hi else None
        content_gu = _strip_answer(row["qtype"], content_gu) if content_gu else None

    return {
        "id": row["id"],
        "author_id": row["author_id"],
        "author_name": row.get("author_name"),
        "author_username": row.get("author_username"),
        "qtype": row["qtype"],
        "exam_category": row["exam_category"],
        "exam_name": row["exam_name"],
        "state_name": row.get("state_name") or "All",
        "grade": row["grade"],
        "stream": row.get("stream") or "All",
        "subject": row["subject"],
        "topic": row["topic"],
        "difficulty": row["difficulty"],
        "marks": row.get("marks", 1),
        "available_mediums": row["available_mediums"],
        "image_data": row.get("image_data"),
        "content_en": content_en,
        "content_hi": content_hi,
        "content_gu": content_gu,
        "status": row["status"],
        "admin_note": row.get("admin_note") or "",
        "verified_by": row.get("verified_by"),
        "verified_by_name": row.get("verified_by_name"),
        "verified_at": _format_dt(row.get("verified_at")),
        "created_at": _format_dt(row.get("created_at")),
        "updated_at": _format_dt(row.get("updated_at")),
    }


def _strip_answer(qtype: str, content: dict) -> dict:
    """Return a copy of question content safe to send during an active mock test."""
    if qtype == "objective":
        return {"prompt": content["prompt"], "options": content["options"]}
    if qtype == "true_false":
        return {"prompt": content["prompt"]}
    if qtype in {"one_word", "fill_blank"}:
        return {"prompt": content["prompt"], "hint": content.get("hint", "")}
    if qtype == "matching":
        return {"prompt": content["prompt"], "pairs": content["pairs"]}
    return {"prompt": content.get("prompt", "")}


def _normalize_text(val: str) -> str:
    return " ".join(str(val or "").strip().lower().split())


def _pick_primary_content(row: dict, medium: str) -> tuple[dict | None, dict | None, dict | None, dict | None]:
    c_en = _decode_json_col(row.get("content_en"))
    c_hi = _decode_json_col(row.get("content_hi"))
    c_gu = _decode_json_col(row.get("content_gu"))
    if medium == "gu" and c_gu:
        primary = c_gu
    elif medium == "hi" and c_hi:
        primary = c_hi
    else:
        primary = c_en or c_hi or c_gu
    return primary, c_en, c_hi, c_gu


def _grade_question(row: dict, raw_answer, medium: str) -> tuple[bool, bool]:
    """Evaluate a user's answer for a single question. Returns (answered, is_correct)."""
    if raw_answer is None:
        return False, False
    qtype = row["qtype"]
    primary, c_en, c_hi, c_gu = _pick_primary_content(row, medium)
    if primary is None:
        return False, False

    if qtype == "objective":
        idx = raw_answer.get("selectedIndex") if isinstance(raw_answer, dict) else raw_answer
        if idx is None or isinstance(idx, bool) or not isinstance(idx, int):
            return False, False
        return True, idx == primary["correctIndex"]

    if qtype == "true_false":
        val = raw_answer.get("selectedBool") if isinstance(raw_answer, dict) else raw_answer
        if not isinstance(val, bool):
            return False, False
        return True, val == primary["correctBool"]

    if qtype in {"one_word", "fill_blank"}:
        text = raw_answer.get("text") if isinstance(raw_answer, dict) else raw_answer
        typed = _normalize_text(text)
        if not typed:
            return False, False
        acceptable = []
        for lang_obj in (c_en, c_hi, c_gu):
            if lang_obj and lang_obj.get("acceptableAnswers"):
                acceptable.extend(lang_obj["acceptableAnswers"])
            if lang_obj and lang_obj.get("answer"):
                acceptable.append(lang_obj["answer"])
        return True, any(_normalize_text(ans) == typed for ans in acceptable)

    if qtype == "matching":
        pairs_map = raw_answer.get("pairs") if isinstance(raw_answer, dict) else raw_answer
        if not isinstance(pairs_map, dict):
            return False, False
        expected_len = len(primary["pairs"])
        if len(pairs_map) < expected_len:
            return False, False
        for i in range(expected_len):
            val = pairs_map.get(str(i)) if str(i) in pairs_map else pairs_map.get(i)
            if val != i:
                return True, False
        return True, True

    return False, False


class ExamRequestHandler(SimpleHTTPRequestHandler):
    """Serves static PWA assets and JSON REST API endpoints."""

    server_version = "svlexamsaathiHTTP/2.0"

    def __init__(self, *args, cfg: AppConfig | None = None, **kwargs):
        self.cfg = cfg or get_config()
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def log_message(self, format: str, *args) -> None:
        pass

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Sync-Key")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")

    def _send_json(self, status: int, payload: dict | list) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status: int, data: bytes, content_type: str, filename: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self, max_bytes: int = MAX_BODY_BYTES) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValidationError("Invalid Content-Length header.") from exc
        if length <= 0:
            raise ValidationError("Request body is required.")
        if length > max_bytes:
            raise ValidationError("Request body is too large.")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Invalid JSON body.") from exc
        if not isinstance(data, dict):
            raise ValidationError("JSON body must be an object.")
        return data

    def _extract_bearer_token(self) -> str | None:
        header = self.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            return header[7:].strip()
        return None

    def _current_user(self, conn: DbConnection) -> dict | None:
        token = self._extract_bearer_token()
        return get_user_by_token(conn, token) if token else None

    def _require_user(self, conn: DbConnection) -> dict | None:
        user = self._current_user(conn)
        if user is None:
            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Authentication required."})
            return None
        return user

    def _require_admin(self, conn: DbConnection) -> dict | None:
        user = self._require_user(conn)
        if user is None:
            return None
        if user["role"] != "admin":
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Admin privileges required."})
            return None
        return user

    def _require_sync_auth(self, conn: DbConnection) -> bool:
        sync_key = self.headers.get("X-Sync-Key", "")
        if verify_sync_secret(sync_key, self.cfg.sync_secret):
            return True
        token = self._extract_bearer_token()
        if token:
            user = get_user_by_token(conn, token)
            if user and user["role"] == "admin":
                return True
        self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Sync authentication required (Admin token or X-Sync-Key)."})
        return False

    # ---- HTTP verb dispatchers ----

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api_get(parsed)
            return
        if parsed.path == "/privacy-policy":
            self._serve_static("/privacy-policy.html")
            return
        self._serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api_post(parsed)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api_put(parsed)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api_patch(parsed)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api_delete(parsed)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def _serve_static(self, req_path: str) -> None:
        if req_path in {"", "/"}:
            req_path = "/index.html"
        safe_rel = req_path.lstrip("/")
        target = (STATIC_DIR / safe_rel).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            target = STATIC_DIR / "index.html"
        mime_type, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".json":
            mime_type = "application/manifest+json; charset=utf-8"
        elif target.suffix == ".js":
            mime_type = "application/javascript; charset=utf-8"
        elif target.suffix == ".css":
            mime_type = "text/css; charset=utf-8"
        elif target.suffix == ".svg":
            mime_type = "image/svg+xml"
        elif target.suffix == ".html":
            mime_type = "text/html; charset=utf-8"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.end_headers()
        self.wfile.write(data)

    # ---- GET handlers ----

    def _handle_api_get(self, parsed) -> None:
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "db_backend": self.cfg.db_backend,
                    "db_persistent": not is_ephemeral_db(self.cfg),
                    "email_otp_configured": is_email_otp_configured(self.cfg),
                    "sms_otp_configured": is_sms_otp_configured(self.cfg),
                    "demo_otp_enabled": allow_demo_otp(self.cfg),
                    "otp_front_notice": self.cfg.otp_front_notice,
                },
            )
            return

        conn = get_connection(self.cfg)
        try:
            if path == "/api/auth/me":
                user = self._require_user(conn)
                if user:
                    self._send_json(HTTPStatus.OK, {"user": user})
                return

            if path == "/api/catalog":
                self._get_catalog(conn)
                return

            if path == "/api/questions":
                self._get_questions(conn, qs)
                return

            if path == "/api/stats":
                self._get_stats(conn)
                return

            if path == "/api/mock-tests/history":
                self._get_mock_history(conn)
                return

            mock_detail_match = re.fullmatch(r"/api/mock-tests/(\d+)", path)
            if mock_detail_match:
                self._get_mock_test_detail(conn, int(mock_detail_match.group(1)))
                return

            if path == "/api/admin/users":
                self._admin_list_users(conn)
                return

            if path == "/api/admin/questions/export.xlsx":
                self._admin_export_excel(conn, qs)
                return

            if path == "/api/admin/questions/template.xlsx":
                self._admin_template_excel(conn)
                return

            if path == "/api/sync/status":
                self._sync_status(conn)
                return

            if path == "/api/sync/export":
                self._sync_export(conn, qs)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
        finally:
            conn.close()

    def _get_catalog(self, conn: DbConnection) -> None:
        """Return verified question hierarchy for Mock Test selectors."""
        rows = conn.execute(
            """
            SELECT exam_category, exam_name, state_name, grade, stream, subject, topic, difficulty, qtype,
                   (content_en IS NOT NULL) AS has_en,
                   (content_hi IS NOT NULL) AS has_hi,
                   (content_gu IS NOT NULL) AS has_gu,
                   COUNT(*) AS cnt
            FROM questions
            WHERE status = 'verified'
            GROUP BY exam_category, exam_name, state_name, grade, stream, subject, topic, difficulty, qtype,
                     (content_en IS NOT NULL), (content_hi IS NOT NULL), (content_gu IS NOT NULL)
            ORDER BY exam_category, exam_name, state_name, grade, stream, subject, topic, difficulty, qtype
            """
        ).fetchall()
        for r in rows:
            r["has_en"] = bool(r["has_en"])
            r["has_hi"] = bool(r["has_hi"])
            r["has_gu"] = bool(r["has_gu"])
        self._send_json(HTTPStatus.OK, {"items": rows})

    def _query_questions(self, conn: DbConnection, qs: dict, forced_scope: str | None = None) -> list[dict] | None:
        scope = (forced_scope or qs.get("scope", ["verified"])[0] or "verified").lower()
        where_clauses = []
        params: list = []

        if scope == "verified":
            where_clauses.append("q.status = 'verified'")
        elif scope == "mine":
            user = self._require_user(conn)
            if not user:
                return None
            where_clauses.append("q.author_id = ?")
            params.append(user["id"])
            status_filter = qs.get("status", [None])[0]
            if status_filter in {"pending", "verified", "rejected"}:
                where_clauses.append("q.status = ?")
                params.append(status_filter)
        elif scope == "admin_queue":
            admin = self._require_admin(conn)
            if not admin:
                return None
            default_status = "all" if forced_scope == "admin_queue" else "pending"
            status_filter = (qs.get("status", [default_status])[0] or default_status).strip().lower()
            if status_filter != "all":
                if status_filter not in {"pending", "verified", "rejected"}:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid status filter."})
                    return None
                where_clauses.append("q.status = ?")
                params.append(status_filter)
        else:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid scope."})
            return None

        for param_name, col_name in [
            ("qtype", "q.qtype"),
            ("exam_category", "q.exam_category"),
            ("exam_name", "q.exam_name"),
            ("state_name", "q.state_name"),
            ("grade", "q.grade"),
            ("stream", "q.stream"),
            ("subject", "q.subject"),
            ("topic", "q.topic"),
            ("difficulty", "q.difficulty"),
        ]:
            val = qs.get(param_name, [None])[0]
            if val and val.lower() != "all":
                if param_name == "stream":
                    where_clauses.append("(q.stream = ? OR LOWER(q.stream) = 'all')")
                else:
                    where_clauses.append(f"{col_name} = ?")
                params.append(val)

        medium = (qs.get("medium", [None])[0] or "").lower()
        if medium == "en":
            where_clauses.append("q.content_en IS NOT NULL")
        elif medium == "hi":
            where_clauses.append("q.content_hi IS NOT NULL")
        elif medium == "gu":
            where_clauses.append("q.content_gu IS NOT NULL")

        search = (qs.get("search", [""])[0] or "").strip().lower()
        if search:
            if conn.backend in {"sqlite", "postgres"}:
                where_clauses.append(
                    "(LOWER(COALESCE(q.content_en, '')) LIKE ? "
                    "OR LOWER(COALESCE(q.content_hi, '')) LIKE ? "
                    "OR LOWER(COALESCE(q.content_gu, '')) LIKE ? "
                    "OR LOWER(q.topic) LIKE ? OR LOWER(q.exam_name) LIKE ? "
                    "OR LOWER(q.state_name) LIKE ? OR LOWER(q.subject) LIKE ? "
                    "OR LOWER(q.grade) LIKE ? OR LOWER(u.display_name) LIKE ?)"
                )
            else:
                where_clauses.append(
                    "(LOWER(COALESCE(CAST(q.content_en AS CHAR), '')) LIKE ? "
                    "OR LOWER(COALESCE(CAST(q.content_hi AS CHAR), '')) LIKE ? "
                    "OR LOWER(COALESCE(CAST(q.content_gu AS CHAR), '')) LIKE ? "
                    "OR LOWER(q.topic) LIKE ? OR LOWER(q.exam_name) LIKE ? "
                    "OR LOWER(q.state_name) LIKE ? OR LOWER(q.subject) LIKE ? "
                    "OR LOWER(q.grade) LIKE ? OR LOWER(u.display_name) LIKE ?)"
                )
            like_term = f"%{search}%"
            params.extend([like_term] * 9)

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        rows = conn.execute(
            f"""
            SELECT
                q.*,
                u.display_name AS author_name,
                u.username AS author_username,
                v.display_name AS verified_by_name
            FROM questions q
            JOIN users u ON u.id = q.author_id
            LEFT JOIN users v ON v.id = q.verified_by
            {where_sql}
            ORDER BY q.created_at DESC, q.id DESC
            """,
            params,
        ).fetchall()

        return [_serialize_question(r) for r in rows]

    def _get_questions(self, conn: DbConnection, qs: dict) -> None:
        items = self._query_questions(conn, qs)
        if items is not None:
            self._send_json(HTTPStatus.OK, {"questions": items})

    def _admin_export_excel(self, conn: DbConnection, qs: dict) -> None:
        items = self._query_questions(conn, qs, forced_scope="admin_queue")
        if items is None:
            return
        topic = (qs.get("topic", ["all"])[0] or "all").strip()
        safe_topic = re.sub(r"[^a-zA-Z0-9_-]+", "_", topic).strip("_") or "all"
        filename = f"svlexamsaathi_questions_{safe_topic.lower()}.xlsx"
        xlsx_bytes = export_questions_xlsx(items)
        self._send_bytes(
            HTTPStatus.OK,
            xlsx_bytes,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=filename,
        )

    def _admin_template_excel(self, conn: DbConnection) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        self._send_bytes(
            HTTPStatus.OK,
            build_template_xlsx(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename="svlexamsaathi_questions_template.xlsx",
        )

    def _get_stats(self, conn: DbConnection) -> None:
        user = self._current_user(conn)

        verified_rows = conn.execute(
            "SELECT qtype, COUNT(*) AS cnt FROM questions WHERE status = 'verified' GROUP BY qtype"
        ).fetchall()
        by_type = {r["qtype"]: int(r["cnt"]) for r in verified_rows}
        total_verified = sum(by_type.values())

        by_exam_rows = conn.execute(
            "SELECT exam_name, COUNT(*) AS cnt FROM questions WHERE status = 'verified' GROUP BY exam_name ORDER BY cnt DESC"
        ).fetchall()
        by_exam = {r["exam_name"]: int(r["cnt"]) for r in by_exam_rows}

        photo_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM questions WHERE status = 'verified' AND image_data IS NOT NULL AND image_data != ''"
        ).fetchone()

        result: dict = {
            "total_verified": total_verified,
            "photo_questions": int(photo_row["cnt"]) if photo_row else 0,
            "by_type": {
                "objective": by_type.get("objective", 0),
                "true_false": by_type.get("true_false", 0),
                "one_word": by_type.get("one_word", 0),
                "matching": by_type.get("matching", 0),
                "fill_blank": by_type.get("fill_blank", 0),
            },
            "by_exam": by_exam,
        }

        if user:
            att = conn.execute(
                """
                SELECT
                    COUNT(*) AS attempted,
                    COALESCE(SUM(is_correct), 0) AS correct
                FROM attempts
                WHERE user_id = ?
                """,
                (user["id"],),
            ).fetchone()
            mock_agg = conn.execute(
                """
                SELECT
                    COUNT(*) AS cnt,
                    COALESCE(SUM(score), 0) AS sum_score,
                    COALESCE(SUM(total_marks), 0) AS sum_total_marks
                FROM mock_tests
                WHERE user_id = ? AND status = 'completed'
                """,
                (user["id"],),
            ).fetchone()
            mine = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM questions WHERE author_id = ? GROUP BY status",
                (user["id"],),
            ).fetchall()
            mine_map = {r["status"]: int(r["cnt"]) for r in mine}
            sum_score = int(mock_agg["sum_score"] or 0)
            sum_total_marks = int(mock_agg["sum_total_marks"] or 0)
            overall_pct = round((sum_score / sum_total_marks) * 100, 1) if sum_total_marks > 0 else 0.0
            result["user_stats"] = {
                "attempted": int(att["attempted"]),
                "correct": int(att["correct"]),
                "mock_tests_completed": int(mock_agg["cnt"]),
                "mock_total_score": sum_score,
                "mock_total_marks": sum_total_marks,
                "mock_overall_percentage": overall_pct,
                "submitted_pending": mine_map.get("pending", 0),
                "submitted_verified": mine_map.get("verified", 0),
                "submitted_rejected": mine_map.get("rejected", 0),
            }
            if user["role"] == "admin":
                pending_row = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM questions WHERE status = 'pending'"
                ).fetchone()
                users_row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
                result["admin_pending_count"] = int(pending_row["cnt"])
                result["admin_users_count"] = int(users_row["cnt"])

        self._send_json(HTTPStatus.OK, result)

    def _get_mock_history(self, conn: DbConnection) -> None:
        user = self._require_user(conn)
        if not user:
            return
        rows = conn.execute(
            """
            SELECT id, exam_category, exam_name, state_name, grade, stream, medium, subject, topic,
                   total_questions, marks_per_question, negative_marks_per_wrong, total_marks, score,
                   correct_count, wrong_count, unanswered_count, time_taken_sec,
                   status, started_at, completed_at
            FROM mock_tests
            WHERE user_id = ? AND status = 'completed'
            ORDER BY completed_at DESC, id DESC
            LIMIT 100
            """,
            (user["id"],),
        ).fetchall()
        sum_score = 0
        sum_marks = 0
        pct_sum = 0.0
        for r in rows:
            r["started_at"] = _format_dt(r.get("started_at"))
            r["completed_at"] = _format_dt(r.get("completed_at"))
            tm = int(r.get("total_marks") or 0)
            sc = int(r.get("score") or 0)
            pct = round((sc / tm) * 100, 1) if tm > 0 else 0.0
            r["percentage"] = pct
            sum_score += sc
            sum_marks += tm
            pct_sum += pct
        total_exams = len(rows)
        summary = {
            "total_exams": total_exams,
            "total_score": sum_score,
            "total_marks": sum_marks,
            "overall_percentage": round((sum_score / sum_marks) * 100, 1) if sum_marks > 0 else 0.0,
            "average_percentage": round(pct_sum / total_exams, 1) if total_exams > 0 else 0.0,
        }
        self._send_json(HTTPStatus.OK, {"history": rows, "summary": summary})

    def _get_mock_test_detail(self, conn: DbConnection, mock_test_id: int) -> None:
        user = self._require_user(conn)
        if not user:
            return
        test_row = conn.execute("SELECT * FROM mock_tests WHERE id = ?", (mock_test_id,)).fetchone()
        if test_row is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Mock test not found."})
            return
        if test_row["user_id"] is not None and test_row["user_id"] != user["id"] and user["role"] != "admin":
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Access denied."})
            return
        if test_row["status"] != "completed":
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Mock test is not completed yet."})
            return

        q_ids = _decode_json_col(test_row["question_ids"]) or []
        ans_rows = conn.execute(
            "SELECT question_id, user_answer, is_correct, marks_awarded FROM mock_test_answers WHERE mock_test_id = ?",
            (mock_test_id,),
        ).fetchall()
        ans_by_qid = {int(r["question_id"]): r for r in ans_rows}

        q_by_id = {}
        if q_ids:
            placeholders = ",".join("?" for _ in q_ids)
            q_rows = conn.execute(
                f"""
                SELECT q.*, u.display_name AS author_name, u.username AS author_username, v.display_name AS verified_by_name
                FROM questions q
                JOIN users u ON u.id = q.author_id
                LEFT JOIN users v ON v.id = q.verified_by
                WHERE q.id IN ({placeholders})
                """,
                q_ids,
            ).fetchall()
            q_by_id = {int(r["id"]): r for r in q_rows}

        review_items = []
        for qid in q_ids:
            q_row = q_by_id.get(int(qid))
            if not q_row:
                continue
            ans_row = ans_by_qid.get(int(qid))
            user_ans = _decode_json_col(ans_row["user_answer"]) if ans_row else None
            review_items.append(
                {
                    "question": _serialize_question(q_row, include_answers=True),
                    "user_answer": user_ans,
                    "answered": user_ans is not None,
                    "is_correct": bool(ans_row["is_correct"]) if ans_row else False,
                    "marks_awarded": int(ans_row["marks_awarded"]) if ans_row else 0,
                }
            )

        tm = int(test_row["total_marks"] or 0)
        sc = int(test_row["score"] or 0)
        pct = round((sc / tm) * 100, 1) if tm > 0 else 0.0
        self._send_json(
            HTTPStatus.OK,
            {
                "result": {
                    "mock_test_id": mock_test_id,
                    "exam_category": test_row["exam_category"],
                    "exam_name": test_row["exam_name"],
                    "state_name": test_row.get("state_name") or "all",
                    "grade": test_row["grade"],
                    "stream": test_row.get("stream") or "all",
                    "medium": test_row["medium"],
                    "subject": test_row["subject"],
                    "topic": test_row["topic"],
                    "score": sc,
                    "total_marks": tm,
                    "marks_per_question": int(test_row.get("marks_per_question") or 1),
                    "negative_marks_per_wrong": int(test_row.get("negative_marks_per_wrong") or 0),
                    "correct_count": int(test_row.get("correct_count") or 0),
                    "wrong_count": int(test_row.get("wrong_count") or 0),
                    "unanswered_count": int(test_row.get("unanswered_count") or 0),
                    "accuracy_percent": pct,
                    "percentage": pct,
                    "time_taken_sec": int(test_row.get("time_taken_sec") or 0),
                    "completed_at": _format_dt(test_row.get("completed_at")),
                },
                "review": review_items,
            },
        )

    _ADMIN_USER_SELECT = """
        SELECT u.id, u.username, u.display_name, u.first_name, u.surname,
               u.mobile_number, u.email, u.city, u.district, u.state_name,
               u.role, u.is_active, u.blocked_until, u.block_reason, u.preferred_medium, u.created_at,
               (SELECT COUNT(*) FROM questions q WHERE q.author_id = u.id) AS questions_count,
               (SELECT COUNT(*) FROM mock_tests m WHERE m.user_id = u.id) AS mock_tests_count
        FROM users u
    """

    def _fetch_admin_user_by_id(self, conn: DbConnection, user_id: int) -> dict | None:
        return conn.execute(f"{self._ADMIN_USER_SELECT} WHERE u.id = ?", (user_id,)).fetchone()

    def _revoke_user_sessions(self, conn: DbConnection, target_user_id: int, keep_current_if_id: int | None = None) -> None:
        if keep_current_if_id is not None and target_user_id == keep_current_if_id:
            cur_tok = self._extract_bearer_token()
            if cur_tok:
                conn.execute("DELETE FROM sessions WHERE user_id = ? AND token != ?", (target_user_id, cur_tok))
                conn.commit()
                return
        delete_user_sessions(conn, target_user_id)

    def _admin_list_users(self, conn: DbConnection) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        conn.execute(
            "UPDATE users SET is_active = 1, blocked_until = NULL, block_reason = '' "
            "WHERE blocked_until IS NOT NULL AND blocked_until <= ?",
            (utc_now_str(),),
        )
        conn.commit()
        rows = conn.execute(f"{self._ADMIN_USER_SELECT} ORDER BY u.id ASC").fetchall()
        self._send_json(HTTPStatus.OK, {"users": [_serialize_user(r) for r in rows]})

    # ---- POST handlers ----

    def _handle_api_post(self, parsed) -> None:
        path = parsed.path
        conn = get_connection(self.cfg)
        try:
            if path == "/api/auth/send-otp":
                self._send_otp(conn)
                return
            if path == "/api/auth/verify-otp-register":
                self._register_with_otp(conn)
                return
            if path == "/api/auth/reset-password-otp":
                self._reset_password_otp(conn)
                return
            if path == "/api/auth/register":
                self._register_with_otp(conn, require_otp=False)
                return
            if path == "/api/auth/login":
                self._login(conn)
                return
            if path == "/api/auth/logout":
                token = self._extract_bearer_token()
                if token:
                    delete_session(conn, token)
                self._send_json(HTTPStatus.OK, {"ok": True})
                return
            if path == "/api/questions":
                self._create_question(conn)
                return
            if path == "/api/attempts":
                self._record_attempt(conn)
                return
            if path == "/api/mock-tests/start":
                self._start_mock_test(conn)
                return
            if path == "/api/admin/users":
                self._admin_create_user(conn)
                return
            if path == "/api/admin/questions/verify-bulk":
                self._admin_verify_bulk(conn)
                return
            if path == "/api/admin/questions/delete-bulk":
                self._admin_delete_bulk(conn)
                return
            if path == "/api/admin/questions/import-excel":
                self._admin_import_excel(conn)
                return

            if path == "/api/sync/import":
                self._sync_import(conn)
                return

            if path == "/api/sync/trigger":
                self._sync_trigger(conn)
                return

            submit_match = re.fullmatch(r"/api/mock-tests/(\d+)/submit", path)
            if submit_match:
                self._submit_mock_test(conn, int(submit_match.group(1)))
                return

            verify_match = re.fullmatch(r"/api/admin/questions/(\d+)/verify", path)
            if verify_match:
                self._admin_verify_question(conn, int(verify_match.group(1)))
                return

            reset_pw_match = re.fullmatch(r"/api/admin/users/(\d+)/reset-password", path)
            if reset_pw_match:
                self._admin_reset_user_password(conn, int(reset_pw_match.group(1)))
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
        except ValidationError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        finally:
            conn.close()

    def _send_otp(self, conn: DbConnection) -> None:
        body = self._read_json_body()
        purpose = (body.get("purpose") or "").strip().lower()
        if purpose not in {"register", "reset_password"}:
            raise ValidationError("purpose must be 'register' or 'reset_password'.")

        raw_channel = (body.get("channel") or "").strip().lower()
        raw_email = (body.get("email") or "").strip()
        raw_mobile = (body.get("mobile_number") or "").strip()

        if raw_channel == "email" or (raw_email and raw_channel != "mobile"):
            channel = "email"
            email = validate_email(raw_email, required=True)
            mobile_number = None
            otp_target = email
            existing = conn.execute(
                "SELECT id, is_active, blocked_until, block_reason FROM users WHERE email = ?",
                (email,),
            ).fetchone()
            dup_msg = "An account with this email address already exists."
            missing_msg = "No account found with this email address."
        else:
            channel = "mobile"
            email = None
            mobile_number = validate_mobile_number(raw_mobile, required=True)
            otp_target = mobile_number
            existing = conn.execute(
                "SELECT id, is_active, blocked_until, block_reason FROM users WHERE mobile_number = ?",
                (mobile_number,),
            ).fetchone()
            dup_msg = "An account with this mobile number already exists."
            missing_msg = "No account found with this mobile number."

        email_configured = is_email_otp_configured(self.cfg)
        sms_configured = is_sms_otp_configured(self.cfg)
        demo_allowed = allow_demo_otp(self.cfg)

        if channel == "mobile" and not sms_configured and not demo_allowed:
            raise ValidationError("Mobile / SMS OTP is currently disabled. Please use Email OTP.")
        if channel == "email" and not email_configured and not demo_allowed:
            self._send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {
                    "error": (
                        "Email OTP gateway is not configured on the server. "
                        "Set BREVO_API_KEY, RESEND_API_KEY, EMAIL_WEBHOOK_URL, or SMTP_* in environment variables."
                    )
                },
            )
            return

        if purpose == "register" and existing is not None:
            raise ValidationError(dup_msg)
        if purpose == "reset_password":
            if existing is None:
                raise ValidationError(missing_msg)
            is_active_now, blocked_until_str, block_reason = sync_user_block_state(conn, existing)
            if not is_active_now:
                raise ValidationError(format_block_message(blocked_until_str, block_reason))

        otp_code = create_otp_code(conn, otp_target, purpose)
        sms_sent = False
        email_sent = False
        provider = ""

        if channel == "email" and email_configured:
            try:
                provider = dispatch_email_otp(email, otp_code, purpose, self.cfg)
                email_sent = bool(provider)
            except Exception as exc:
                print(f"[OTP Email Error] {exc!r}", file=sys.stderr, flush=True)
                conn.execute(
                    "UPDATE otp_codes SET verified = 1 WHERE mobile_number = ? AND purpose = ? AND otp_code = ?",
                    (otp_target, purpose, otp_code),
                )
                conn.commit()
                err_text = str(exc) or repr(exc)
                hint = ""
                if (
                    isinstance(exc, (TimeoutError, OSError))
                    or "timed out" in err_text.lower()
                    or "unreachable" in err_text.lower()
                    or "connection refused" in err_text.lower()
                ) and (self.cfg.email_otp_provider or "").strip().lower() in {"", "smtp"}:
                    hint = (
                        " (Cloud hosts like Render Free tier often block outbound SMTP ports 25/465/587; "
                        "use BREVO_API_KEY, RESEND_API_KEY, or EMAIL_WEBHOOK_URL over HTTPS instead.)"
                    )
                self._send_json(
                    HTTPStatus.BAD_GATEWAY,
                    {"error": f"Failed to send Email OTP: {err_text}{hint}"},
                )
                return
            if not email_sent:
                conn.execute(
                    "UPDATE otp_codes SET verified = 1 WHERE mobile_number = ? AND purpose = ? AND otp_code = ?",
                    (otp_target, purpose, otp_code),
                )
                conn.commit()
                self._send_json(
                    HTTPStatus.BAD_GATEWAY,
                    {"error": "Email OTP provider is misconfigured on the server."},
                )
                return
        elif channel == "mobile" and sms_configured:
            try:
                sms_sent = dispatch_sms_otp(
                    mobile_number,
                    otp_code,
                    purpose,
                    self.cfg.sms_webhook_url,
                    self.cfg.sms_api_key,
                )
                if sms_sent:
                    provider = "sms_webhook"
            except Exception as exc:
                print(f"[OTP SMS Error] {exc!r}", file=sys.stderr, flush=True)
                conn.execute(
                    "UPDATE otp_codes SET verified = 1 WHERE mobile_number = ? AND purpose = ? AND otp_code = ?",
                    (otp_target, purpose, otp_code),
                )
                conn.commit()
                self._send_json(
                    HTTPStatus.BAD_GATEWAY,
                    {"error": f"Failed to send SMS OTP: {exc}"},
                )
                return

        delivered = sms_sent or email_sent
        resp = {
            "ok": True,
            "channel": channel,
            "mobile_number": mobile_number,
            "email": email,
            "purpose": purpose,
            "sms_sent": sms_sent,
            "email_sent": email_sent,
            "provider": provider or "demo",
        }
        if not delivered:
            if not demo_allowed:
                self._send_json(
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    {"error": "OTP delivery gateway is not configured on this server."},
                )
                return
            # Local/offline demo OTP fallback when no external gateway is configured
            resp["demo_otp"] = otp_code
        self._send_json(HTTPStatus.OK, resp)

    def _register_with_otp(self, conn: DbConnection, require_otp: bool = True) -> None:
        body = self._read_json_body()
        username = (body.get("username") or "").strip().lower()
        has_profile_fields = any(
            k in body for k in ("first_name", "name", "surname", "city", "district", "state_name", "state")
        )
        profile = _extract_user_profile_fields(body, require_full_profile=has_profile_fields)
        password = body.get("password") or ""
        preferred_medium = (body.get("preferred_medium") or "en").strip().lower()
        mobile_number = validate_mobile_number(body.get("mobile_number"), required=False)
        email = validate_email(body.get("email"), required=has_profile_fields)
        otp_channel = (body.get("otp_channel") or "").strip().lower()

        if not re.fullmatch(r"[a-z0-9_]{3,24}", username):
            raise ValidationError("Username must be 3-24 characters (letters, numbers, underscore).")
        if len(password) < 6:
            raise ValidationError("Password must be at least 6 characters.")
        if preferred_medium not in {"en", "hi", "gu"}:
            raise ValidationError("preferred_medium must be 'en', 'hi', or 'gu'.")

        if require_otp:
            if not mobile_number and not email:
                raise ValidationError("Email address or mobile number is required for OTP verification.")
            otp_code = (body.get("otp_code") or "").strip()
            if not otp_code:
                raise ValidationError("OTP verification code is required.")
            if otp_channel == "email" or (email and otp_channel != "mobile"):
                otp_target = email
            else:
                if not is_sms_otp_configured(self.cfg) and not allow_demo_otp(self.cfg):
                    raise ValidationError("Mobile / SMS OTP is currently disabled. Please use Email OTP.")
                otp_target = mobile_number
            if not otp_target or not verify_and_consume_otp(conn, otp_target, "register", otp_code):
                raise ValidationError("Invalid or expired OTP code.")

        pw_hash, salt = hash_password(password)
        now = utc_now_str()
        user_uuid = str(uuid.uuid4())
        try:
            cur = conn.execute(
                """
                INSERT INTO users (
                    username, display_name, first_name, surname,
                    mobile_number, email, city, district, state_name,
                    role, is_active, preferred_medium, password_hash, salt, created_at, updated_at, sync_uuid
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'student', 1, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username,
                    profile["display_name"],
                    profile["first_name"],
                    profile["surname"],
                    mobile_number,
                    email,
                    profile["city"],
                    profile["district"],
                    profile["state_name"],
                    preferred_medium,
                    pw_hash,
                    salt,
                    now,
                    now,
                    user_uuid,
                ),
            )
            conn.commit()
        except Exception as exc:
            if is_integrity_error(exc):
                raise ValidationError("Username, email, or mobile number is already registered.") from exc
            raise

        user_id = cur.lastrowid
        token = create_session(conn, user_id)
        user = {
            "id": user_id,
            "username": username,
            "display_name": profile["display_name"],
            "first_name": profile["first_name"],
            "surname": profile["surname"],
            "mobile_number": mobile_number,
            "email": email,
            "city": profile["city"],
            "district": profile["district"],
            "state_name": profile["state_name"],
            "role": "student",
            "is_active": True,
            "preferred_medium": preferred_medium,
        }
        self._send_json(HTTPStatus.CREATED, {"token": token, "user": user})

    def _reset_password_otp(self, conn: DbConnection) -> None:
        body = self._read_json_body()
        email = validate_email(body.get("email"), required=False)
        mobile_number = validate_mobile_number(body.get("mobile_number"), required=False)
        otp_channel = (body.get("otp_channel") or "").strip().lower()
        otp_code = (body.get("otp_code") or "").strip()
        new_password = body.get("new_password") or ""

        if not email and not mobile_number:
            raise ValidationError("Email address or mobile number is required.")
        if not otp_code:
            raise ValidationError("OTP verification code is required.")
        if len(new_password) < 6:
            raise ValidationError("New password must be at least 6 characters.")

        if otp_channel == "email" or (email and otp_channel != "mobile"):
            otp_target = email
            row = conn.execute(
                "SELECT id, is_active FROM users WHERE email = ?",
                (email,),
            ).fetchone()
            missing_msg = "No account found with this email address."
        else:
            if not is_sms_otp_configured(self.cfg) and not allow_demo_otp(self.cfg):
                raise ValidationError("Mobile / SMS OTP is currently disabled. Please use Email OTP.")
            otp_target = mobile_number
            row = conn.execute(
                "SELECT id, is_active FROM users WHERE mobile_number = ?",
                (mobile_number,),
            ).fetchone()
            missing_msg = "No account found with this mobile number."

        if row is None:
            raise ValidationError(missing_msg)
        if not bool(row["is_active"]):
            raise ValidationError("Account is deactivated. Contact Admin.")

        if not verify_and_consume_otp(conn, otp_target, "reset_password", otp_code):
            raise ValidationError("Invalid or expired OTP code.")

        pw_hash, salt = hash_password(new_password)
        conn.execute(
            "UPDATE users SET password_hash = ?, salt = ?, updated_at = ? WHERE id = ?",
            (pw_hash, salt, utc_now_str(), row["id"]),
        )
        delete_user_sessions(conn, row["id"])
        conn.commit()
        self._send_json(HTTPStatus.OK, {"ok": True, "message": "Password changed successfully. Please sign in."})

    def _login(self, conn: DbConnection) -> None:
        body = self._read_json_body()
        identifier = (body.get("username") or body.get("identifier") or "").strip()
        password = body.get("password") or ""
        if not identifier or not password:
            raise ValidationError("Username (or email / mobile number) and password are required.")

        lower_id = identifier.lower()
        norm_mob = normalize_mobile(identifier)
        row = conn.execute(
            """
            SELECT id, username, display_name, first_name, surname,
                   mobile_number, email, city, district, state_name,
                   role, is_active, blocked_until, block_reason, preferred_medium, password_hash, salt
            FROM users
            WHERE username = ? OR mobile_number = ? OR email = ?
            """,
            (lower_id, norm_mob if norm_mob else lower_id, lower_id),
        ).fetchone()
        if row is None or not verify_password(password, row["password_hash"], row["salt"]):
            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid username/email/mobile or password."})
            return
        is_active_now, blocked_until_str, block_reason = sync_user_block_state(conn, row)
        if not is_active_now:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": format_block_message(blocked_until_str, block_reason)})
            return

        token = create_session(conn, row["id"])
        user = {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "first_name": row.get("first_name") or "",
            "surname": row.get("surname") or "",
            "mobile_number": row["mobile_number"],
            "email": row["email"],
            "city": row.get("city") or "",
            "district": row.get("district") or "",
            "state_name": row.get("state_name") or "",
            "role": row["role"],
            "is_active": True,
            "preferred_medium": row["preferred_medium"],
        }
        self._send_json(HTTPStatus.OK, {"token": token, "user": user})

    def _admin_create_user(self, conn: DbConnection) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        body = self._read_json_body()
        username = (body.get("username") or "").strip().lower()
        profile = _extract_user_profile_fields(body, require_full_profile=False)
        mobile_number = validate_mobile_number(body.get("mobile_number"), required=False)
        email = validate_email(body.get("email"), required=False)
        role = (body.get("role") or "student").strip().lower()
        preferred_medium = (body.get("preferred_medium") or "en").strip().lower()
        password = body.get("password") or ""
        is_active = bool(body.get("is_active", True))

        if not re.fullmatch(r"[a-z0-9_]{3,24}", username):
            raise ValidationError("Username must be 3-24 characters (letters, numbers, underscore).")
        if role not in {"student", "admin"}:
            raise ValidationError("role must be 'student' or 'admin'.")
        if preferred_medium not in {"en", "hi", "gu"}:
            raise ValidationError("preferred_medium must be 'en', 'hi', or 'gu'.")
        if len(password) < 6:
            raise ValidationError("Password must be at least 6 characters.")

        pw_hash, salt = hash_password(password)
        now = utc_now_str()
        user_uuid = str(uuid.uuid4())
        try:
            cur = conn.execute(
                """
                INSERT INTO users (
                    username, display_name, first_name, surname,
                    mobile_number, email, city, district, state_name,
                    role, is_active, preferred_medium, password_hash, salt, created_at, updated_at, sync_uuid
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username,
                    profile["display_name"],
                    profile["first_name"],
                    profile["surname"],
                    mobile_number,
                    email,
                    profile["city"],
                    profile["district"],
                    profile["state_name"],
                    role,
                    1 if is_active else 0,
                    preferred_medium,
                    pw_hash,
                    salt,
                    now,
                    now,
                    user_uuid,
                ),
            )
            conn.commit()
        except Exception as exc:
            if is_integrity_error(exc):
                raise ValidationError("Username, email, or mobile number is already registered.") from exc
            raise

        row = self._fetch_admin_user_by_id(conn, cur.lastrowid)
        self._send_json(HTTPStatus.CREATED, {"user": _serialize_user(row)})

    def _create_question(self, conn: DbConnection) -> None:
        user = self._require_user(conn)
        if not user:
            return
        body = self._read_json_body()
        normalized = validate_question_payload(body)

        publish_now = user["role"] == "admin" and bool(body.get("publish_immediately"))
        status = "verified" if publish_now else "pending"
        verified_by = user["id"] if publish_now else None
        now = utc_now_str()
        verified_at = now if publish_now else None

        cur = conn.execute(
            """
            INSERT INTO questions (
                author_id, qtype, exam_category, exam_name, state_name, grade, stream, subject, topic,
                difficulty, marks, available_mediums, image_data, content_en, content_hi, content_gu,
                status, admin_note, verified_by, verified_at, created_at, updated_at, sync_uuid
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                normalized["qtype"],
                normalized["exam_category"],
                normalized["exam_name"],
                normalized["state_name"],
                normalized["grade"],
                normalized["stream"],
                normalized["subject"],
                normalized["topic"],
                normalized["difficulty"],
                normalized["available_mediums"],
                normalized["image_data"],
                json.dumps(normalized["content_en"], ensure_ascii=False) if normalized["content_en"] else None,
                json.dumps(normalized["content_hi"], ensure_ascii=False) if normalized["content_hi"] else None,
                json.dumps(normalized["content_gu"], ensure_ascii=False) if normalized["content_gu"] else None,
                status,
                verified_by,
                verified_at,
                now,
                now,
                str(uuid.uuid4()),
            ),
        )
        conn.commit()
        row = self._fetch_question_by_id(conn, cur.lastrowid)
        self._send_json(HTTPStatus.CREATED, {"question": _serialize_question(row)})

    def _admin_verify_question(self, conn: DbConnection, question_id: int) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        existing = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
        if existing is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Question not found."})
            return

        body = self._read_json_body()
        action = (body.get("action") or "").strip().lower()
        if action not in {"verify", "reject"}:
            raise ValidationError("action must be 'verify' or 'reject'.")
        admin_note = (body.get("admin_note") or "").strip()
        if len(admin_note) > 500:
            raise ValidationError("admin_note cannot exceed 500 characters.")
        if action == "reject" and not admin_note:
            raise ValidationError("Please provide a brief reason (admin_note) when rejecting a question.")

        now = utc_now_str()
        new_status = "verified" if action == "verify" else "rejected"

        updates = body.get("updates")
        if updates is not None:
            normalized = validate_question_payload(updates)
            conn.execute(
                """
                UPDATE questions
                SET qtype = ?, exam_category = ?, exam_name = ?, state_name = ?, grade = ?, stream = ?,
                    subject = ?, topic = ?, difficulty = ?, available_mediums = ?, image_data = ?,
                    content_en = ?, content_hi = ?, content_gu = ?,
                    status = ?, admin_note = ?, verified_by = ?, verified_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    normalized["qtype"],
                    normalized["exam_category"],
                    normalized["exam_name"],
                    normalized["state_name"],
                    normalized["grade"],
                    normalized["stream"],
                    normalized["subject"],
                    normalized["topic"],
                    normalized["difficulty"],
                    normalized["available_mediums"],
                    normalized["image_data"],
                    json.dumps(normalized["content_en"], ensure_ascii=False) if normalized["content_en"] else None,
                    json.dumps(normalized["content_hi"], ensure_ascii=False) if normalized["content_hi"] else None,
                    json.dumps(normalized["content_gu"], ensure_ascii=False) if normalized["content_gu"] else None,
                    new_status,
                    admin_note,
                    admin["id"],
                    now,
                    now,
                    question_id,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE questions
                SET status = ?, admin_note = ?, verified_by = ?, verified_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_status, admin_note, admin["id"], now, now, question_id),
            )
        conn.commit()
        row = self._fetch_question_by_id(conn, question_id)
        self._send_json(HTTPStatus.OK, {"question": _serialize_question(row)})

    def _admin_verify_bulk(self, conn: DbConnection) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        body = self._read_json_body()
        raw_ids = body.get("question_ids")
        if not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > 250:
            raise ValidationError("question_ids must be a non-empty list of up to 250 question IDs.")
        q_ids = []
        for qid in raw_ids:
            if not isinstance(qid, int) or isinstance(qid, bool):
                raise ValidationError("All question_ids must be integers.")
            q_ids.append(qid)

        action = (body.get("action") or "verify").strip().lower()
        if action not in {"verify", "reject"}:
            raise ValidationError("action must be 'verify' or 'reject'.")
        admin_note = (body.get("admin_note") or "").strip()
        if len(admin_note) > 500:
            raise ValidationError("admin_note cannot exceed 500 characters.")
        if action == "reject" and not admin_note:
            raise ValidationError("Please provide an admin_note when rejecting questions.")

        now = utc_now_str()
        new_status = "verified" if action == "verify" else "rejected"
        placeholders = ",".join("?" for _ in q_ids)
        conn.execute(
            f"""
            UPDATE questions
            SET status = ?, admin_note = ?, verified_by = ?, verified_at = ?, updated_at = ?
            WHERE id IN ({placeholders})
            """,
            [new_status, admin_note, admin["id"], now, now, *q_ids],
        )
        conn.commit()
        self._send_json(HTTPStatus.OK, {"ok": True, "updated_count": len(q_ids), "status": new_status})

    def _admin_delete_bulk(self, conn: DbConnection) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        body = self._read_json_body()
        mode = str(body.get("mode") or "ids").strip().lower()
        if mode == "all":
            ensure_sync_uuids(conn)
            all_rows = conn.execute("SELECT sync_uuid, updated_at FROM questions").fetchall()
            deleted_count = len(all_rows)
            del_now = utc_now_str()
            for r in all_rows:
                record_tombstone(conn, "question", r.get("sync_uuid"), del_now, existing_updated_at=r.get("updated_at"))
            conn.execute("DELETE FROM questions")
            conn.commit()
            self._send_json(HTTPStatus.OK, {"ok": True, "deleted_count": deleted_count})
            return

        if mode != "ids":
            raise ValidationError("mode must be 'ids' or 'all'.")

        raw_ids = body.get("question_ids")
        if not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > 5000:
            raise ValidationError("question_ids must be a non-empty list of up to 5000 IDs.")
        q_ids = []
        for qid in raw_ids:
            if not isinstance(qid, int) or isinstance(qid, bool):
                raise ValidationError("All question_ids must be integers.")
            q_ids.append(qid)

        unique_ids = list(dict.fromkeys(q_ids))
        existing_count = 0
        del_now = utc_now_str()
        for idx in range(0, len(unique_ids), 400):
            chunk = unique_ids[idx : idx + 400]
            placeholders = ",".join("?" for _ in chunk)
            rows = conn.execute(f"SELECT id, sync_uuid, updated_at FROM questions WHERE id IN ({placeholders})", chunk).fetchall()
            existing_count += len(rows)
            for r in rows:
                record_tombstone(conn, "question", r.get("sync_uuid"), del_now, existing_updated_at=r.get("updated_at"))
            conn.execute(f"DELETE FROM questions WHERE id IN ({placeholders})", chunk)
        conn.commit()
        self._send_json(HTTPStatus.OK, {"ok": True, "deleted_count": existing_count})

    def _admin_import_excel(self, conn: DbConnection) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        body = self._read_json_body(max_bytes=MAX_EXCEL_IMPORT_BYTES)
        b64 = str(body.get("file_base64") or "").strip()
        if not b64:
            raise ValidationError("file_base64 is required.")
        if "," in b64 and b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]
        try:
            xlsx_bytes = base64.b64decode(b64, validate=True)
        except Exception as exc:
            raise ValidationError("Invalid base64 Excel payload.") from exc

        default_status = str(body.get("default_status") or "pending").strip().lower()
        if default_status not in {"pending", "verified", "rejected"}:
            raise ValidationError("default_status must be 'pending', 'verified', or 'rejected'.")

        items, parse_errors = parse_questions_xlsx(xlsx_bytes, default_status=default_status)
        if not items and parse_errors:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": parse_errors[0], "errors": parse_errors[:25]},
            )
            return

        now = utc_now_str()
        inserted = 0
        updated = 0
        errors = list(parse_errors)

        for item in items:
            norm = item["normalized"]
            status = item["status"]
            note = item["admin_note"]
            verified_by = admin["id"] if status != "pending" else None
            verified_at = now if status != "pending" else None
            existing_id = item["existing_id"]

            found = (
                conn.execute("SELECT id FROM questions WHERE id = ?", (existing_id,)).fetchone()
                if existing_id is not None
                else None
            )
            if found is not None:
                conn.execute(
                    """
                    UPDATE questions
                    SET qtype = ?, exam_category = ?, exam_name = ?, state_name = ?, grade = ?, stream = ?,
                        subject = ?, topic = ?, difficulty = ?, available_mediums = ?, image_data = ?,
                        content_en = ?, content_hi = ?, content_gu = ?,
                        status = ?, admin_note = ?, verified_by = ?, verified_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        norm["qtype"],
                        norm["exam_category"],
                        norm["exam_name"],
                        norm["state_name"],
                        norm["grade"],
                        norm["stream"],
                        norm["subject"],
                        norm["topic"],
                        norm["difficulty"],
                        norm["available_mediums"],
                        norm["image_data"],
                        json.dumps(norm["content_en"], ensure_ascii=False) if norm["content_en"] else None,
                        json.dumps(norm["content_hi"], ensure_ascii=False) if norm["content_hi"] else None,
                        json.dumps(norm["content_gu"], ensure_ascii=False) if norm["content_gu"] else None,
                        status,
                        note,
                        verified_by,
                        verified_at,
                        now,
                        existing_id,
                    ),
                )
                updated += 1
            else:
                conn.execute(
                    """
                    INSERT INTO questions (
                        author_id, qtype, exam_category, exam_name, state_name, grade, stream, subject, topic,
                        difficulty, marks, available_mediums, image_data, content_en, content_hi, content_gu,
                        status, admin_note, verified_by, verified_at, created_at, updated_at, sync_uuid
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        admin["id"],
                        norm["qtype"],
                        norm["exam_category"],
                        norm["exam_name"],
                        norm["state_name"],
                        norm["grade"],
                        norm["stream"],
                        norm["subject"],
                        norm["topic"],
                        norm["difficulty"],
                        norm["available_mediums"],
                        norm["image_data"],
                        json.dumps(norm["content_en"], ensure_ascii=False) if norm["content_en"] else None,
                        json.dumps(norm["content_hi"], ensure_ascii=False) if norm["content_hi"] else None,
                        json.dumps(norm["content_gu"], ensure_ascii=False) if norm["content_gu"] else None,
                        status,
                        note,
                        verified_by,
                        verified_at,
                        now,
                        now,
                        str(uuid.uuid4()),
                    ),
                )
                inserted += 1

        conn.commit()
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "inserted": inserted,
                "updated": updated,
                "error_count": len(errors),
                "errors": errors[:25],
            },
        )

    def _record_attempt(self, conn: DbConnection) -> None:
        user = self._require_user(conn)
        if not user:
            return
        body = self._read_json_body()
        question_id = body.get("question_id")
        is_correct = body.get("is_correct")
        if not isinstance(question_id, int) or isinstance(question_id, bool):
            raise ValidationError("question_id must be an integer.")
        if not isinstance(is_correct, bool):
            raise ValidationError("is_correct must be a boolean.")

        q = conn.execute("SELECT id, status FROM questions WHERE id = ?", (question_id,)).fetchone()
        if q is None or q["status"] != "verified":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Verified question not found."})
            return

        conn.execute(
            "INSERT INTO attempts (user_id, question_id, is_correct, created_at) VALUES (?, ?, ?, ?)",
            (user["id"], question_id, 1 if is_correct else 0, utc_now_str()),
        )
        conn.commit()
        self._send_json(HTTPStatus.CREATED, {"ok": True})

    def _start_mock_test(self, conn: DbConnection) -> None:
        user = self._current_user(conn)
        body = self._read_json_body()
        params = validate_mock_start_payload(body)

        if params["medium"] == "all":
            where = [
                "q.status = 'verified'",
                "(q.content_en IS NOT NULL OR q.content_hi IS NOT NULL OR q.content_gu IS NOT NULL)",
            ]
        else:
            medium_col = {"en": "q.content_en", "hi": "q.content_hi", "gu": "q.content_gu"}[params["medium"]]
            where = ["q.status = 'verified'", f"{medium_col} IS NOT NULL"]
        sql_params: list = []

        for key, col in [
            ("exam_category", "q.exam_category"),
            ("exam_name", "q.exam_name"),
            ("state_name", "q.state_name"),
            ("grade", "q.grade"),
            ("stream", "q.stream"),
            ("subject", "q.subject"),
            ("topic", "q.topic"),
        ]:
            val = params[key]
            if val and val.lower() != "all":
                if key == "stream":
                    where.append("(q.stream = ? OR LOWER(q.stream) = 'all')")
                else:
                    where.append(f"{col} = ?")
                sql_params.append(val)

        rows = conn.execute(
            f"""
            SELECT q.*, u.display_name AS author_name, u.username AS author_username, v.display_name AS verified_by_name
            FROM questions q
            JOIN users u ON u.id = q.author_id
            LEFT JOIN users v ON v.id = q.verified_by
            WHERE {' AND '.join(where)}
            ORDER BY q.id ASC
            """,
            sql_params,
        ).fetchall()

        if not rows:
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"error": "No verified questions match the selected exam/board, state, class, stream, medium, subject, or topic."},
            )
            return

        random.shuffle(rows)
        selected = rows[: params["num_questions"]]
        question_ids = [r["id"] for r in selected]
        total_q = len(selected)
        total_marks = total_q
        neg_per_wrong = 1 if params["exam_category"] == "competitive" else 0
        now = utc_now_str()

        cur = conn.execute(
            """
            INSERT INTO mock_tests (
                user_id, exam_category, exam_name, state_name, grade, stream, medium, subject, topic,
                question_ids, total_questions, marks_per_question, negative_marks_per_wrong, total_marks,
                status, started_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'in_progress', ?)
            """,
            (
                user["id"] if user else None,
                params["exam_category"],
                params["exam_name"],
                params["state_name"],
                params["grade"],
                params["stream"],
                params["medium"],
                params["subject"],
                params["topic"],
                json.dumps(question_ids),
                total_q,
                neg_per_wrong,
                total_marks,
                now,
            ),
        )
        conn.commit()

        self._send_json(
            HTTPStatus.CREATED,
            {
                "mock_test": {
                    "id": cur.lastrowid,
                    "exam_category": params["exam_category"],
                    "exam_name": params["exam_name"],
                    "state_name": params["state_name"],
                    "grade": params["grade"],
                    "stream": params["stream"],
                    "medium": params["medium"],
                    "subject": params["subject"],
                    "topic": params["topic"],
                    "total_questions": total_q,
                    "marks_per_question": 1,
                    "negative_marks_per_wrong": neg_per_wrong,
                    "per_question_time_sec": 60,
                    "total_marks": total_marks,
                    "available_matching": len(rows),
                },
                "questions": [_serialize_question(r, include_answers=False) for r in selected],
            },
        )

    def _submit_mock_test(self, conn: DbConnection, mock_test_id: int) -> None:
        test_row = conn.execute("SELECT * FROM mock_tests WHERE id = ?", (mock_test_id,)).fetchone()
        if test_row is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Mock test not found."})
            return
        if test_row["status"] == "completed":
            raise ValidationError("This mock test has already been submitted.")

        user = self._current_user(conn)
        if test_row["user_id"] is not None and (user is None or user["id"] != test_row["user_id"]):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "You cannot submit another user's mock test."})
            return

        body = self._read_json_body()
        answers_map = body.get("answers") or {}
        if not isinstance(answers_map, dict):
            raise ValidationError("answers must be an object mapping question_id to answer.")
        time_taken_sec = body.get("time_taken_sec", 0)
        if not isinstance(time_taken_sec, int) or isinstance(time_taken_sec, bool) or time_taken_sec < 0:
            time_taken_sec = 0

        q_ids = _decode_json_col(test_row["question_ids"])
        placeholders = ",".join("?" for _ in q_ids)
        q_rows = conn.execute(
            f"""
            SELECT q.*, u.display_name AS author_name, u.username AS author_username, v.display_name AS verified_by_name
            FROM questions q
            JOIN users u ON u.id = q.author_id
            LEFT JOIN users v ON v.id = q.verified_by
            WHERE q.id IN ({placeholders})
            """,
            q_ids,
        ).fetchall()
        by_id = {r["id"]: r for r in q_rows}

        neg_per_wrong = int(test_row.get("negative_marks_per_wrong") or 0)
        score = 0
        correct_count = 0
        wrong_count = 0
        unanswered_count = 0
        review_items = []
        now = utc_now_str()

        for qid in q_ids:
            q_row = by_id.get(qid)
            if not q_row:
                continue
            raw_ans = answers_map.get(str(qid))
            if raw_ans is None and qid in answers_map:
                raw_ans = answers_map.get(qid)
            answered, is_correct = _grade_question(q_row, raw_ans, test_row["medium"])

            if not answered:
                marks_awarded = 0
                unanswered_count += 1
            elif is_correct:
                marks_awarded = 1
                correct_count += 1
                score += 1
            else:
                marks_awarded = -neg_per_wrong
                wrong_count += 1
                score -= neg_per_wrong

            conn.execute(
                """
                INSERT INTO mock_test_answers (mock_test_id, question_id, user_answer, is_correct, marks_awarded)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    mock_test_id,
                    qid,
                    json.dumps(raw_ans, ensure_ascii=False) if raw_ans is not None else None,
                    1 if is_correct else 0,
                    marks_awarded,
                ),
            )
            if user and answered:
                conn.execute(
                    "INSERT INTO attempts (user_id, question_id, is_correct, created_at) VALUES (?, ?, ?, ?)",
                    (user["id"], qid, 1 if is_correct else 0, now),
                )

            review_items.append(
                {
                    "question": _serialize_question(q_row, include_answers=True),
                    "user_answer": raw_ans,
                    "answered": answered,
                    "is_correct": is_correct,
                    "marks_awarded": marks_awarded,
                }
            )

        conn.execute(
            """
            UPDATE mock_tests
            SET score = ?, correct_count = ?, wrong_count = ?, unanswered_count = ?,
                time_taken_sec = ?, status = 'completed', completed_at = ?
            WHERE id = ?
            """,
            (score, correct_count, wrong_count, unanswered_count, time_taken_sec, now, mock_test_id),
        )
        conn.commit()

        total_marks = int(test_row["total_marks"])
        pct = round((score / total_marks) * 100, 1) if total_marks > 0 else 0.0
        self._send_json(
            HTTPStatus.OK,
            {
                "result": {
                    "mock_test_id": mock_test_id,
                    "exam_category": test_row["exam_category"],
                    "exam_name": test_row["exam_name"],
                    "state_name": test_row.get("state_name") or "all",
                    "grade": test_row["grade"],
                    "stream": test_row.get("stream") or "all",
                    "medium": test_row["medium"],
                    "subject": test_row["subject"],
                    "topic": test_row["topic"],
                    "score": score,
                    "total_marks": total_marks,
                    "marks_per_question": 1,
                    "negative_marks_per_wrong": neg_per_wrong,
                    "correct_count": correct_count,
                    "wrong_count": wrong_count,
                    "unanswered_count": unanswered_count,
                    "accuracy_percent": pct,
                    "percentage": pct,
                    "time_taken_sec": time_taken_sec,
                    "completed_at": now,
                },
                "review": review_items,
            },
        )

    # ---- PUT / PATCH / DELETE handlers ----

    def _fetch_question_by_id(self, conn: DbConnection, question_id: int) -> dict | None:
        return conn.execute(
            """
            SELECT q.*, u.display_name AS author_name, u.username AS author_username, v.display_name AS verified_by_name
            FROM questions q
            JOIN users u ON u.id = q.author_id
            LEFT JOIN users v ON v.id = q.verified_by
            WHERE q.id = ?
            """,
            (question_id,),
        ).fetchone()

    def _handle_api_put(self, parsed) -> None:
        conn = get_connection(self.cfg)
        try:
            match = re.fullmatch(r"/api/questions/(\d+)", parsed.path)
            if not match:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
                return
            user = self._require_user(conn)
            if not user:
                return
            question_id = int(match.group(1))
            existing = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
            if existing is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Question not found."})
                return

            is_admin = user["role"] == "admin"
            is_author = existing["author_id"] == user["id"]
            if not is_admin:
                if not is_author:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "You can only edit your own questions."})
                    return
                if existing["status"] == "verified":
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Verified questions can only be edited by an Admin."})
                    return

            body = self._read_json_body()
            normalized = validate_question_payload(body)
            now = utc_now_str()
            new_status = existing["status"] if is_admin else "pending"
            new_note = existing["admin_note"] if is_admin else ""
            verified_by = existing.get("verified_by")
            verified_at = existing.get("verified_at")

            if is_admin:
                if "status" in body and body.get("status") is not None:
                    req_status = str(body.get("status")).strip().lower()
                    if req_status not in {"pending", "verified", "rejected"}:
                        raise ValidationError("status must be 'pending', 'verified', or 'rejected'.")
                    new_status = req_status
                    if req_status == "pending":
                        verified_by = None
                        verified_at = None
                    else:
                        verified_by = user["id"]
                        verified_at = now
                if "admin_note" in body and body.get("admin_note") is not None:
                    new_note = str(body.get("admin_note")).strip()
                    if len(new_note) > 500:
                        raise ValidationError("admin_note cannot exceed 500 characters.")
                    if new_status == "rejected" and not new_note:
                        raise ValidationError("Please provide a brief reason (admin_note) when rejecting a question.")
            else:
                verified_by = None
                verified_at = None

            conn.execute(
                """
                UPDATE questions
                SET qtype = ?, exam_category = ?, exam_name = ?, state_name = ?, grade = ?, stream = ?,
                    subject = ?, topic = ?, difficulty = ?, available_mediums = ?, image_data = ?,
                    content_en = ?, content_hi = ?, content_gu = ?,
                    status = ?, admin_note = ?, verified_by = ?, verified_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    normalized["qtype"],
                    normalized["exam_category"],
                    normalized["exam_name"],
                    normalized["state_name"],
                    normalized["grade"],
                    normalized["stream"],
                    normalized["subject"],
                    normalized["topic"],
                    normalized["difficulty"],
                    normalized["available_mediums"],
                    normalized["image_data"],
                    json.dumps(normalized["content_en"], ensure_ascii=False) if normalized["content_en"] else None,
                    json.dumps(normalized["content_hi"], ensure_ascii=False) if normalized["content_hi"] else None,
                    json.dumps(normalized["content_gu"], ensure_ascii=False) if normalized["content_gu"] else None,
                    new_status,
                    new_note,
                    verified_by,
                    verified_at,
                    now,
                    question_id,
                ),
            )
            conn.commit()
            row = self._fetch_question_by_id(conn, question_id)
            self._send_json(HTTPStatus.OK, {"question": _serialize_question(row)})
        except ValidationError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        finally:
            conn.close()

    def _handle_api_patch(self, parsed) -> None:
        conn = get_connection(self.cfg)
        try:
            if parsed.path == "/api/auth/me":
                user = self._require_user(conn)
                if not user:
                    return
                body = self._read_json_body()
                preferred_medium = body.get("preferred_medium", user["preferred_medium"])
                if preferred_medium not in {"en", "hi", "gu"}:
                    raise ValidationError("preferred_medium must be 'en', 'hi', or 'gu'.")
                profile = _extract_user_profile_fields(body, existing=user, require_full_profile=False)

                conn.execute(
                    """
                    UPDATE users
                    SET preferred_medium = ?, display_name = ?, first_name = ?, surname = ?,
                        city = ?, district = ?, state_name = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        preferred_medium,
                        profile["display_name"],
                        profile["first_name"],
                        profile["surname"],
                        profile["city"],
                        profile["district"],
                        profile["state_name"],
                        utc_now_str(),
                        user["id"],
                    ),
                )
                conn.commit()
                updated = {**user, "preferred_medium": preferred_medium, **profile}
                self._send_json(HTTPStatus.OK, {"user": updated})
                return

            user_match = re.fullmatch(r"/api/admin/users/(\d+)", parsed.path)
            if user_match:
                self._admin_update_user(conn, int(user_match.group(1)))
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
        except ValidationError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        finally:
            conn.close()

    def _admin_update_user(self, conn: DbConnection, target_user_id: int) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
        if existing is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "User not found."})
            return

        body = self._read_json_body()
        username = existing["username"]
        if "username" in body and body.get("username") is not None:
            username = str(body.get("username") or "").strip().lower()
            if not re.fullmatch(r"[a-z0-9_]{3,24}", username):
                raise ValidationError("Username must be 3-24 characters (letters, numbers, underscore).")

        profile = _extract_user_profile_fields(body, existing=existing, require_full_profile=False)

        mobile_number = existing["mobile_number"]
        if "mobile_number" in body:
            mobile_number = validate_mobile_number(body.get("mobile_number"), required=False)

        email = existing.get("email")
        if "email" in body:
            email = validate_email(body.get("email"), required=False)

        role = existing["role"]
        if "role" in body:
            role = (body.get("role") or "").strip().lower()
            if role not in {"student", "admin"}:
                raise ValidationError("role must be 'student' or 'admin'.")
            if target_user_id == admin["id"] and role != "admin":
                raise ValidationError("You cannot remove your own Admin role.")

        is_active = bool(existing["is_active"])
        blocked_until = existing.get("blocked_until")
        block_reason = str(existing.get("block_reason") or "")
        if "block_reason" in body:
            block_reason = _clean_str(body.get("block_reason"), "block_reason", required=False, max_len=255)

        unblock_req = bool(body.get("unblock")) or str(body.get("block_mode") or "").strip().lower() == "unblock"
        raw_duration = body.get("block_duration_minutes")
        raw_blocked_until = body.get("blocked_until")

        if unblock_req:
            is_active = True
            blocked_until = None
            block_reason = ""
        elif raw_duration is not None and raw_duration != "":
            if isinstance(raw_duration, bool) or not isinstance(raw_duration, (int, float)):
                try:
                    raw_duration = int(str(raw_duration).strip())
                except ValueError as exc:
                    raise ValidationError("block_duration_minutes must be a positive integer.") from exc
            mins = int(raw_duration)
            if mins <= 0 or mins > 5_256_000:
                raise ValidationError("block_duration_minutes must be between 1 and 5256000.")
            until_dt = datetime.now(timezone.utc) + timedelta(minutes=mins)
            blocked_until = until_dt.strftime("%Y-%m-%d %H:%M:%S")
            is_active = False
        elif "blocked_until" in body:
            if not raw_blocked_until:
                blocked_until = None
                if "is_active" not in body:
                    is_active = True
                    block_reason = ""
            else:
                try:
                    until_dt = parse_utc_dt(str(raw_blocked_until).strip())
                except ValueError as exc:
                    raise ValidationError("Invalid blocked_until datetime format.") from exc
                if until_dt <= datetime.now(timezone.utc):
                    raise ValidationError("blocked_until must be a future UTC date/time.")
                blocked_until = until_dt.strftime("%Y-%m-%d %H:%M:%S")
                is_active = False
        elif "is_active" in body:
            is_active = bool(body.get("is_active"))
            if is_active:
                blocked_until = None
                block_reason = ""
            else:
                blocked_until = None

        if target_user_id == admin["id"] and (not is_active or blocked_until is not None):
            raise ValidationError("You cannot block or deactivate your own active Admin account.")

        preferred_medium = existing["preferred_medium"]
        if "preferred_medium" in body:
            preferred_medium = (body.get("preferred_medium") or "").strip().lower()
            if preferred_medium not in {"en", "hi", "gu"}:
                raise ValidationError("preferred_medium must be 'en', 'hi', or 'gu'.")

        pw_hash = existing["password_hash"]
        salt = existing["salt"]
        password_changed = False
        if body.get("password"):
            new_pw = str(body.get("password"))
            if len(new_pw) < 6 or len(new_pw) > 128:
                raise ValidationError("Password must be 6-128 characters.")
            pw_hash, salt = hash_password(new_pw)
            password_changed = True

        try:
            conn.execute(
                """
                UPDATE users
                SET username = ?, display_name = ?, first_name = ?, surname = ?,
                    mobile_number = ?, email = ?, city = ?, district = ?, state_name = ?,
                    role = ?, is_active = ?, blocked_until = ?, block_reason = ?,
                    preferred_medium = ?, password_hash = ?, salt = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    username,
                    profile["display_name"],
                    profile["first_name"],
                    profile["surname"],
                    mobile_number,
                    email,
                    profile["city"],
                    profile["district"],
                    profile["state_name"],
                    role,
                    1 if is_active else 0,
                    blocked_until,
                    block_reason,
                    preferred_medium,
                    pw_hash,
                    salt,
                    utc_now_str(),
                    target_user_id,
                ),
            )
            if not is_active or blocked_until is not None or password_changed:
                keep_id = admin["id"] if (is_active and blocked_until is None and password_changed) else None
                self._revoke_user_sessions(conn, target_user_id, keep_current_if_id=keep_id)
            conn.commit()
        except Exception as exc:
            if is_integrity_error(exc):
                raise ValidationError("Username, email, or mobile number is already assigned to another user.") from exc
            raise

        row = self._fetch_admin_user_by_id(conn, target_user_id)
        self._send_json(HTTPStatus.OK, {"user": _serialize_user(row)})

    def _admin_reset_user_password(self, conn: DbConnection, target_user_id: int) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        existing = conn.execute("SELECT id, username FROM users WHERE id = ?", (target_user_id,)).fetchone()
        if existing is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "User not found."})
            return

        body = self._read_json_body()
        new_pw = str(body.get("new_password") or body.get("password") or "")
        if len(new_pw) < 6 or len(new_pw) > 128:
            raise ValidationError("New password must be 6-128 characters.")

        pw_hash, salt = hash_password(new_pw)
        conn.execute(
            "UPDATE users SET password_hash = ?, salt = ?, updated_at = ? WHERE id = ?",
            (pw_hash, salt, utc_now_str(), target_user_id),
        )
        self._revoke_user_sessions(conn, target_user_id, keep_current_if_id=admin["id"])
        conn.commit()

        row = self._fetch_admin_user_by_id(conn, target_user_id)
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "message": f"Password reset for @{existing['username']}. Active sessions signed out.",
                "user": _serialize_user(row),
            },
        )

    def _handle_api_delete(self, parsed) -> None:
        conn = get_connection(self.cfg)
        try:
            q_match = re.fullmatch(r"/api/questions/(\d+)", parsed.path)
            if q_match:
                user = self._require_user(conn)
                if not user:
                    return
                question_id = int(q_match.group(1))
                existing = conn.execute("SELECT id, author_id, status, sync_uuid, updated_at FROM questions WHERE id = ?", (question_id,)).fetchone()
                if existing is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Question not found."})
                    return
                if user["role"] != "admin":
                    if existing["author_id"] != user["id"] or existing["status"] == "verified":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Cannot delete this question."})
                        return
                record_tombstone(conn, "question", existing.get("sync_uuid"), utc_now_str(), existing_updated_at=existing.get("updated_at"))
                conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
                conn.commit()
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            u_match = re.fullmatch(r"/api/admin/users/(\d+)", parsed.path)
            if u_match:
                admin = self._require_admin(conn)
                if not admin:
                    return
                target_id = int(u_match.group(1))
                if target_id == admin["id"]:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "You cannot delete your own Admin account."})
                    return
                existing = conn.execute("SELECT id, sync_uuid, updated_at FROM users WHERE id = ?", (target_id,)).fetchone()
                if existing is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "User not found."})
                    return
                record_tombstone(conn, "user", existing.get("sync_uuid"), utc_now_str(), existing_updated_at=existing.get("updated_at"))
                conn.execute("DELETE FROM users WHERE id = ?", (target_id,))
                conn.commit()
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
        finally:
            conn.close()

    def _sync_status(self, conn: DbConnection) -> None:
        if not self._require_sync_auth(conn):
            return
        u_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
        q_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM questions").fetchone()["cnt"]
        last_q = conn.execute("SELECT MAX(updated_at) AS ts FROM questions").fetchone()["ts"]
        last_u = conn.execute("SELECT MAX(updated_at) AS ts FROM users").fetchone()["ts"]
        last_sync_row = conn.execute(
            "SELECT meta_value FROM app_meta WHERE meta_key = 'sync_last_success_at'"
        ).fetchone()
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "server_time": utc_now_str(),
                "db_backend": self.cfg.db_backend,
                "db_persistent": not is_ephemeral_db(self.cfg),
                "users_count": int(u_cnt),
                "questions_count": int(q_cnt),
                "latest_question_updated_at": _format_dt(last_q),
                "latest_user_updated_at": _format_dt(last_u),
                "last_sync_at": last_sync_row["meta_value"] if last_sync_row else None,
            },
        )

    def _sync_export(self, conn: DbConnection, qs: dict) -> None:
        if not self._require_sync_auth(conn):
            return
        since = (qs.get("since", [""])[0] or "").strip()
        bundle = export_sync_bundle(conn, since=since)
        self._send_json(HTTPStatus.OK, bundle)

    def _sync_import(self, conn: DbConnection) -> None:
        if not self._require_sync_auth(conn):
            return
        body = self._read_json_body(max_bytes=MAX_SYNC_IMPORT_BYTES)
        result = apply_sync_bundle(conn, body)
        self._send_json(HTTPStatus.OK, result)

    def _sync_trigger(self, conn: DbConnection) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        if not self.cfg.sync_remote_url:
            raise ValidationError("SYNC_REMOTE_URL is not configured on this server.")
        try:
            res = sync_once(self.cfg)
            self._send_json(HTTPStatus.OK, res)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_GATEWAY, {"error": f"Sync failed: {exc}"})


def create_server(cfg: AppConfig | None = None) -> ThreadingHTTPServer:
    """Initialize database and return a configured ThreadingHTTPServer."""
    cfg = cfg or get_config()
    init_db(cfg)
    handler_cls = partial(ExamRequestHandler, cfg=cfg)
    return ThreadingHTTPServer((cfg.host, cfg.port), handler_cls)


def _start_background_sync(cfg: AppConfig) -> None:
    def _loop() -> None:
        while True:
            try:
                res = sync_once(cfg)
                if any(
                    res[k] > 0
                    for k in (
                        "pulled_users",
                        "pulled_questions",
                        "pulled_deleted",
                        "pushed_users",
                        "pushed_questions",
                        "pushed_deleted",
                    )
                ):
                    print(f"[svlexamsaathi Sync] {res}", flush=True)
            except Exception as exc:
                print(f"[svlexamsaathi Sync Error] {exc}", file=sys.stderr, flush=True)
            time.sleep(cfg.sync_interval_sec)

    t = threading.Thread(target=_loop, daemon=True, name="svlexamsaathi-sync")
    t.start()


def main() -> None:
    cfg = get_config()
    parser = argparse.ArgumentParser(description="svlexamsaathi MySQL/PostgreSQL/SQLite REST API & PWA Server")
    parser.add_argument("--host", default=cfg.host)
    parser.add_argument("--port", type=int, default=cfg.port)
    parser.add_argument("--backend", choices=["mysql", "postgres", "postgresql", "sqlite"], default=cfg.db_backend)
    parser.add_argument("--sync", action="store_true", help="Enable background two-way sync with SYNC_REMOTE_URL")
    args = parser.parse_args()

    selected_backend = "postgres" if args.backend == "postgresql" else args.backend
    effective_cfg = replace(
        cfg,
        db_backend=selected_backend,
        host=args.host,
        port=args.port,
    )
    if is_ephemeral_db(effective_cfg):
        print(
            "WARNING: SQLite is using volatile/ephemeral storage; uploaded data will be lost on restart/sleep. "
            "Configure DATABASE_URL (PostgreSQL) or MYSQL_URL (MySQL) for persistent storage.",
            file=sys.stderr,
        )
    srv = create_server(effective_cfg)
    if (args.sync or effective_cfg.sync_auto_start) and effective_cfg.sync_remote_url:
        _start_background_sync(effective_cfg)
        print(f"svlexamsaathi background sync active -> {effective_cfg.sync_remote_url} (every {effective_cfg.sync_interval_sec}s)")
    print(f"svlexamsaathi ({effective_cfg.db_backend.upper()}) running at http://localhost:{effective_cfg.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
