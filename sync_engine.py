"""Two-way synchronization engine between local laptop DB and live svlexamsaathi website."""

from __future__ import annotations

import hashlib
import hmac
import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from auth import parse_utc_dt, utc_now_str
from config import AppConfig, get_config
from db import DbConnection, ensure_sync_uuids, get_connection, init_db


def _dt_str(val: Any) -> str:
    if val is None or val == "":
        return ""
    try:
        return parse_utc_dt(val).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(val).strip()


def _dt_cmp(val: Any) -> datetime:
    if val is None or val == "":
        return datetime(1970, 1, 1, tzinfo=timezone.utc)
    try:
        return parse_utc_dt(val)
    except Exception:
        return datetime(1970, 1, 1, tzinfo=timezone.utc)


def _json_text(val: Any) -> str | None:
    if val is None or val == "":
        return None
    if isinstance(val, str):
        # Canonicalize JSON formatting so hash is stable across MySQL/Postgres/SQLite
        try:
            return json.dumps(json.loads(val), ensure_ascii=False, sort_keys=True)
        except Exception:
            return val
    return json.dumps(val, ensure_ascii=False, sort_keys=True)


def _user_hash(u: dict) -> str:
    payload = {
        "username": u.get("username") or "",
        "display_name": u.get("display_name") or "",
        "first_name": u.get("first_name") or "",
        "surname": u.get("surname") or "",
        "mobile_number": u.get("mobile_number") or "",
        "email": u.get("email") or "",
        "city": u.get("city") or "",
        "district": u.get("district") or "",
        "state_name": u.get("state_name") or "",
        "role": u.get("role") or "student",
        "user_category": u.get("user_category") or "student",
        "student_class": u.get("student_class") or "",
        "is_active": int(bool(u.get("is_active", 1))),
        "blocked_until": _dt_str(u.get("blocked_until")),
        "block_reason": u.get("block_reason") or "",
        "preferred_medium": u.get("preferred_medium") or "en",
        "password_hash": u.get("password_hash") or "",
        "salt": u.get("salt") or "",
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _question_hash(q: dict) -> str:
    payload = {
        "author_sync_uuid": q.get("author_sync_uuid") or "",
        "author_username": q.get("author_username") or "",
        "qtype": q.get("qtype") or "objective",
        "exam_category": q.get("exam_category") or "competitive",
        "exam_name": q.get("exam_name") or "",
        "state_name": q.get("state_name") or "All",
        "grade": q.get("grade") or "All",
        "stream": q.get("stream") or "All",
        "subject": q.get("subject") or "gk",
        "topic": q.get("topic") or "",
        "difficulty": q.get("difficulty") or "medium",
        "marks": int(q.get("marks") or 1),
        "available_mediums": q.get("available_mediums") or "en,hi,gu",
        "image_data": q.get("image_data") or "",
        "content_en": _json_text(q.get("content_en")),
        "content_hi": _json_text(q.get("content_hi")),
        "content_gu": _json_text(q.get("content_gu")),
        "status": q.get("status") or "pending",
        "admin_note": q.get("admin_note") or "",
        "verified_by_sync_uuid": q.get("verified_by_sync_uuid") or "",
        "verified_at": _dt_str(q.get("verified_at")),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def record_tombstone(
    conn: DbConnection,
    entity_type: str,
    sync_uuid: str | None,
    deleted_at: str | None = None,
    existing_updated_at: Any = None,
) -> None:
    """Persist a deletion tombstone for sync replication, ensuring deleted_at >= existing_updated_at."""
    if not sync_uuid:
        return
    del_dt = _dt_cmp(deleted_at or utc_now_str())
    if existing_updated_at:
        ex_dt = _dt_cmp(existing_updated_at)
        if ex_dt > del_dt:
            del_dt = ex_dt
    ts = del_dt.strftime("%Y-%m-%d %H:%M:%S")
    existing = conn.execute(
        "SELECT id FROM sync_tombstones WHERE entity_type = ? AND sync_uuid = ?",
        (entity_type, sync_uuid),
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE sync_tombstones SET deleted_at = ? WHERE id = ?",
            (ts, existing["id"]),
        )
    else:
        conn.execute(
            "INSERT INTO sync_tombstones (entity_type, sync_uuid, deleted_at) VALUES (?, ?, ?)",
            (entity_type, sync_uuid, ts),
        )


def _fetch_all_users_for_sync(conn: DbConnection, since: str = "") -> list[dict]:
    if since:
        rows = conn.execute(
            """
            SELECT id, username, display_name, first_name, surname, mobile_number, email,
                   city, district, state_name, role, user_category, student_class, is_active, blocked_until, block_reason,
                   preferred_medium, password_hash, salt, created_at, updated_at, sync_uuid
            FROM users
            WHERE updated_at >= ? OR created_at >= ?
            ORDER BY id ASC
            """,
            (since, since),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT id, username, display_name, first_name, surname, mobile_number, email,
                   city, district, state_name, role, user_category, student_class, is_active, blocked_until, block_reason,
                   preferred_medium, password_hash, salt, created_at, updated_at, sync_uuid
            FROM users
            ORDER BY id ASC
            """
        ).fetchall()

    out = []
    for r in rows:
        out.append(
            {
                "id": int(r["id"]),
                "sync_uuid": r["sync_uuid"],
                "username": r["username"],
                "display_name": r["display_name"],
                "first_name": r.get("first_name") or "",
                "surname": r.get("surname") or "",
                "mobile_number": r.get("mobile_number"),
                "email": r.get("email"),
                "city": r.get("city") or "",
                "district": r.get("district") or "",
                "state_name": r.get("state_name") or "",
                "role": r["role"],
                "user_category": r.get("user_category") or "student",
                "student_class": r.get("student_class") or "",
                "is_active": bool(r.get("is_active", 1)),
                "blocked_until": _dt_str(r.get("blocked_until")) or None,
                "block_reason": r.get("block_reason") or "",
                "preferred_medium": r.get("preferred_medium") or "en",
                "password_hash": r["password_hash"],
                "salt": r["salt"],
                "created_at": _dt_str(r.get("created_at")),
                "updated_at": _dt_str(r.get("updated_at") or r.get("created_at")),
            }
        )
    return out


def _fetch_all_questions_for_sync(conn: DbConnection, since: str = "") -> list[dict]:
    base_sql = """
        SELECT q.*, u.username AS author_username, u.sync_uuid AS author_sync_uuid,
               v.username AS verified_by_username, v.sync_uuid AS verified_by_sync_uuid
        FROM questions q
        JOIN users u ON u.id = q.author_id
        LEFT JOIN users v ON v.id = q.verified_by
    """
    if since:
        rows = conn.execute(
            base_sql + " WHERE q.updated_at >= ? OR q.created_at >= ? ORDER BY q.id ASC",
            (since, since),
        ).fetchall()
    else:
        rows = conn.execute(base_sql + " ORDER BY q.id ASC").fetchall()

    out = []
    for r in rows:
        out.append(
            {
                "id": int(r["id"]),
                "sync_uuid": r["sync_uuid"],
                "author_sync_uuid": r.get("author_sync_uuid"),
                "author_username": r.get("author_username"),
                "qtype": r["qtype"],
                "exam_category": r["exam_category"],
                "exam_name": r["exam_name"],
                "state_name": r.get("state_name") or "All",
                "grade": r.get("grade") or "All",
                "stream": r.get("stream") or "All",
                "subject": r["subject"],
                "topic": r["topic"],
                "difficulty": r["difficulty"],
                "marks": int(r.get("marks") or 1),
                "available_mediums": r.get("available_mediums") or "en,hi,gu",
                "image_data": r.get("image_data"),
                "content_en": _json_text(r.get("content_en")),
                "content_hi": _json_text(r.get("content_hi")),
                "content_gu": _json_text(r.get("content_gu")),
                "status": r["status"],
                "admin_note": r.get("admin_note") or "",
                "verified_by_sync_uuid": r.get("verified_by_sync_uuid"),
                "verified_by_username": r.get("verified_by_username"),
                "verified_at": _dt_str(r.get("verified_at")) or None,
                "created_at": _dt_str(r.get("created_at")),
                "updated_at": _dt_str(r.get("updated_at") or r.get("created_at")),
            }
        )
    return out


def export_sync_bundle(conn: DbConnection, since: str = "") -> dict:
    """Return all users, questions, and tombstones updated at or after `since`."""
    ensure_sync_uuids(conn)
    clean_since = _dt_str(since) if since else ""
    users = _fetch_all_users_for_sync(conn, clean_since)
    questions = _fetch_all_questions_for_sync(conn, clean_since)
    if clean_since:
        t_rows = conn.execute(
            "SELECT entity_type, sync_uuid, deleted_at FROM sync_tombstones WHERE deleted_at >= ? ORDER BY id ASC",
            (clean_since,),
        ).fetchall()
    else:
        t_rows = conn.execute(
            "SELECT entity_type, sync_uuid, deleted_at FROM sync_tombstones ORDER BY id ASC"
        ).fetchall()
    tombstones = [
        {
            "entity_type": r["entity_type"],
            "sync_uuid": r["sync_uuid"],
            "deleted_at": _dt_str(r["deleted_at"]),
        }
        for r in t_rows
    ]
    return {
        "ok": True,
        "server_time": utc_now_str(),
        "users": users,
        "questions": questions,
        "tombstones": tombstones,
    }


def _default_admin_id(conn: DbConnection) -> int:
    row = conn.execute("SELECT id FROM users WHERE role = 'admin' ORDER BY id ASC LIMIT 1").fetchone()
    if row:
        return int(row["id"])
    row = conn.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1").fetchone()
    if row:
        return int(row["id"])
    raise RuntimeError("No users exist in database to own synced questions.")


def _resolve_user_id(conn: DbConnection, sync_uuid: str | None, username: str | None, fallback_id: int | None = None) -> int | None:
    if sync_uuid:
        row = conn.execute("SELECT id FROM users WHERE sync_uuid = ?", (sync_uuid,)).fetchone()
        if row:
            return int(row["id"])
    if username:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (username.strip().lower(),)).fetchone()
        if row:
            return int(row["id"])
    return fallback_id


def apply_sync_bundle(conn: DbConnection, bundle: dict) -> dict:
    """Merge incoming users, questions, and tombstones into `conn` using UTC last-write-wins."""
    ensure_sync_uuids(conn)
    now = utc_now_str()

    users_in = bundle.get("users") or []
    questions_in = bundle.get("questions") or []
    tombstones_in = bundle.get("tombstones") or []

    tombstone_map: dict[tuple[str, str], datetime] = {}
    t_rows = conn.execute("SELECT entity_type, sync_uuid, deleted_at FROM sync_tombstones").fetchall()
    for tr in t_rows:
        tombstone_map[(tr["entity_type"], tr["sync_uuid"])] = _dt_cmp(tr["deleted_at"])

    for t in tombstones_in:
        etype = (t.get("entity_type") or "").strip().lower()
        su = (t.get("sync_uuid") or "").strip()
        del_at = _dt_str(t.get("deleted_at")) or now
        if etype in {"user", "question"} and su:
            prev = tombstone_map.get((etype, su))
            if prev is None or _dt_cmp(del_at) > prev:
                tombstone_map[(etype, su)] = _dt_cmp(del_at)
                record_tombstone(conn, etype, su, del_at)

    users_upserted = 0
    for u in users_in:
        su = (u.get("sync_uuid") or "").strip() or str(uuid.uuid4())
        username = (u.get("username") or "").strip().lower()
        if not username:
            continue
        inc_updated = _dt_str(u.get("updated_at") or u.get("created_at")) or now
        tomb_dt = tombstone_map.get(("user", su))
        if tomb_dt is not None and tomb_dt >= _dt_cmp(inc_updated):
            continue

        existing = conn.execute("SELECT * FROM users WHERE sync_uuid = ?", (su,)).fetchone()
        if existing is None:
            existing = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if existing is None and u.get("email"):
            existing = conn.execute("SELECT * FROM users WHERE email = ?", (u["email"],)).fetchone()
        if existing is None and u.get("mobile_number"):
            existing = conn.execute("SELECT * FROM users WHERE mobile_number = ?", (u["mobile_number"],)).fetchone()

        if existing is not None:
            ex_updated = _dt_cmp(existing.get("updated_at") or existing.get("created_at"))
            # Adopt canonical sync_uuid on username match if local was auto-seeded without matching UUID
            if existing.get("sync_uuid") != su and ex_updated <= _dt_cmp(inc_updated):
                pass
            elif _dt_cmp(inc_updated) <= ex_updated:
                # Even if local is newer, ensure sync_uuid converges if local username matched
                if not existing.get("sync_uuid"):
                    conn.execute("UPDATE users SET sync_uuid = ? WHERE id = ?", (su, existing["id"]))
                continue

            conn.execute(
                """
                UPDATE users
                SET username = ?, display_name = ?, first_name = ?, surname = ?,
                    mobile_number = ?, email = ?, city = ?, district = ?, state_name = ?,
                    role = ?, user_category = ?, student_class = ?, is_active = ?, blocked_until = ?, block_reason = ?,
                    preferred_medium = ?, password_hash = ?, salt = ?, updated_at = ?, sync_uuid = ?
                WHERE id = ?
                """,
                (
                    username,
                    u.get("display_name") or username,
                    u.get("first_name") or "",
                    u.get("surname") or "",
                    u.get("mobile_number") or None,
                    u.get("email") or None,
                    u.get("city") or "",
                    u.get("district") or "",
                    u.get("state_name") or "",
                    u.get("role") or "student",
                    u.get("user_category") or "student",
                    u.get("student_class") or "",
                    1 if u.get("is_active", True) else 0,
                    _dt_str(u.get("blocked_until")) or None,
                    u.get("block_reason") or "",
                    u.get("preferred_medium") or "en",
                    u.get("password_hash") or existing["password_hash"],
                    u.get("salt") or existing["salt"],
                    inc_updated,
                    su,
                    existing["id"],
                ),
            )
            users_upserted += 1
        else:
            conn.execute(
                """
                INSERT INTO users (
                    username, display_name, first_name, surname,
                    mobile_number, email, city, district, state_name,
                    role, user_category, student_class, is_active, blocked_until, block_reason,
                    preferred_medium, password_hash, salt, created_at, updated_at, sync_uuid
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username,
                    u.get("display_name") or username,
                    u.get("first_name") or "",
                    u.get("surname") or "",
                    u.get("mobile_number") or None,
                    u.get("email") or None,
                    u.get("city") or "",
                    u.get("district") or "",
                    u.get("state_name") or "",
                    u.get("role") or "student",
                    u.get("user_category") or "student",
                    u.get("student_class") or "",
                    1 if u.get("is_active", True) else 0,
                    _dt_str(u.get("blocked_until")) or None,
                    u.get("block_reason") or "",
                    u.get("preferred_medium") or "en",
                    u.get("password_hash") or "",
                    u.get("salt") or "",
                    _dt_str(u.get("created_at")) or inc_updated,
                    inc_updated,
                    su,
                ),
            )
            users_upserted += 1

    fallback_admin = _default_admin_id(conn)
    questions_upserted = 0
    for q in questions_in:
        su = (q.get("sync_uuid") or "").strip()
        if not su:
            continue
        inc_updated = _dt_str(q.get("updated_at") or q.get("created_at")) or now
        tomb_dt = tombstone_map.get(("question", su))
        if tomb_dt is not None and tomb_dt >= _dt_cmp(inc_updated):
            continue

        author_id = _resolve_user_id(conn, q.get("author_sync_uuid"), q.get("author_username"), fallback_admin)
        verified_by = _resolve_user_id(conn, q.get("verified_by_sync_uuid"), q.get("verified_by_username"), None)
        c_en = _json_text(q.get("content_en"))
        c_hi = _json_text(q.get("content_hi"))
        c_gu = _json_text(q.get("content_gu"))

        existing = conn.execute("SELECT id, updated_at, created_at FROM questions WHERE sync_uuid = ?", (su,)).fetchone()
        if existing is not None:
            ex_updated = _dt_cmp(existing.get("updated_at") or existing.get("created_at"))
            if _dt_cmp(inc_updated) <= ex_updated:
                continue
            conn.execute(
                """
                UPDATE questions
                SET author_id = ?, qtype = ?, exam_category = ?, exam_name = ?, state_name = ?,
                    grade = ?, stream = ?, subject = ?, topic = ?, difficulty = ?, marks = ?,
                    available_mediums = ?, image_data = ?, content_en = ?, content_hi = ?, content_gu = ?,
                    status = ?, admin_note = ?, verified_by = ?, verified_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    author_id,
                    q.get("qtype") or "objective",
                    q.get("exam_category") or "competitive",
                    q.get("exam_name") or "General GK",
                    q.get("state_name") or "All",
                    q.get("grade") or "All",
                    q.get("stream") or "All",
                    q.get("subject") or "gk",
                    q.get("topic") or "General",
                    q.get("difficulty") or "medium",
                    int(q.get("marks") or 1),
                    q.get("available_mediums") or "en,hi,gu",
                    q.get("image_data"),
                    c_en,
                    c_hi,
                    c_gu,
                    q.get("status") or "pending",
                    q.get("admin_note") or "",
                    verified_by,
                    _dt_str(q.get("verified_at")) or None,
                    inc_updated,
                    existing["id"],
                ),
            )
            questions_upserted += 1
        else:
            conn.execute(
                """
                INSERT INTO questions (
                    author_id, qtype, exam_category, exam_name, state_name, grade, stream, subject, topic,
                    difficulty, marks, available_mediums, image_data, content_en, content_hi, content_gu,
                    status, admin_note, verified_by, verified_at, created_at, updated_at, sync_uuid
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    author_id,
                    q.get("qtype") or "objective",
                    q.get("exam_category") or "competitive",
                    q.get("exam_name") or "General GK",
                    q.get("state_name") or "All",
                    q.get("grade") or "All",
                    q.get("stream") or "All",
                    q.get("subject") or "gk",
                    q.get("topic") or "General",
                    q.get("difficulty") or "medium",
                    int(q.get("marks") or 1),
                    q.get("available_mediums") or "en,hi,gu",
                    q.get("image_data"),
                    c_en,
                    c_hi,
                    c_gu,
                    q.get("status") or "pending",
                    q.get("admin_note") or "",
                    verified_by,
                    _dt_str(q.get("verified_at")) or None,
                    _dt_str(q.get("created_at")) or inc_updated,
                    inc_updated,
                    su,
                ),
            )
            questions_upserted += 1

    deleted_count = 0
    for t in tombstones_in:
        etype = (t.get("entity_type") or "").strip().lower()
        su = (t.get("sync_uuid") or "").strip()
        del_dt = _dt_cmp(t.get("deleted_at"))
        if not su:
            continue
        if etype == "question":
            row = conn.execute("SELECT id, updated_at, created_at FROM questions WHERE sync_uuid = ?", (su,)).fetchone()
            if row and del_dt >= _dt_cmp(row.get("updated_at") or row.get("created_at")):
                conn.execute("DELETE FROM questions WHERE id = ?", (row["id"],))
                deleted_count += 1
        elif etype == "user":
            row = conn.execute("SELECT id, username, updated_at, created_at FROM users WHERE sync_uuid = ?", (su,)).fetchone()
            if row and row["username"] != "admin" and del_dt >= _dt_cmp(row.get("updated_at") or row.get("created_at")):
                conn.execute("DELETE FROM users WHERE id = ?", (row["id"],))
                deleted_count += 1

    conn.commit()
    return {
        "ok": True,
        "users_upserted": users_upserted,
        "questions_upserted": questions_upserted,
        "deleted": deleted_count,
        "server_time": utc_now_str(),
    }


def _get_meta(conn: DbConnection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT meta_value FROM app_meta WHERE meta_key = ?", (key,)).fetchone()
    return str(row["meta_value"]) if row else default


def _set_meta(conn: DbConnection, key: str, val: str) -> None:
    existing = conn.execute("SELECT meta_key FROM app_meta WHERE meta_key = ?", (key,)).fetchone()
    if existing:
        conn.execute("UPDATE app_meta SET meta_value = ? WHERE meta_key = ?", (val, key))
    else:
        conn.execute("INSERT INTO app_meta (meta_key, meta_value) VALUES (?, ?)", (key, val))


def _load_local_state_map(conn: DbConnection) -> dict[tuple[str, str], dict]:
    rows = conn.execute("SELECT entity_type, sync_uuid, local_id, content_hash, synced_updated_at FROM sync_local_state").fetchall()
    return {(r["entity_type"], r["sync_uuid"]): dict(r) for r in rows}


def _upsert_local_state(
    conn: DbConnection,
    entity_type: str,
    sync_uuid: str,
    local_id: int,
    content_hash: str,
    synced_updated_at: str,
) -> None:
    existing = conn.execute(
        "SELECT sync_uuid FROM sync_local_state WHERE entity_type = ? AND sync_uuid = ?",
        (entity_type, sync_uuid),
    ).fetchone()
    if existing:
        conn.execute(
            """
            UPDATE sync_local_state
            SET local_id = ?, content_hash = ?, synced_updated_at = ?
            WHERE entity_type = ? AND sync_uuid = ?
            """,
            (local_id, content_hash, synced_updated_at, entity_type, sync_uuid),
        )
    else:
        conn.execute(
            """
            INSERT INTO sync_local_state (entity_type, sync_uuid, local_id, content_hash, synced_updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (entity_type, sync_uuid, local_id, content_hash, synced_updated_at),
        )


def _delete_local_state(conn: DbConnection, entity_type: str, sync_uuid: str) -> None:
    conn.execute(
        "DELETE FROM sync_local_state WHERE entity_type = ? AND sync_uuid = ?",
        (entity_type, sync_uuid),
    )


def _refresh_local_state_for_pulled(
    conn: DbConnection,
    user_snapshots: dict[str, tuple[int, str, str]] | None = None,
    question_snapshots: dict[str, tuple[int, str, str]] | None = None,
    pulled_user_uuids: set[str] | None = None,
    pulled_question_uuids: set[str] | None = None,
) -> None:
    """Update sync_local_state hashes only for rows seen in Step 1 or pulled in Step 2.

    Prevents a race condition where rows inserted directly into the local DB while an
    HTTP pull/push is in flight get marked as synced without ever being pushed.
    """
    if user_snapshots is None and pulled_user_uuids is None:
        users = _fetch_all_users_for_sync(conn)
        for u in users:
            _upsert_local_state(conn, "user", u["sync_uuid"], u["id"], _user_hash(u), u["updated_at"])
    else:
        for su, (uid, h, upd) in (user_snapshots or {}).items():
            if not (pulled_user_uuids and su in pulled_user_uuids):
                _upsert_local_state(conn, "user", su, uid, h, upd)
        if pulled_user_uuids:
            for u in _fetch_all_users_for_sync(conn):
                if u["sync_uuid"] in pulled_user_uuids:
                    _upsert_local_state(conn, "user", u["sync_uuid"], u["id"], _user_hash(u), u["updated_at"])

    if question_snapshots is None and pulled_question_uuids is None:
        questions = _fetch_all_questions_for_sync(conn)
        for q in questions:
            _upsert_local_state(conn, "question", q["sync_uuid"], q["id"], _question_hash(q), q["updated_at"])
    else:
        for su, (qid, h, upd) in (question_snapshots or {}).items():
            if not (pulled_question_uuids and su in pulled_question_uuids):
                _upsert_local_state(conn, "question", su, qid, h, upd)
        if pulled_question_uuids:
            for q in _fetch_all_questions_for_sync(conn):
                if q["sync_uuid"] in pulled_question_uuids:
                    _upsert_local_state(conn, "question", q["sync_uuid"], q["id"], _question_hash(q), q["updated_at"])


def _http_sync_request(
    url: str,
    method: str = "GET",
    body: dict | None = None,
    sync_secret: str = "",
    bearer_token: str = "",
    timeout: int = 60,
) -> dict:
    headers = {"Accept": "application/json"}
    if sync_secret:
        headers["X-Sync-Key"] = sync_secret
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace").strip()
        except Exception:
            pass
        finally:
            try:
                exc.close()
            except Exception:
                pass
        raise RuntimeError(f"Sync HTTP {exc.code} from {url}: {detail[:240] or exc.reason}") from exc


def authenticate_remote(remote_url: str, username: str, password: str) -> str:
    res = _http_sync_request(
        f"{remote_url.rstrip('/')}/api/auth/login",
        method="POST",
        body={"username": username, "password": password},
    )
    token = res.get("token") or ""
    if not token:
        raise RuntimeError("Remote login succeeded but did not return an auth token.")
    return token


def sync_once(
    cfg: AppConfig | None = None,
    remote_url: str = "",
    sync_secret: str = "",
    bearer_token: str = "",
    full_resync: bool = False,
) -> dict:
    """Run one complete two-way sync cycle: pull website -> laptop, then push laptop -> website."""
    cfg = cfg or get_config()
    target_url = (remote_url or cfg.sync_remote_url).strip().rstrip("/")
    secret = (sync_secret or cfg.sync_secret).strip()
    if not target_url:
        raise ValueError("SYNC_REMOTE_URL is required for two-way sync.")

    init_db(cfg)
    conn = get_connection(cfg)
    try:
        ensure_sync_uuids(conn)
        last_pull = "" if full_resync else _get_meta(conn, "sync_last_pull_at", "")
        state_map = _load_local_state_map(conn)

        # 1. Detect local changes/additions/direct-SQL edits BEFORE pulling so local edits aren't missed
        now = utc_now_str()
        local_users = _fetch_all_users_for_sync(conn)
        local_questions = _fetch_all_questions_for_sync(conn)

        dirty_users: list[dict] = []
        seen_user_uuids: set[str] = set()
        seen_user_snapshots: dict[str, tuple[int, str, str]] = {}
        for u in local_users:
            su = u["sync_uuid"]
            seen_user_uuids.add(su)
            h = _user_hash(u)
            prev = state_map.get(("user", su))
            if full_resync or prev is None or prev["content_hash"] != h:
                if prev is not None and prev["content_hash"] != h and _dt_cmp(u["updated_at"]) <= _dt_cmp(prev["synced_updated_at"]):
                    # Row was edited directly in DB without bumping updated_at (or within same second)
                    bumped_dt = max(_dt_cmp(now), _dt_cmp(prev["synced_updated_at"]) + timedelta(seconds=1))
                    bumped = bumped_dt.strftime("%Y-%m-%d %H:%M:%S")
                    u["updated_at"] = bumped
                    conn.execute("UPDATE users SET updated_at = ? WHERE id = ?", (bumped, u["id"]))
                dirty_users.append(u)
            seen_user_snapshots[su] = (u["id"], h, u["updated_at"])

        dirty_questions: list[dict] = []
        seen_q_uuids: set[str] = set()
        seen_q_snapshots: dict[str, tuple[int, str, str]] = {}
        for q in local_questions:
            su = q["sync_uuid"]
            seen_q_uuids.add(su)
            h = _question_hash(q)
            prev = state_map.get(("question", su))
            if full_resync or prev is None or prev["content_hash"] != h:
                if prev is not None and prev["content_hash"] != h and _dt_cmp(q["updated_at"]) <= _dt_cmp(prev["synced_updated_at"]):
                    bumped_dt = max(_dt_cmp(now), _dt_cmp(prev["synced_updated_at"]) + timedelta(seconds=1))
                    bumped = bumped_dt.strftime("%Y-%m-%d %H:%M:%S")
                    q["updated_at"] = bumped
                    conn.execute("UPDATE questions SET updated_at = ? WHERE id = ?", (bumped, q["id"]))
                dirty_questions.append(q)
            seen_q_snapshots[su] = (q["id"], h, q["updated_at"])

        # Detect rows deleted directly in local SQL (present in sync_local_state but missing now)
        local_tombstones: list[dict] = []
        for (etype, su), prev in list(state_map.items()):
            if etype in {"user", "question"} and (
                (etype == "user" and su not in seen_user_uuids)
                or (etype == "question" and su not in seen_q_uuids)
            ):
                del_ts = max(_dt_cmp(now), _dt_cmp(prev.get("synced_updated_at"))).strftime("%Y-%m-%d %H:%M:%S")
                record_tombstone(conn, etype, su, del_ts)
                local_tombstones.append({"entity_type": etype, "sync_uuid": su, "deleted_at": del_ts})
                _delete_local_state(conn, etype, su)

        # Include any tombstones recorded via local API since last push
        last_push = "" if full_resync else _get_meta(conn, "sync_last_push_at", "")
        if last_push:
            t_rows = conn.execute(
                "SELECT entity_type, sync_uuid, deleted_at FROM sync_tombstones WHERE deleted_at >= ?",
                (last_push,),
            ).fetchall()
        else:
            t_rows = conn.execute("SELECT entity_type, sync_uuid, deleted_at FROM sync_tombstones").fetchall()
        tomb_seen = {(t["entity_type"], t["sync_uuid"]) for t in local_tombstones}
        for tr in t_rows:
            k = (tr["entity_type"], tr["sync_uuid"])
            if k not in tomb_seen:
                tomb_seen.add(k)
                local_tombstones.append(
                    {"entity_type": tr["entity_type"], "sync_uuid": tr["sync_uuid"], "deleted_at": _dt_str(tr["deleted_at"])}
                )
        conn.commit()

        # 2. Pull remote changes from website -> store in laptop DB
        pull_url = f"{target_url}/api/sync/export"
        if last_pull:
            pull_url += f"?since={urllib.parse.quote(last_pull)}"
        remote_bundle = _http_sync_request(pull_url, method="GET", sync_secret=secret, bearer_token=bearer_token)
        pull_res = apply_sync_bundle(conn, remote_bundle)
        new_pull_cursor = remote_bundle.get("server_time") or utc_now_str()
        _set_meta(conn, "sync_last_pull_at", new_pull_cursor)

        # 3. Push local new/edited/deleted rows -> reflect on website DB (batched)
        push_res = {"users_upserted": 0, "questions_upserted": 0, "deleted": 0}
        if dirty_users or dirty_questions or local_tombstones:
            batch_size = 100
            last_server_time = utc_now_str()
            # Push users + tombstones first, then questions in batches
            if dirty_users or local_tombstones:
                res_u = _http_sync_request(
                    f"{target_url}/api/sync/import",
                    method="POST",
                    body={"users": dirty_users, "questions": [], "tombstones": local_tombstones},
                    sync_secret=secret,
                    bearer_token=bearer_token,
                )
                push_res["users_upserted"] += int(res_u.get("users_upserted", 0))
                push_res["deleted"] += int(res_u.get("deleted", 0))
                last_server_time = res_u.get("server_time") or last_server_time

            for idx in range(0, len(dirty_questions), batch_size):
                chunk = dirty_questions[idx : idx + batch_size]
                res_q = _http_sync_request(
                    f"{target_url}/api/sync/import",
                    method="POST",
                    body={"users": [], "questions": chunk, "tombstones": []},
                    sync_secret=secret,
                    bearer_token=bearer_token,
                )
                push_res["questions_upserted"] += int(res_q.get("questions_upserted", 0))
                last_server_time = res_q.get("server_time") or last_server_time

            _set_meta(conn, "sync_last_push_at", last_server_time)

        # 4. Refresh sync_local_state hashes only for rows seen in Step 1 or pulled in Step 2
        pulled_user_uuids = {u.get("sync_uuid") for u in (remote_bundle.get("users") or []) if u.get("sync_uuid")}
        pulled_q_uuids = {q.get("sync_uuid") for q in (remote_bundle.get("questions") or []) if q.get("sync_uuid")}
        dirty_user_uuids = {u["sync_uuid"] for u in dirty_users}
        dirty_q_uuids = {q["sync_uuid"] for q in dirty_questions}
        _refresh_local_state_for_pulled(
            conn,
            user_snapshots=seen_user_snapshots,
            question_snapshots=seen_q_snapshots,
            pulled_user_uuids=pulled_user_uuids - dirty_user_uuids,
            pulled_question_uuids=pulled_q_uuids - dirty_q_uuids,
        )
        # Clean up any stale sync_local_state entries deleted by remote pull
        cur_u = {r["sync_uuid"] for r in conn.execute("SELECT sync_uuid FROM users").fetchall()}
        cur_q = {r["sync_uuid"] for r in conn.execute("SELECT sync_uuid FROM questions").fetchall()}
        for (etype, su) in list(_load_local_state_map(conn).keys()):
            if (etype == "user" and su not in cur_u) or (etype == "question" and su not in cur_q):
                _delete_local_state(conn, etype, su)

        _set_meta(conn, "sync_last_success_at", utc_now_str())
        conn.commit()
        return {
            "ok": True,
            "pulled_users": pull_res["users_upserted"],
            "pulled_questions": pull_res["questions_upserted"],
            "pulled_deleted": pull_res["deleted"],
            "pushed_users": push_res.get("users_upserted", 0),
            "pushed_questions": push_res.get("questions_upserted", 0),
            "pushed_deleted": push_res.get("deleted", 0),
        }
    finally:
        conn.close()


def verify_sync_secret(provided: str, expected: str) -> bool:
    return bool(expected) and bool(provided) and hmac.compare_digest(provided.strip(), expected.strip())
