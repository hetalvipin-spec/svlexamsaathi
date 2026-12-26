"""HTTP REST API and static PWA server for svlexamsaathi (MySQL / PostgreSQL / SQLite)."""

import argparse
import base64
import gzip
import hashlib
import json
import mimetypes
import random
import re
import sys
import threading
import time
import unicodedata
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
    merge_grades,
    parse_grades,
    validate_email,
    validate_mock_start_payload,
    validate_mobile_number,
    validate_question_payload,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY_BYTES = 1024 * 1024
MAX_EXCEL_IMPORT_BYTES = 16 * 1024 * 1024
MAX_SYNC_IMPORT_BYTES = 32 * 1024 * 1024

_COMPRESSIBLE_PREFIXES = ("text/", "application/json", "application/javascript", "application/manifest+json", "image/svg+xml")
_STATIC_CACHE_LOCK = threading.Lock()
_STATIC_CACHE: dict[str, tuple[int, int, bytes, bytes | None, str, str]] = {}
_READ_CACHE_LOCK = threading.Lock()
_READ_CACHE_TTL_SEC = 30.0
_READ_CACHE: dict[tuple, tuple[float, dict]] = {}


def invalidate_read_cache() -> None:
    """Clear short-TTL cached catalog/stats payloads after any write mutation."""
    with _READ_CACHE_LOCK:
        _READ_CACHE.clear()


def _get_cached_read(key: tuple) -> dict | None:
    now = time.monotonic()
    with _READ_CACHE_LOCK:
        entry = _READ_CACHE.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if now >= expires_at:
            del _READ_CACHE[key]
            return None
        return payload


def _set_cached_read(key: tuple, payload: dict) -> None:
    with _READ_CACHE_LOCK:
        if len(_READ_CACHE) > 64:
            _READ_CACHE.clear()
        _READ_CACHE[key] = (time.monotonic() + _READ_CACHE_TTL_SEC, payload)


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


def _grade_match_sql(col: str, target_grade: str) -> tuple[str, list[str]]:
    """Build a dialect-safe SQL predicate matching target_grade as an exact comma-separated token."""
    t = " ".join(str(target_grade or "").strip().split()).lower()
    norm_expr = f"LOWER(REPLACE({col}, ', ', ','))"
    return (
        f"({norm_expr} = ? OR {norm_expr} LIKE ? OR {norm_expr} LIKE ? OR {norm_expr} LIKE ?)",
        [t, f"{t},%", f"%,{t},%", f"%,{t}"],
    )


def _effective_class_lock(user: dict | None) -> str | None:
    """Return assigned class (e.g. 'Class 9') if user is a class-assigned student, else None."""
    if not user:
        return None
    if user.get("role") == "admin":
        return None
    if (user.get("user_category") or "student").strip().lower() == "teacher":
        return None
    cls = str(user.get("student_class") or "").strip()
    if cls and cls.lower() != "all":
        return cls
    return None


def _extract_user_category_and_class(
    body: dict,
    existing: dict | None = None,
    *,
    require_class_for_student: bool = False,
    role: str = "student",
) -> tuple[str, str]:
    """Validate and normalize user_category ('student'|'teacher') and student_class."""
    if "user_category" in body and body.get("user_category") is not None and str(body.get("user_category")).strip() != "":
        cat = str(body.get("user_category")).strip().lower()
        if cat not in {"student", "teacher"}:
            raise ValidationError("user_category must be 'student' or 'teacher'.")
    elif existing is not None:
        cat = str(existing.get("user_category") or "student").strip().lower()
        if cat not in {"student", "teacher"}:
            cat = "student"
    else:
        cat = "student"

    if role == "admin" or cat == "teacher":
        return cat, ""

    if "student_class" in body or "class_name" in body:
        raw_cls = body.get("student_class") if "student_class" in body else body.get("class_name")
        student_class = _clean_str(raw_cls, "Class", required=require_class_for_student, max_len=40)
    elif existing is not None:
        student_class = str(existing.get("student_class") or "").strip()
    else:
        student_class = ""

    if require_class_for_student and (not student_class or student_class.lower() == "all"):
        raise ValidationError("Please select a class for Student registration.")
    return cat, student_class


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
        "user_category": row.get("user_category") or "student",
        "student_class": row.get("student_class") or "",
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
        "grades": parse_grades(row["grade"] or "All", max_classes=100) or ["All"],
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

    def _accepts_gzip(self) -> bool:
        return "gzip" in (self.headers.get("Accept-Encoding") or "").lower()

    def _send_json(self, status: int, payload: dict | list) -> None:
        raw_body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        use_gzip = False
        body = raw_body
        if len(raw_body) >= 512 and self._accepts_gzip():
            compressed = gzip.compress(raw_body, compresslevel=5)
            if len(compressed) < len(raw_body):
                body = compressed
                use_gzip = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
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
        if parsed.path in ("/disclaimer", "/terms"):
            self._serve_static("/disclaimer.html")
            return
        self._serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api_post(parsed)
            invalidate_read_cache()
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api_put(parsed)
            invalidate_read_cache()
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api_patch(parsed)
            invalidate_read_cache()
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api_delete(parsed)
            invalidate_read_cache()
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def _serve_static(self, req_path: str) -> None:
        if req_path in {"", "/"}:
            req_path = "/index.html"
        has_version = "v=" in (urlparse(self.path).query or "")
        safe_rel = req_path.lstrip("/")
        target = (STATIC_DIR / safe_rel).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            target = STATIC_DIR / "index.html"
            has_version = False
        cache_key = str(target)
        stat = target.stat()
        mtime_ns = stat.st_mtime_ns
        file_size = stat.st_size
        with _STATIC_CACHE_LOCK:
            cached = _STATIC_CACHE.get(cache_key)
        if cached and cached[0] == mtime_ns and cached[1] == file_size:
            _, _, raw_data, gz_data, etag, mime_type = cached
        else:
            mime_type, _ = mimetypes.guess_type(cache_key)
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
            mime_type = mime_type or "application/octet-stream"
            raw_data = target.read_bytes()
            gz_data = None
            if len(raw_data) >= 512 and mime_type.startswith(_COMPRESSIBLE_PREFIXES):
                comp = gzip.compress(raw_data, compresslevel=6)
                if len(comp) < len(raw_data):
                    gz_data = comp
            etag = f'"{hashlib.sha256(raw_data).hexdigest()[:16]}"'
            with _STATIC_CACHE_LOCK:
                _STATIC_CACHE[cache_key] = (mtime_ns, file_size, raw_data, gz_data, etag, mime_type)

        if target.name in {"index.html", "sw.js"}:
            cache_control = "no-cache"
        elif has_version:
            cache_control = "public, max-age=604800"
        else:
            cache_control = "public, max-age=300"

        if_none_match = (self.headers.get("If-None-Match") or "").strip()
        if if_none_match and (if_none_match == etag or if_none_match == "*"):
            self.send_response(HTTPStatus.NOT_MODIFIED)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", cache_control)
            self.end_headers()
            return

        use_gzip = gz_data is not None and self._accepts_gzip()
        data = gz_data if use_gzip else raw_data
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type)
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", cache_control)
        self.send_header("Content-Length", str(len(data)))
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

            if path == "/api/admin/mock-tests/history":
                self._admin_get_mock_history(conn, qs)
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

            if path == "/api/questions/template.xlsx":
                self._user_template_excel(conn)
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
        """Return verified question hierarchy for Mock Test selectors (scoped to class for students)."""
        user = self._current_user(conn)
        class_lock = _effective_class_lock(user)
        cache_key = ("catalog", self.cfg.db_backend, str(self.cfg.sqlite_path), class_lock.lower() if class_lock else "")
        cached = _get_cached_read(cache_key)
        if cached is not None:
            self._send_json(HTTPStatus.OK, cached)
            return
        where_sql = "WHERE status = 'verified'"
        params: list = []
        if class_lock:
            g_sql, g_params = _grade_match_sql("grade", class_lock)
            where_sql += f" AND {g_sql}"
            params.extend(g_params)
        rows = conn.execute(
            f"""
            SELECT exam_category, exam_name, state_name, grade, stream, subject, topic, difficulty, qtype,
                   (content_en IS NOT NULL) AS has_en,
                   (content_hi IS NOT NULL) AS has_hi,
                   (content_gu IS NOT NULL) AS has_gu,
                   COUNT(*) AS cnt
            FROM questions
            {where_sql}
            GROUP BY exam_category, exam_name, state_name, grade, stream, subject, topic, difficulty, qtype,
                     (content_en IS NOT NULL), (content_hi IS NOT NULL), (content_gu IS NOT NULL)
            ORDER BY exam_category, exam_name, state_name, grade, stream, subject, topic, difficulty, qtype
            """,
            params,
        ).fetchall()
        merged: dict[tuple, dict] = {}
        class_lock_low = class_lock.lower() if class_lock else ""
        for r in rows:
            has_en = bool(r["has_en"])
            has_hi = bool(r["has_hi"])
            has_gu = bool(r["has_gu"])
            cnt = int(r["cnt"])
            grades = parse_grades(r["grade"] or "All", max_classes=100) or ["All"]
            for single_grade in grades:
                if class_lock_low and single_grade.lower() != class_lock_low:
                    continue
                bucket_key = (
                    r["exam_category"],
                    r["exam_name"],
                    r["state_name"],
                    single_grade,
                    r["stream"],
                    r["subject"],
                    r["topic"],
                    r["difficulty"],
                    r["qtype"],
                    has_en,
                    has_hi,
                    has_gu,
                )
                if bucket_key in merged:
                    merged[bucket_key]["cnt"] += cnt
                else:
                    merged[bucket_key] = {
                        "exam_category": r["exam_category"],
                        "exam_name": r["exam_name"],
                        "state_name": r["state_name"],
                        "grade": single_grade,
                        "stream": r["stream"],
                        "subject": r["subject"],
                        "topic": r["topic"],
                        "difficulty": r["difficulty"],
                        "qtype": r["qtype"],
                        "has_en": has_en,
                        "has_hi": has_hi,
                        "has_gu": has_gu,
                        "cnt": cnt,
                    }
        items = [merged[k] for k in sorted(merged.keys())]
        payload = {"items": items}
        _set_cached_read(cache_key, payload)
        self._send_json(HTTPStatus.OK, payload)

    def _query_questions(self, conn: DbConnection, qs: dict, forced_scope: str | None = None) -> list[dict] | None:
        scope = (forced_scope or qs.get("scope", ["verified"])[0] or "verified").lower()
        where_clauses = []
        params: list = []

        if scope == "verified":
            where_clauses.append("q.status = 'verified'")
            class_lock = _effective_class_lock(self._current_user(conn))
            if class_lock:
                g_sql, g_params = _grade_match_sql("q.grade", class_lock)
                where_clauses.append(g_sql)
                params.extend(g_params)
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
                    params.append(val)
                elif param_name == "grade":
                    g_sql, g_params = _grade_match_sql(col_name, val)
                    where_clauses.append(g_sql)
                    params.extend(g_params)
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

    def _user_template_excel(self, conn: DbConnection) -> None:
        user = self._require_user(conn)
        if not user:
            return
        self._send_bytes(
            HTTPStatus.OK,
            build_template_xlsx(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename="svlexamsaathi_questions_template.xlsx",
        )

    def _get_stats(self, conn: DbConnection) -> None:
        user = self._current_user(conn)
        class_lock = _effective_class_lock(user)
        base_cache_key = ("stats_base", self.cfg.db_backend, str(self.cfg.sqlite_path), class_lock.lower() if class_lock else "")
        cached_base = _get_cached_read(base_cache_key)
        if cached_base is not None:
            result: dict = {
                "total_verified": cached_base["total_verified"],
                "photo_questions": cached_base["photo_questions"],
                "by_type": dict(cached_base["by_type"]),
                "by_exam": dict(cached_base["by_exam"]),
            }
        else:
            v_where = "WHERE status = 'verified'"
            v_params: list = []
            if class_lock:
                g_sql, g_params = _grade_match_sql("grade", class_lock)
                v_where += f" AND {g_sql}"
                v_params.extend(g_params)

            verified_rows = conn.execute(
                f"SELECT qtype, COUNT(*) AS cnt FROM questions {v_where} GROUP BY qtype",
                v_params,
            ).fetchall()
            by_type = {r["qtype"]: int(r["cnt"]) for r in verified_rows}
            total_verified = sum(by_type.values())

            by_exam_rows = conn.execute(
                f"SELECT exam_name, COUNT(*) AS cnt FROM questions {v_where} GROUP BY exam_name ORDER BY cnt DESC",
                v_params,
            ).fetchall()
            by_exam = {r["exam_name"]: int(r["cnt"]) for r in by_exam_rows}

            photo_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM questions {v_where} AND image_data IS NOT NULL AND image_data != ''",
                v_params,
            ).fetchone()

            base_payload: dict = {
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
            _set_cached_read(base_cache_key, base_payload)
            result = {
                "total_verified": base_payload["total_verified"],
                "photo_questions": base_payload["photo_questions"],
                "by_type": dict(base_payload["by_type"]),
                "by_exam": dict(base_payload["by_exam"]),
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
            SELECT id, user_id, exam_category, exam_name, state_name, grade, stream, medium, subject, topic, difficulty,
                   total_questions, marks_per_question, negative_marks_per_wrong, total_marks, score,
                   correct_count, wrong_count, unanswered_count, time_taken_sec,
                   status, started_at, completed_at
            FROM mock_tests
            WHERE user_id = ? AND status = 'completed'
            ORDER BY completed_at DESC, id DESC
            LIMIT 200
            """,
            (user["id"],),
        ).fetchall()
        summary = self._summarize_mock_history_rows(rows)
        self._send_json(HTTPStatus.OK, {"history": rows, "summary": summary})

    @staticmethod
    def _summarize_mock_history_rows(rows: list[dict]) -> dict:
        sum_score = 0
        sum_marks = 0
        pct_sum = 0.0
        best_pct = None
        total_time = 0
        student_ids = set()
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
            total_time += int(r.get("time_taken_sec") or 0)
            if best_pct is None or pct > best_pct:
                best_pct = pct
            if r.get("user_id") is not None:
                student_ids.add(int(r["user_id"]))
        total_exams = len(rows)
        return {
            "total_exams": total_exams,
            "total_score": sum_score,
            "total_marks": sum_marks,
            "overall_percentage": round((sum_score / sum_marks) * 100, 1) if sum_marks > 0 else 0.0,
            "average_percentage": round(pct_sum / total_exams, 1) if total_exams > 0 else 0.0,
            "best_percentage": best_pct if best_pct is not None else 0.0,
            "total_time_sec": total_time,
            "total_students": len(student_ids),
        }

    def _admin_get_mock_history(self, conn: DbConnection, qs: dict) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        where_clauses = ["m.status = 'completed'"]
        params: list = []

        raw_user_id = (qs.get("user_id", [""])[0] or "").strip()
        if raw_user_id and raw_user_id.lower() != "all":
            try:
                uid = int(raw_user_id)
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid user_id filter."})
                return
            where_clauses.append("m.user_id = ?")
            params.append(uid)

        exam_cat = (qs.get("exam_category", [""])[0] or "").strip().lower()
        if exam_cat and exam_cat != "all":
            if exam_cat not in {"competitive", "school_exam"}:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid exam_category filter."})
                return
            where_clauses.append("m.exam_category = ?")
            params.append(exam_cat)

        difficulty = (qs.get("difficulty", [""])[0] or "").strip().lower()
        if difficulty and difficulty != "all":
            if difficulty not in {"easy", "medium", "hard"}:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid difficulty filter."})
                return
            where_clauses.append("m.difficulty = ?")
            params.append(difficulty)

        search = (qs.get("search", [""])[0] or "").strip().lower()
        if search:
            where_clauses.append(
                "(LOWER(COALESCE(u.display_name, '')) LIKE ? "
                "OR LOWER(COALESCE(u.username, '')) LIKE ? "
                "OR LOWER(COALESCE(m.exam_name, '')) LIKE ? "
                "OR LOWER(COALESCE(m.subject, '')) LIKE ? "
                "OR LOWER(COALESCE(m.topic, '')) LIKE ? "
                "OR LOWER(COALESCE(m.difficulty, '')) LIKE ? "
                "OR LOWER(COALESCE(m.state_name, '')) LIKE ? "
                "OR LOWER(COALESCE(m.grade, '')) LIKE ?)"
            )
            like_term = f"%{search}%"
            params.extend([like_term] * 8)

        where_sql = "WHERE " + " AND ".join(where_clauses)
        rows = conn.execute(
            f"""
            SELECT m.id, m.user_id, u.display_name AS user_display_name, u.username AS user_username,
                   u.role AS user_role,
                   m.exam_category, m.exam_name, m.state_name, m.grade, m.stream, m.medium, m.subject, m.topic, m.difficulty,
                   m.total_questions, m.marks_per_question, m.negative_marks_per_wrong, m.total_marks, m.score,
                   m.correct_count, m.wrong_count, m.unanswered_count, m.time_taken_sec,
                   m.status, m.started_at, m.completed_at
            FROM mock_tests m
            LEFT JOIN users u ON u.id = m.user_id
            {where_sql}
            ORDER BY m.completed_at DESC, m.id DESC
            LIMIT 500
            """,
            params,
        ).fetchall()
        summary = self._summarize_mock_history_rows(rows)
        self._send_json(HTTPStatus.OK, {"history": rows, "summary": summary})

    def _get_mock_test_detail(self, conn: DbConnection, mock_test_id: int) -> None:
        user = self._require_user(conn)
        if not user:
            return
        test_row = conn.execute(
            """
            SELECT m.*, u.display_name AS user_display_name, u.username AS user_username
            FROM mock_tests m
            LEFT JOIN users u ON u.id = m.user_id
            WHERE m.id = ?
            """,
            (mock_test_id,),
        ).fetchone()
        if test_row is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Mock test not found."})
            return
        if user["role"] != "admin" and test_row["user_id"] != user["id"]:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Access denied. You can only view your own exam history."})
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
                    "user_id": test_row.get("user_id"),
                    "user_display_name": test_row.get("user_display_name"),
                    "user_username": test_row.get("user_username"),
                    "exam_category": test_row["exam_category"],
                    "exam_name": test_row["exam_name"],
                    "state_name": test_row.get("state_name") or "all",
                    "grade": test_row["grade"],
                    "stream": test_row.get("stream") or "all",
                    "medium": test_row["medium"],
                    "subject": test_row["subject"],
                    "topic": test_row["topic"],
                    "difficulty": test_row.get("difficulty") or "all",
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
               u.role, u.user_category, u.student_class, u.is_active, u.blocked_until, u.block_reason, u.preferred_medium, u.created_at,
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
            if path == "/api/questions/import-excel":
                self._user_import_excel(conn)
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
            if path == "/api/admin/questions/rename-field":
                self._admin_rename_field(conn)
                return
            if path == "/api/admin/mock-tests/delete-bulk":
                self._admin_delete_mock_tests_bulk(conn)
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

        explicit_category = "user_category" in body and str(body.get("user_category") or "").strip() != ""
        user_category, student_class = _extract_user_category_and_class(
            body,
            require_class_for_student=explicit_category,
            role="student",
        )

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
                    role, user_category, student_class, is_active, preferred_medium, password_hash, salt, created_at, updated_at, sync_uuid
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'student', ?, ?, 1, ?, ?, ?, ?, ?, ?)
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
                    user_category,
                    student_class,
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
            "user_category": user_category,
            "student_class": student_class,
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
                   role, user_category, student_class, is_active, blocked_until, block_reason, preferred_medium, password_hash, salt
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
            "user_category": row.get("user_category") or "student",
            "student_class": row.get("student_class") or "",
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

        user_category, student_class = _extract_user_category_and_class(
            body,
            require_class_for_student=False,
            role=role,
        )
        pw_hash, salt = hash_password(password)
        now = utc_now_str()
        user_uuid = str(uuid.uuid4())
        try:
            cur = conn.execute(
                """
                INSERT INTO users (
                    username, display_name, first_name, surname,
                    mobile_number, email, city, district, state_name,
                    role, user_category, student_class, is_active, preferred_medium, password_hash, salt, created_at, updated_at, sync_uuid
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    user_category,
                    student_class,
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

    _GENERIC_OBJECTIVE_PROMPTS = frozenset(
        {
            "choose the correct option",
            "choose the correct statement",
            "which of the following is correct",
            "find the odd one out",
            "identify the correct statement",
        }
    )

    _EXAM_SOURCE_TAG_RE = re.compile(
        r"(?:cbse|gbse|rbse|mpbse|icse|isc|ncert|exemplar|sqp|pyq|board|dwps|rajkot|"
        r"ssc|upsc|ctet|tet|neet|jee|patwari|gramsevak|tgt|pgt|bank|clerk|pro|"
        r"picture[- ]based|competency|pattern|maths?\s*041|science\s*086|it\s*402|"
        r"^\s*(?:19|20)\d{2}(?:\s*[-–—/]\s*(?:(?:19|20)?\d{2}))?\s*$)",
        re.IGNORECASE,
    )

    @classmethod
    def _norm_question_text(cls, val: str | None) -> str:
        raw = str(val or "")
        s = unicodedata.normalize("NFC", raw)
        # Remove invisible zero-width / BOM characters and normalize NBSP
        s = re.sub(r"[\u200b-\u200f\u202a-\u202e\ufeff]", "", s)
        s = s.replace("\xa0", " ").strip()
        if not s:
            return ""
        # Strip leading question numbering prefixes (e.g. "Q1.", "Q. 2)", "Question 3:", "1.", "(1)")
        s = re.sub(
            r"^(?:(?:q(?:uestion)?\s*\.?\s*\d+|\d+)\s*[\.\)\:\-–—]\s*|\(\s*\d+\s*\)\s*|\[\s*\d+\s*\]\s*)+",
            "",
            s,
            flags=re.IGNORECASE,
        )
        # Strip trailing exam/board/school/year tags in () or [] without touching math parentheticals
        while True:
            m = re.search(r"\s*([\(\[]([^()\[\]]{2,80})[\)\]])\s*$", s)
            if m and cls._EXAM_SOURCE_TAG_RE.search(m.group(2)):
                s = s[: m.start()].rstrip()
            else:
                break
        # Normalize smart quotes and fill-in-the-blank lengths
        s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
        s = re.sub(r"_{2,}|\.{3,}|\u2026", " ___ ", s)
        # Strip harmless prose punctuation while preserving math symbols (+ - − × ÷ = ≠ < > ≤ ≥ % / ^ √ ° ² ³)
        # and all Devanagari/Gujarati combining marks/matras
        s = re.sub(r"[\.\?\!\,\;\:\'\"\(\)\[\]\{\}\u0964\u0965\|]+", " ", s)
        norm = re.sub(r"\s+", " ", s).strip().casefold()
        if not norm:
            return re.sub(r"\s+", " ", raw.strip()).casefold()
        return norm

    @staticmethod
    def _question_row_matches_normalized(found: dict, norm: dict, status: str, note: str) -> bool:
        """Return True if an existing question row is already identical to the incoming normalized payload."""
        scalar_checks = (
            ("qtype", norm["qtype"], True),
            ("exam_category", norm["exam_category"], True),
            ("exam_name", norm["exam_name"], False),
            ("state_name", norm["state_name"], False),
            ("grade", norm["grade"], False),
            ("stream", norm["stream"], False),
            ("subject", norm["subject"], True),
            ("topic", norm["topic"], False),
            ("difficulty", norm["difficulty"], True),
            ("status", status, True),
            ("admin_note", note, False),
        )
        for col, expected, lower in scalar_checks:
            actual = str(found.get(col) or "").strip()
            exp = str(expected or "").strip()
            if lower:
                actual = actual.lower()
                exp = exp.lower()
            if actual != exp:
                return False
        if (found.get("image_data") or None) != (norm["image_data"] or None):
            return False
        for col in ("content_en", "content_hi", "content_gu"):
            if _decode_json_col(found.get(col)) != norm[col]:
                return False
        return True

    @classmethod
    def _question_dedup_keys(
        cls,
        qtype: str,
        content_en,
        content_hi,
        content_gu,
        image_data: str | None,
    ) -> set[tuple]:
        qt = (qtype or "objective").strip().lower()
        img_key = hashlib.sha256(image_data.strip().encode("utf-8")).hexdigest() if image_data else ""
        keys: set[tuple] = set()
        for lang, raw_block in (("en", content_en), ("hi", content_hi), ("gu", content_gu)):
            block = _decode_json_col(raw_block)
            if not isinstance(block, dict):
                continue
            prompt = cls._norm_question_text(block.get("prompt"))
            if not prompt:
                continue
            if qt == "matching":
                pairs = tuple(
                    sorted(
                        (
                            cls._norm_question_text(p.get("left")),
                            cls._norm_question_text(p.get("right")),
                        )
                        for p in (block.get("pairs") or [])
                        if isinstance(p, dict)
                    )
                )
                keys.add((qt, lang, prompt, img_key, pairs))
            elif qt == "objective" and prompt in cls._GENERIC_OBJECTIVE_PROMPTS:
                opts = tuple(sorted(cls._norm_question_text(o) for o in (block.get("options") or [])))
                keys.add((qt, lang, prompt, img_key, opts))
            else:
                keys.add((qt, lang, prompt, img_key))
        return keys

    @classmethod
    def _register_dedup_keys(
        cls,
        dedup_index: dict[tuple, int],
        question_id: int,
        qtype: str,
        content_en,
        content_hi,
        content_gu,
        image_data: str | None,
        replace_existing: bool = False,
    ) -> None:
        if replace_existing:
            stale = [k for k, qid in dedup_index.items() if qid == question_id]
            for k in stale:
                del dedup_index[k]
        for k in cls._question_dedup_keys(qtype, content_en, content_hi, content_gu, image_data):
            dedup_index.setdefault(k, int(question_id))

    @classmethod
    def _build_dedup_index(cls, conn: DbConnection) -> dict[tuple, int]:
        rows = conn.execute(
            "SELECT id, qtype, image_data, content_en, content_hi, content_gu FROM questions ORDER BY id ASC"
        ).fetchall()
        idx: dict[tuple, int] = {}
        for r in rows:
            cls._register_dedup_keys(
                idx,
                int(r["id"]),
                r["qtype"],
                r.get("content_en"),
                r.get("content_hi"),
                r.get("content_gu"),
                r.get("image_data"),
            )
        return idx

    @classmethod
    def _find_duplicate_question_id(
        cls,
        conn: DbConnection,
        normalized: dict,
        exclude_id: int | None = None,
        dedup_index: dict[tuple, int] | None = None,
    ) -> int | None:
        keys = cls._question_dedup_keys(
            normalized["qtype"],
            normalized["content_en"],
            normalized["content_hi"],
            normalized["content_gu"],
            normalized["image_data"],
        )
        if not keys:
            return None
        if dedup_index is not None:
            for k in keys:
                found_id = dedup_index.get(k)
                if found_id is not None and (exclude_id is None or int(found_id) != int(exclude_id)):
                    return int(found_id)
            return None

        rows = conn.execute(
            "SELECT id, qtype, image_data, content_en, content_hi, content_gu FROM questions ORDER BY id ASC"
        ).fetchall()
        for r in rows:
            rid = int(r["id"])
            if exclude_id is not None and rid == int(exclude_id):
                continue
            existing_keys = cls._question_dedup_keys(
                r["qtype"],
                r.get("content_en"),
                r.get("content_hi"),
                r.get("content_gu"),
                r.get("image_data"),
            )
            if keys & existing_keys:
                return rid
        return None

    def _create_question(self, conn: DbConnection) -> None:
        user = self._require_user(conn)
        if not user:
            return
        body = self._read_json_body()
        normalized = validate_question_payload(body)
        class_lock = _effective_class_lock(user)
        if class_lock:
            normalized["grade"] = class_lock

        dup_id = self._find_duplicate_question_id(conn, normalized)
        if dup_id is not None:
            if user["role"] == "admin":
                dup_row = conn.execute("SELECT id, grade FROM questions WHERE id = ?", (dup_id,)).fetchone()
                if dup_row is not None:
                    merged_grade, added_classes, changed = merge_grades(dup_row.get("grade"), normalized["grade"])
                    if changed:
                        conn.execute(
                            "UPDATE questions SET grade = ?, updated_at = ? WHERE id = ?",
                            (merged_grade, utc_now_str(), dup_id),
                        )
                        conn.commit()
                        updated_row = self._fetch_question_by_id(conn, dup_id)
                        self._send_json(
                            HTTPStatus.OK,
                            {
                                "question": _serialize_question(updated_row),
                                "merged_classes": True,
                                "added_classes": added_classes,
                                "message": (
                                    f"Question #{dup_id} already existed. Added new class(es): "
                                    f"{', '.join(added_classes)} (now: {merged_grade})."
                                ),
                            },
                        )
                        return
            self._send_json(
                HTTPStatus.CONFLICT,
                {
                    "error": f"This question already exists (Question #{dup_id}). Duplicate questions are not stored.",
                    "duplicate_id": dup_id,
                },
            )
            return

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
            dup_id = self._find_duplicate_question_id(conn, normalized, exclude_id=question_id)
            if dup_id is not None:
                self._send_json(
                    HTTPStatus.CONFLICT,
                    {
                        "error": f"Another question (#{dup_id}) already exists with the same content. Duplicate questions are not stored.",
                        "duplicate_id": dup_id,
                    },
                )
                return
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

    _RENAME_ALLOWED_FIELDS = {
        "subject": 64,
        "exam_name": 80,
        "topic": 120,
        "state_name": 64,
        "grade": 255,
        "stream": 32,
    }

    def _admin_rename_field(self, conn: DbConnection) -> None:
        """Bulk find-and-replace metadata field values across questions (admin only)."""
        admin = self._require_admin(conn)
        if not admin:
            return
        body = self._read_json_body()
        field = str(body.get("field") or "").strip().lower()
        if field not in self._RENAME_ALLOWED_FIELDS:
            raise ValidationError(
                f"field must be one of: {', '.join(sorted(self._RENAME_ALLOWED_FIELDS))}."
            )
        max_len = self._RENAME_ALLOWED_FIELDS[field]

        raw_from = body.get("from_values")
        if raw_from is None and "from_value" in body:
            raw_from = [body.get("from_value")]
        if isinstance(raw_from, str):
            raw_from = [part.strip() for part in raw_from.split(",") if part.strip()]
        if not isinstance(raw_from, list) or not raw_from:
            raise ValidationError("Provide at least one existing value in 'from_values'.")

        from_values: list[str] = []
        match_keys: list[str] = []
        seen_keys: set[str] = set()
        for item in raw_from:
            cleaned = str(item or "").strip()
            if not cleaned:
                continue
            if len(cleaned) > max_len:
                raise ValidationError(f"Value '{cleaned[:30]}...' exceeds max length ({max_len}).")
            from_values.append(cleaned)
            candidates = [cleaned.lower()]
            if field == "subject":
                candidates.append(re.sub(r"[\s.]+", "_", cleaned.lower()).strip("_"))
                candidates.append(re.sub(r"[_]+", " ", cleaned.lower()).strip())
                candidates.append(re.sub(r"\s*-\s*", "-", cleaned.lower()))
            for c in candidates:
                if c and c not in seen_keys:
                    seen_keys.add(c)
                    match_keys.append(c)

        if not match_keys:
            raise ValidationError("Provide at least one non-empty value to replace.")

        to_value = str(body.get("to_value") or "").strip()
        if not to_value:
            raise ValidationError("to_value is required.")
        if len(to_value) > max_len:
            raise ValidationError(f"to_value exceeds maximum length ({max_len}).")
        if field == "subject":
            if "-" in to_value:
                to_value = re.sub(r"\s*-\s*", "-", re.sub(r"\s+", " ", to_value)).replace(" ", "_").strip("_-")
            else:
                to_value = re.sub(r"\s+", " ", to_value).strip()
            if not re.fullmatch(r"[A-Za-z0-9_ -]{2,64}", to_value):
                raise ValidationError(
                    "New subject must be 2-64 characters using letters, numbers, spaces, hyphens, or underscores."
                )

        preview_only = bool(body.get("preview_only"))
        placeholders = ",".join("?" for _ in match_keys)
        count_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM questions WHERE LOWER({field}) IN ({placeholders})",
            match_keys,
        ).fetchone()
        matching_count = int(count_row["cnt"]) if count_row else 0

        if preview_only:
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "field": field,
                    "from_values": from_values,
                    "to_value": to_value,
                    "matching_count": matching_count,
                    "updated_count": 0,
                },
            )
            return

        now = utc_now_str()
        conn.execute(
            f"UPDATE questions SET {field} = ?, updated_at = ? WHERE LOWER({field}) IN ({placeholders})",
            [to_value, now, *match_keys],
        )
        conn.commit()
        invalidate_read_cache()
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "field": field,
                "from_values": from_values,
                "to_value": to_value,
                "matching_count": matching_count,
                "updated_count": matching_count,
            },
        )

    def _require_admin_history_delete(self, conn: DbConnection) -> dict | None:
        user = self._require_user(conn)
        if user is None:
            return None
        if user["role"] != "admin":
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Only Admin can delete exam history."})
            return None
        return user

    def _admin_delete_mock_tests_bulk(self, conn: DbConnection) -> None:
        admin = self._require_admin_history_delete(conn)
        if not admin:
            return
        body = self._read_json_body()
        mode = str(body.get("mode") or "ids").strip().lower()

        if mode == "all":
            row = conn.execute("SELECT COUNT(*) AS cnt FROM mock_tests WHERE status = 'completed'").fetchone()
            deleted_count = int(row["cnt"] or 0) if row else 0
            conn.execute(
                "DELETE FROM mock_test_answers WHERE mock_test_id IN (SELECT id FROM mock_tests WHERE status = 'completed')"
            )
            conn.execute("DELETE FROM mock_tests WHERE status = 'completed'")
            conn.commit()
            self._send_json(HTTPStatus.OK, {"ok": True, "deleted_count": deleted_count})
            return

        if mode == "user":
            raw_uid = body.get("user_id")
            if not isinstance(raw_uid, int) or isinstance(raw_uid, bool):
                raise ValidationError("user_id must be an integer.")
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM mock_tests WHERE user_id = ? AND status = 'completed'",
                (raw_uid,),
            ).fetchone()
            deleted_count = int(row["cnt"] or 0) if row else 0
            conn.execute(
                "DELETE FROM mock_test_answers WHERE mock_test_id IN (SELECT id FROM mock_tests WHERE user_id = ? AND status = 'completed')",
                (raw_uid,),
            )
            conn.execute("DELETE FROM mock_tests WHERE user_id = ? AND status = 'completed'", (raw_uid,))
            conn.commit()
            self._send_json(HTTPStatus.OK, {"ok": True, "deleted_count": deleted_count})
            return

        if mode != "ids":
            raise ValidationError("mode must be 'ids', 'user', or 'all'.")

        raw_ids = body.get("mock_test_ids")
        if not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > 5000:
            raise ValidationError("mock_test_ids must be a non-empty list of up to 5000 IDs.")
        t_ids = []
        for tid in raw_ids:
            if not isinstance(tid, int) or isinstance(tid, bool):
                raise ValidationError("All mock_test_ids must be integers.")
            t_ids.append(tid)

        unique_ids = list(dict.fromkeys(t_ids))
        deleted_count = 0
        for idx in range(0, len(unique_ids), 400):
            chunk = unique_ids[idx : idx + 400]
            placeholders = ",".join("?" for _ in chunk)
            rows = conn.execute(
                f"SELECT id FROM mock_tests WHERE id IN ({placeholders})",
                chunk,
            ).fetchall()
            deleted_count += len(rows)
            if rows:
                conn.execute(f"DELETE FROM mock_test_answers WHERE mock_test_id IN ({placeholders})", chunk)
                conn.execute(f"DELETE FROM mock_tests WHERE id IN ({placeholders})", chunk)
        conn.commit()
        self._send_json(HTTPStatus.OK, {"ok": True, "deleted_count": deleted_count})

    def _admin_import_excel(self, conn: DbConnection) -> None:
        admin = self._require_admin(conn)
        if not admin:
            return
        self._import_excel_for_user(conn, admin, allow_admin_updates=True)

    def _user_import_excel(self, conn: DbConnection) -> None:
        user = self._require_user(conn)
        if not user:
            return
        forced_status = None if user["role"] == "admin" else "pending"
        self._import_excel_for_user(conn, user, allow_admin_updates=False, forced_status=forced_status)

    def _import_excel_for_user(
        self,
        conn: DbConnection,
        user: dict,
        *,
        allow_admin_updates: bool,
        forced_status: str | None = None,
    ) -> None:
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

        default_status = forced_status or str(body.get("default_status") or "pending").strip().lower()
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
        classes_merged = 0
        duplicates_skipped = 0
        errors = list(parse_errors)
        dedup_index = self._build_dedup_index(conn)
        seen_existing_ids: set[int] = set()
        class_lock = _effective_class_lock(user)

        for item in items:
            norm = item["normalized"]
            if class_lock:
                norm["grade"] = class_lock
            status = forced_status or item["status"]
            note = item["admin_note"] if user["role"] == "admin" else ""
            verified_by = user["id"] if status != "pending" and user["role"] == "admin" else None
            verified_at = now if status != "pending" and user["role"] == "admin" else None
            existing_id = item["existing_id"] if allow_admin_updates else None

            if existing_id is not None:
                if existing_id in seen_existing_ids:
                    duplicates_skipped += 1
                    errors.append(
                        f"Row {item['row_num']}: Duplicate id #{existing_id} repeated in the same Excel file. Not updated."
                    )
                    continue
                seen_existing_ids.add(existing_id)

            found = (
                conn.execute("SELECT * FROM questions WHERE id = ?", (existing_id,)).fetchone()
                if existing_id is not None
                else None
            )
            if found is not None:
                if self._question_row_matches_normalized(found, norm, status, note):
                    duplicates_skipped += 1
                    errors.append(
                        f"Row {item['row_num']}: Identical to existing Question #{existing_id} — duplicate skipped, no update performed."
                    )
                    continue
                dup_id = self._find_duplicate_question_id(conn, norm, exclude_id=existing_id, dedup_index=dedup_index)
                if dup_id is not None:
                    duplicates_skipped += 1
                    errors.append(
                        f"Row {item['row_num']}: Duplicate question — already exists (Question #{dup_id}). Not stored."
                    )
                    continue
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
                self._register_dedup_keys(
                    dedup_index,
                    existing_id,
                    norm["qtype"],
                    norm["content_en"],
                    norm["content_hi"],
                    norm["content_gu"],
                    norm["image_data"],
                    replace_existing=True,
                )
                updated += 1
            else:
                dup_id = self._find_duplicate_question_id(conn, norm, dedup_index=dedup_index)
                if dup_id is not None:
                    duplicates_skipped += 1
                    errors.append(
                        f"Row {item['row_num']}: Duplicate question — already exists (Question #{dup_id}). Not stored."
                    )
                    continue
                cur = conn.execute(
                    """
                    INSERT INTO questions (
                        author_id, qtype, exam_category, exam_name, state_name, grade, stream, subject, topic,
                        difficulty, marks, available_mediums, image_data, content_en, content_hi, content_gu,
                        status, admin_note, verified_by, verified_at, created_at, updated_at, sync_uuid
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user["id"],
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
                self._register_dedup_keys(
                    dedup_index,
                    int(cur.lastrowid),
                    norm["qtype"],
                    norm["content_en"],
                    norm["content_hi"],
                    norm["content_gu"],
                    norm["image_data"],
                )
                inserted += 1

        conn.commit()
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "inserted": inserted,
                "updated": updated,
                "classes_merged": classes_merged,
                "duplicates_skipped": duplicates_skipped,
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
        class_lock = _effective_class_lock(user)
        if class_lock:
            params["grade"] = class_lock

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
            ("difficulty", "q.difficulty"),
        ]:
            val = params[key]
            if val and val.lower() != "all":
                if key == "stream":
                    where.append("(q.stream = ? OR LOWER(q.stream) = 'all')")
                    sql_params.append(val)
                elif key == "grade":
                    g_sql, g_params = _grade_match_sql(col, val)
                    where.append(g_sql)
                    sql_params.extend(g_params)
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
                {"error": "No verified questions match the selected exam/board, state, class, stream, medium, subject, topic, or difficulty."},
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
                user_id, exam_category, exam_name, state_name, grade, stream, medium, subject, topic, difficulty,
                question_ids, total_questions, marks_per_question, negative_marks_per_wrong, total_marks,
                status, started_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'in_progress', ?)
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
                params["difficulty"],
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
                    "difficulty": params["difficulty"],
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
                    "user_id": test_row.get("user_id"),
                    "user_display_name": test_row.get("user_display_name"),
                    "user_username": test_row.get("user_username"),
                    "exam_category": test_row["exam_category"],
                    "exam_name": test_row["exam_name"],
                    "state_name": test_row.get("state_name") or "all",
                    "grade": test_row["grade"],
                    "stream": test_row.get("stream") or "all",
                    "medium": test_row["medium"],
                    "subject": test_row["subject"],
                    "topic": test_row["topic"],
                    "difficulty": test_row.get("difficulty") or "all",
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
            class_lock = _effective_class_lock(user)
            if class_lock:
                normalized["grade"] = class_lock
            dup_id = self._find_duplicate_question_id(conn, normalized, exclude_id=question_id)
            if dup_id is not None:
                self._send_json(
                    HTTPStatus.CONFLICT,
                    {
                        "error": f"Another question (#{dup_id}) already exists with the same content. Duplicate questions are not stored.",
                        "duplicate_id": dup_id,
                    },
                )
                return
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

        user_category, student_class = _extract_user_category_and_class(
            body,
            existing=existing,
            require_class_for_student=False,
            role=role,
        )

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
                    role = ?, user_category = ?, student_class = ?, is_active = ?, blocked_until = ?, block_reason = ?,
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
                    user_category,
                    student_class,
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

            mt_match = re.fullmatch(r"/api/(?:admin/)?mock-tests/(\d+)", parsed.path)
            if mt_match:
                admin = self._require_admin_history_delete(conn)
                if not admin:
                    return
                mock_test_id = int(mt_match.group(1))
                existing = conn.execute("SELECT id FROM mock_tests WHERE id = ?", (mock_test_id,)).fetchone()
                if existing is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Exam history record not found."})
                    return
                conn.execute("DELETE FROM mock_test_answers WHERE mock_test_id = ?", (mock_test_id,))
                conn.execute("DELETE FROM mock_tests WHERE id = ?", (mock_test_id,))
                conn.commit()
                self._send_json(HTTPStatus.OK, {"ok": True, "deleted_id": mock_test_id})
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
