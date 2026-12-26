"""Database abstraction for svlexamsaathi supporting MySQL, PostgreSQL, and SQLite."""

import json
import os
import queue
import re
import sqlite3
import threading
import uuid
from pathlib import Path

from auth import hash_password, utc_now_str
from config import AppConfig, get_config
from seed_data import get_seed_users

try:
    import mysql.connector
    from mysql.connector import Error as MySQLError
except ImportError:  # pragma: no cover
    mysql = None
    MySQLError = Exception

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover
    psycopg = None
    dict_row = None

_PG_ID_TABLES = {"users", "otp_codes", "questions", "attempts", "mock_tests", "mock_test_answers", "sync_tombstones"}
_PG_POOL_MAX_IDLE = 8
_pg_pools_lock = threading.Lock()
_pg_pools: dict[str, queue.LifoQueue] = {}


def _get_pg_pool(dsn: str) -> queue.LifoQueue:
    with _pg_pools_lock:
        pool = _pg_pools.get(dsn)
        if pool is None:
            pool = queue.LifoQueue(maxsize=_PG_POOL_MAX_IDLE)
            _pg_pools[dsn] = pool
        return pool


def _acquire_pg_connection(dsn: str):
    pool = _get_pg_pool(dsn)
    while True:
        try:
            raw_conn = pool.get_nowait()
        except queue.Empty:
            return psycopg.connect(dsn, row_factory=dict_row, connect_timeout=10)
        try:
            if getattr(raw_conn, "closed", False) or getattr(raw_conn, "broken", False):
                try:
                    raw_conn.close()
                except Exception:
                    pass
                continue
            raw_conn.rollback()
            return raw_conn
        except Exception:
            try:
                raw_conn.close()
            except Exception:
                pass


def _release_pg_connection(dsn: str, raw_conn) -> None:
    try:
        if getattr(raw_conn, "closed", False) or getattr(raw_conn, "broken", False):
            raw_conn.close()
            return
        raw_conn.rollback()
    except Exception:
        try:
            raw_conn.close()
        except Exception:
            pass
        return
    pool = _get_pg_pool(dsn)
    try:
        pool.put_nowait(raw_conn)
    except queue.Full:
        try:
            raw_conn.close()
        except Exception:
            pass


class DbCursor:
    """Thin cursor wrapper exposing consistent fetchone/fetchall/lastrowid across MySQL, PostgreSQL, and SQLite."""

    def __init__(self, raw_cursor, backend: str, lastrowid_override: int | None = None):
        self._cur = raw_cursor
        self._backend = backend
        self._lastrowid_override = lastrowid_override

    @property
    def lastrowid(self) -> int:
        if self._lastrowid_override is not None:
            return int(self._lastrowid_override)
        return int(getattr(self._cur, "lastrowid", 0) or 0)

    def fetchone(self):
        row = self._cur.fetchone()
        if row is None:
            return None
        return dict(row) if self._backend in {"sqlite", "postgres"} else row

    def fetchall(self) -> list[dict]:
        rows = self._cur.fetchall()
        if self._backend in {"sqlite", "postgres"}:
            return [dict(r) for r in rows]
        return list(rows)


class DbConnection:
    """Unified connection wrapper translating '?' placeholders to '%s' when running on MySQL or PostgreSQL."""

    def __init__(self, raw_conn, backend: str, pool_dsn: str | None = None):
        self.raw = raw_conn
        self.backend = backend
        self._pool_dsn = pool_dsn
        self._closed = False

    def execute(self, sql: str, params: tuple | list = ()) -> DbCursor:
        if self.backend == "mysql":
            cur = self.raw.cursor(dictionary=True, buffered=True)
            sql_mysql = sql.replace("?", "%s")
            cur.execute(sql_mysql, tuple(params))
            return DbCursor(cur, "mysql")
        if self.backend == "postgres":
            sql_pg = sql.replace("?", "%s")
            last_id: int | None = None
            match = re.match(r"^\s*INSERT\s+INTO\s+([a-zA-Z_][a-zA-Z0-9_]*)\b", sql_pg, re.IGNORECASE)
            if match and match.group(1).lower() in _PG_ID_TABLES and "RETURNING" not in sql_pg.upper():
                sql_pg = sql_pg.rstrip().rstrip(";") + " RETURNING id"
                cur = self.raw.execute(sql_pg, tuple(params))
                row = cur.fetchone()
                if row is not None:
                    last_id = int(row["id"])
                return DbCursor(cur, "postgres", lastrowid_override=last_id)
            cur = self.raw.execute(sql_pg, tuple(params))
            return DbCursor(cur, "postgres")
        cur = self.raw.execute(sql, tuple(params))
        return DbCursor(cur, "sqlite")

    def commit(self) -> None:
        self.raw.commit()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.backend == "postgres" and self._pool_dsn:
            _release_pg_connection(self._pool_dsn, self.raw)
            return
        self.raw.close()


def is_integrity_error(exc: Exception) -> bool:
    """Return True if the exception represents a unique/foreign-key constraint violation."""
    if isinstance(exc, sqlite3.IntegrityError):
        return True
    if mysql is not None and isinstance(exc, mysql.connector.IntegrityError):
        return True
    if psycopg is not None and isinstance(exc, psycopg.IntegrityError):
        return True
    return False


def get_connection(cfg: AppConfig | None = None) -> DbConnection:
    """Open a configured DbConnection to MySQL, PostgreSQL, or SQLite."""
    cfg = cfg or get_config()
    if cfg.db_backend == "sqlite":
        cfg.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(cfg.sqlite_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return DbConnection(conn, "sqlite")

    if cfg.db_backend in {"postgres", "postgresql"}:
        if psycopg is None:
            raise RuntimeError("psycopg is not installed. Run: pip install psycopg[binary]")
        if not cfg.postgres_url:
            raise RuntimeError("DATABASE_URL (or POSTGRES_URL) is required for PostgreSQL backend.")
        conn = _acquire_pg_connection(cfg.postgres_url)
        return DbConnection(conn, "postgres", pool_dsn=cfg.postgres_url)

    if mysql is None:
        raise RuntimeError("mysql-connector-python is not installed. Run: pip install mysql-connector-python")

    conn = mysql.connector.connect(
        host=cfg.mysql_host,
        port=cfg.mysql_port,
        user=cfg.mysql_user,
        password=cfg.mysql_password,
        database=cfg.mysql_database,
        charset="utf8mb4",
        use_unicode=True,
    )
    return DbConnection(conn, "mysql")


def _init_mysql_schema(cfg: AppConfig) -> None:
    if mysql is None:
        raise RuntimeError("mysql-connector-python is not installed.")
    try:
        bootstrap = mysql.connector.connect(
            host=cfg.mysql_host,
            port=cfg.mysql_port,
            user=cfg.mysql_user,
            password=cfg.mysql_password,
            database=cfg.mysql_database,
            charset="utf8mb4",
            use_unicode=True,
        )
        needs_create_db = False
    except MySQLError as exc:
        if getattr(exc, "errno", None) != 1049:
            raise
        bootstrap = mysql.connector.connect(
            host=cfg.mysql_host,
            port=cfg.mysql_port,
            user=cfg.mysql_user,
            password=cfg.mysql_password,
            charset="utf8mb4",
            use_unicode=True,
        )
        needs_create_db = True

    try:
        cur = bootstrap.cursor()
        if needs_create_db:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{cfg.mysql_database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            cur.execute(f"USE `{cfg.mysql_database}`")
        statements = [
            """
            CREATE TABLE IF NOT EXISTS users (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                username VARCHAR(32) NOT NULL,
                display_name VARCHAR(80) NOT NULL,
                first_name VARCHAR(60) NOT NULL DEFAULT '',
                surname VARCHAR(60) NOT NULL DEFAULT '',
                mobile_number VARCHAR(20) NULL,
                email VARCHAR(160) NULL,
                city VARCHAR(80) NOT NULL DEFAULT '',
                district VARCHAR(80) NOT NULL DEFAULT '',
                state_name VARCHAR(80) NOT NULL DEFAULT '',
                role ENUM('student', 'admin') NOT NULL DEFAULT 'student',
                user_category ENUM('student', 'teacher') NOT NULL DEFAULT 'student',
                student_class VARCHAR(40) NOT NULL DEFAULT '',
                is_active TINYINT(1) NOT NULL DEFAULT 1,
                blocked_until DATETIME NULL,
                block_reason VARCHAR(255) NOT NULL DEFAULT '',
                preferred_medium ENUM('en', 'hi', 'gu') NOT NULL DEFAULT 'en',
                password_hash VARCHAR(128) NOT NULL,
                salt VARCHAR(64) NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NULL,
                sync_uuid VARCHAR(36) NULL,
                PRIMARY KEY (id),
                UNIQUE KEY uq_users_username (username),
                UNIQUE KEY uq_users_mobile (mobile_number),
                UNIQUE KEY uq_users_email (email),
                UNIQUE KEY uq_users_sync_uuid (sync_uuid)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            """
            CREATE TABLE IF NOT EXISTS otp_codes (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                mobile_number VARCHAR(160) NOT NULL,
                purpose ENUM('register', 'reset_password') NOT NULL,
                otp_code VARCHAR(10) NOT NULL,
                verified TINYINT(1) NOT NULL DEFAULT 0,
                expires_at DATETIME NOT NULL,
                created_at DATETIME NOT NULL,
                PRIMARY KEY (id),
                KEY idx_otp_lookup (mobile_number, purpose, created_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token VARCHAR(128) NOT NULL,
                user_id BIGINT UNSIGNED NOT NULL,
                created_at DATETIME NOT NULL,
                expires_at DATETIME NOT NULL,
                PRIMARY KEY (token),
                KEY idx_sessions_user (user_id),
                CONSTRAINT fk_sessions_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            """
            CREATE TABLE IF NOT EXISTS questions (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                author_id BIGINT UNSIGNED NOT NULL,
                qtype ENUM('objective', 'true_false', 'one_word', 'matching', 'fill_blank') NOT NULL DEFAULT 'objective',
                exam_category ENUM('competitive', 'school_exam') NOT NULL DEFAULT 'competitive',
                exam_name VARCHAR(80) NOT NULL,
                state_name VARCHAR(64) NOT NULL DEFAULT 'All',
                grade VARCHAR(255) NOT NULL DEFAULT 'All',
                stream VARCHAR(32) NOT NULL DEFAULT 'All',
                subject VARCHAR(64) NOT NULL,
                topic VARCHAR(120) NOT NULL,
                difficulty ENUM('easy', 'medium', 'hard') NOT NULL DEFAULT 'medium',
                marks INT UNSIGNED NOT NULL DEFAULT 1,
                available_mediums VARCHAR(24) NOT NULL DEFAULT 'en,hi,gu',
                image_data MEDIUMTEXT NULL,
                content_en JSON NULL,
                content_hi JSON NULL,
                content_gu JSON NULL,
                status ENUM('pending', 'verified', 'rejected') NOT NULL DEFAULT 'pending',
                admin_note VARCHAR(500) NOT NULL DEFAULT '',
                verified_by BIGINT UNSIGNED NULL,
                verified_at DATETIME NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                sync_uuid VARCHAR(36) NULL,
                PRIMARY KEY (id),
                KEY idx_questions_status (status),
                KEY idx_questions_author (author_id),
                KEY idx_questions_mock_filter (status, exam_category, exam_name, state_name, grade, stream, subject),
                UNIQUE KEY uq_questions_sync_uuid (sync_uuid),
                CONSTRAINT fk_questions_author FOREIGN KEY (author_id) REFERENCES users (id) ON DELETE CASCADE,
                CONSTRAINT fk_questions_verifier FOREIGN KEY (verified_by) REFERENCES users (id) ON DELETE SET NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            """
            CREATE TABLE IF NOT EXISTS attempts (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                user_id BIGINT UNSIGNED NOT NULL,
                question_id BIGINT UNSIGNED NOT NULL,
                is_correct TINYINT(1) NOT NULL,
                created_at DATETIME NOT NULL,
                PRIMARY KEY (id),
                KEY idx_attempts_user (user_id),
                CONSTRAINT fk_attempts_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                CONSTRAINT fk_attempts_question FOREIGN KEY (question_id) REFERENCES questions (id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            """
            CREATE TABLE IF NOT EXISTS mock_tests (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                user_id BIGINT UNSIGNED NULL,
                exam_category VARCHAR(32) NOT NULL DEFAULT 'all',
                exam_name VARCHAR(80) NOT NULL DEFAULT 'All',
                state_name VARCHAR(64) NOT NULL DEFAULT 'all',
                grade VARCHAR(255) NOT NULL DEFAULT 'All',
                stream VARCHAR(32) NOT NULL DEFAULT 'all',
                medium VARCHAR(16) NOT NULL DEFAULT 'en',
                subject VARCHAR(64) NOT NULL DEFAULT 'all',
                topic VARCHAR(120) NOT NULL DEFAULT 'All',
                difficulty VARCHAR(16) NOT NULL DEFAULT 'all',
                question_ids JSON NOT NULL,
                total_questions INT UNSIGNED NOT NULL,
                marks_per_question INT UNSIGNED NOT NULL DEFAULT 1,
                negative_marks_per_wrong INT UNSIGNED NOT NULL DEFAULT 0,
                total_marks INT UNSIGNED NOT NULL,
                score INT NULL,
                correct_count INT UNSIGNED NULL,
                wrong_count INT UNSIGNED NULL,
                unanswered_count INT UNSIGNED NULL,
                time_taken_sec INT UNSIGNED NULL,
                status ENUM('in_progress', 'completed') NOT NULL DEFAULT 'in_progress',
                started_at DATETIME NOT NULL,
                completed_at DATETIME NULL,
                PRIMARY KEY (id),
                KEY idx_mock_tests_user (user_id),
                CONSTRAINT fk_mock_tests_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            """
            CREATE TABLE IF NOT EXISTS mock_test_answers (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                mock_test_id BIGINT UNSIGNED NOT NULL,
                question_id BIGINT UNSIGNED NOT NULL,
                user_answer JSON NULL,
                is_correct TINYINT(1) NOT NULL DEFAULT 0,
                marks_awarded INT NOT NULL DEFAULT 0,
                PRIMARY KEY (id),
                UNIQUE KEY uq_mock_answer (mock_test_id, question_id),
                CONSTRAINT fk_mta_test FOREIGN KEY (mock_test_id) REFERENCES mock_tests (id) ON DELETE CASCADE,
                CONSTRAINT fk_mta_question FOREIGN KEY (question_id) REFERENCES questions (id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            """
            CREATE TABLE IF NOT EXISTS app_meta (
                meta_key VARCHAR(64) NOT NULL,
                meta_value VARCHAR(255) NOT NULL,
                PRIMARY KEY (meta_key)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            """
            CREATE TABLE IF NOT EXISTS sync_tombstones (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                entity_type VARCHAR(24) NOT NULL,
                sync_uuid VARCHAR(36) NOT NULL,
                deleted_at DATETIME NOT NULL,
                PRIMARY KEY (id),
                UNIQUE KEY uq_sync_tombstone (entity_type, sync_uuid),
                KEY idx_sync_tombstone_time (deleted_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            """
            CREATE TABLE IF NOT EXISTS sync_local_state (
                entity_type VARCHAR(24) NOT NULL,
                sync_uuid VARCHAR(36) NOT NULL,
                local_id BIGINT NOT NULL,
                content_hash VARCHAR(64) NOT NULL,
                synced_updated_at VARCHAR(32) NOT NULL,
                PRIMARY KEY (entity_type, sync_uuid)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
        ]
        for stmt in statements:
            cur.execute(stmt)
        _migrate_mysql_schema(cur, cfg.mysql_database)
        bootstrap.commit()
    finally:
        bootstrap.close()


def _mysql_table_cols(cur, db_name: str, table: str) -> dict[str, str]:
    cur.execute(
        """
        SELECT COLUMN_NAME, COLUMN_TYPE
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
        """,
        (db_name, table),
    )
    return {row[0]: str(row[1]) for row in cur.fetchall()}


def _migrate_mysql_schema(cur, db_name: str) -> None:
    """Safely upgrade older svlexamsaathi MySQL tables with newer columns, enums, and signed score support."""
    user_cols = _mysql_table_cols(cur, db_name, "users")
    if "mobile_number" not in user_cols:
        cur.execute(
            "ALTER TABLE users ADD COLUMN mobile_number VARCHAR(20) NULL AFTER display_name, "
            "ADD UNIQUE KEY uq_users_mobile (mobile_number)"
        )
    if "email" not in user_cols:
        cur.execute(
            "ALTER TABLE users ADD COLUMN email VARCHAR(160) NULL AFTER mobile_number, "
            "ADD UNIQUE KEY uq_users_email (email)"
        )
    for col, ddl in [
        ("first_name", "VARCHAR(60) NOT NULL DEFAULT '' AFTER display_name"),
        ("surname", "VARCHAR(60) NOT NULL DEFAULT '' AFTER first_name"),
        ("city", "VARCHAR(80) NOT NULL DEFAULT '' AFTER email"),
        ("district", "VARCHAR(80) NOT NULL DEFAULT '' AFTER city"),
        ("state_name", "VARCHAR(80) NOT NULL DEFAULT '' AFTER district"),
    ]:
        if col not in user_cols:
            cur.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
    otp_cols = _mysql_table_cols(cur, db_name, "otp_codes")
    if "varchar(20)" in otp_cols.get("mobile_number", "").lower():
        cur.execute("ALTER TABLE otp_codes MODIFY COLUMN mobile_number VARCHAR(160) NOT NULL")
    if "is_active" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN is_active TINYINT(1) NOT NULL DEFAULT 1 AFTER role")
    if "user_category" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN user_category ENUM('student', 'teacher') NOT NULL DEFAULT 'student' AFTER role")
    if "student_class" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN student_class VARCHAR(40) NOT NULL DEFAULT '' AFTER user_category")
    if "blocked_until" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN blocked_until DATETIME NULL AFTER is_active")
    if "block_reason" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN block_reason VARCHAR(255) NOT NULL DEFAULT '' AFTER blocked_until")
    if "gu" not in user_cols.get("preferred_medium", ""):
        cur.execute("ALTER TABLE users MODIFY COLUMN preferred_medium ENUM('en', 'hi', 'gu') NOT NULL DEFAULT 'en'")
    if "updated_at" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN updated_at DATETIME NULL AFTER created_at")
    if "sync_uuid" not in user_cols:
        cur.execute(
            "ALTER TABLE users ADD COLUMN sync_uuid VARCHAR(36) NULL AFTER updated_at, "
            "ADD UNIQUE KEY uq_users_sync_uuid (sync_uuid)"
        )

    q_cols = _mysql_table_cols(cur, db_name, "questions")
    if "school_board" in q_cols.get("exam_category", "") and "school_exam" not in q_cols.get("exam_category", ""):
        cur.execute(
            "ALTER TABLE questions MODIFY COLUMN exam_category "
            "ENUM('competitive', 'school_board', 'school_exam') NOT NULL DEFAULT 'competitive'"
        )
        cur.execute("UPDATE questions SET exam_category = 'school_exam' WHERE exam_category = 'school_board'")
        cur.execute(
            "ALTER TABLE questions MODIFY COLUMN exam_category "
            "ENUM('competitive', 'school_exam') NOT NULL DEFAULT 'competitive'"
        )
    if "fill_blank" not in q_cols.get("qtype", ""):
        cur.execute(
            "ALTER TABLE questions MODIFY COLUMN qtype "
            "ENUM('objective', 'true_false', 'one_word', 'matching', 'fill_blank') NOT NULL DEFAULT 'objective'"
        )
    if "state_name" not in q_cols:
        cur.execute("ALTER TABLE questions ADD COLUMN state_name VARCHAR(64) NOT NULL DEFAULT 'All' AFTER exam_name")
    if "grade" in q_cols and "varchar(255)" not in q_cols.get("grade", "").lower():
        cur.execute("ALTER TABLE questions MODIFY COLUMN grade VARCHAR(255) NOT NULL DEFAULT 'All'")
    if "stream" not in q_cols:
        cur.execute("ALTER TABLE questions ADD COLUMN stream VARCHAR(32) NOT NULL DEFAULT 'All' AFTER grade")
    if "enum" in q_cols.get("available_mediums", "").lower():
        cur.execute("ALTER TABLE questions MODIFY COLUMN available_mediums VARCHAR(24) NOT NULL DEFAULT 'en,hi,gu'")
    if "image_data" not in q_cols:
        cur.execute("ALTER TABLE questions ADD COLUMN image_data MEDIUMTEXT NULL AFTER available_mediums")
    if "content_gu" not in q_cols:
        cur.execute("ALTER TABLE questions ADD COLUMN content_gu JSON NULL AFTER content_hi")
    if "sync_uuid" not in q_cols:
        cur.execute(
            "ALTER TABLE questions ADD COLUMN sync_uuid VARCHAR(36) NULL AFTER updated_at, "
            "ADD UNIQUE KEY uq_questions_sync_uuid (sync_uuid)"
        )

    mt_cols = _mysql_table_cols(cur, db_name, "mock_tests")
    if "state_name" not in mt_cols:
        cur.execute("ALTER TABLE mock_tests ADD COLUMN state_name VARCHAR(64) NOT NULL DEFAULT 'all' AFTER exam_name")
    if "stream" not in mt_cols:
        cur.execute("ALTER TABLE mock_tests ADD COLUMN stream VARCHAR(32) NOT NULL DEFAULT 'all' AFTER grade")
    if "difficulty" not in mt_cols:
        cur.execute("ALTER TABLE mock_tests ADD COLUMN difficulty VARCHAR(16) NOT NULL DEFAULT 'all' AFTER topic")
    if "enum" in mt_cols.get("medium", "").lower():
        cur.execute("ALTER TABLE mock_tests MODIFY COLUMN medium VARCHAR(16) NOT NULL DEFAULT 'en'")
    if "negative_marks_per_wrong" not in mt_cols:
        cur.execute("ALTER TABLE mock_tests ADD COLUMN negative_marks_per_wrong INT UNSIGNED NOT NULL DEFAULT 0 AFTER marks_per_question")
    if "unsigned" in mt_cols.get("score", "").lower():
        cur.execute("ALTER TABLE mock_tests MODIFY COLUMN score INT NULL")

    mta_cols = _mysql_table_cols(cur, db_name, "mock_test_answers")
    if "unsigned" in mta_cols.get("marks_awarded", "").lower():
        cur.execute("ALTER TABLE mock_test_answers MODIFY COLUMN marks_awarded INT NOT NULL DEFAULT 0")


def _sqlite_table_cols(conn: DbConnection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {r["name"] for r in rows}


def _init_sqlite_schema(conn: DbConnection) -> None:
    conn.raw.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            display_name TEXT NOT NULL,
            first_name TEXT NOT NULL DEFAULT '',
            surname TEXT NOT NULL DEFAULT '',
            mobile_number TEXT UNIQUE,
            email TEXT,
            city TEXT NOT NULL DEFAULT '',
            district TEXT NOT NULL DEFAULT '',
            state_name TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL CHECK (role IN ('student', 'admin')),
            user_category TEXT NOT NULL DEFAULT 'student',
            student_class TEXT NOT NULL DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            blocked_until TEXT,
            block_reason TEXT NOT NULL DEFAULT '',
            preferred_medium TEXT NOT NULL DEFAULT 'en' CHECK (preferred_medium IN ('en', 'hi', 'gu')),
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT,
            sync_uuid TEXT
        );

        CREATE TABLE IF NOT EXISTS otp_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mobile_number TEXT NOT NULL,
            purpose TEXT NOT NULL CHECK (purpose IN ('register', 'reset_password')),
            otp_code TEXT NOT NULL,
            verified INTEGER NOT NULL DEFAULT 0,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            qtype TEXT NOT NULL CHECK (qtype IN ('objective', 'true_false', 'one_word', 'matching', 'fill_blank')),
            exam_category TEXT NOT NULL CHECK (exam_category IN ('competitive', 'school_exam')),
            exam_name TEXT NOT NULL,
            state_name TEXT NOT NULL DEFAULT 'All',
            grade TEXT NOT NULL DEFAULT 'All',
            stream TEXT NOT NULL DEFAULT 'All',
            subject TEXT NOT NULL,
            topic TEXT NOT NULL,
            difficulty TEXT NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
            marks INTEGER NOT NULL DEFAULT 1,
            available_mediums TEXT NOT NULL DEFAULT 'en,hi,gu',
            image_data TEXT,
            content_en TEXT,
            content_hi TEXT,
            content_gu TEXT,
            status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'verified', 'rejected')),
            admin_note TEXT NOT NULL DEFAULT '',
            verified_by INTEGER REFERENCES users(id),
            verified_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            sync_uuid TEXT
        );

        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
            is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS mock_tests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            exam_category TEXT NOT NULL DEFAULT 'all',
            exam_name TEXT NOT NULL DEFAULT 'All',
            state_name TEXT NOT NULL DEFAULT 'all',
            grade TEXT NOT NULL DEFAULT 'All',
            stream TEXT NOT NULL DEFAULT 'all',
            medium TEXT NOT NULL DEFAULT 'en',
            subject TEXT NOT NULL DEFAULT 'all',
            topic TEXT NOT NULL DEFAULT 'All',
            difficulty TEXT NOT NULL DEFAULT 'all',
            question_ids TEXT NOT NULL,
            total_questions INTEGER NOT NULL,
            marks_per_question INTEGER NOT NULL DEFAULT 1,
            negative_marks_per_wrong INTEGER NOT NULL DEFAULT 0,
            total_marks INTEGER NOT NULL,
            score INTEGER,
            correct_count INTEGER,
            wrong_count INTEGER,
            unanswered_count INTEGER,
            time_taken_sec INTEGER,
            status TEXT NOT NULL DEFAULT 'in_progress',
            started_at TEXT NOT NULL,
            completed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS mock_test_answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mock_test_id INTEGER NOT NULL REFERENCES mock_tests(id) ON DELETE CASCADE,
            question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
            user_answer TEXT,
            is_correct INTEGER NOT NULL DEFAULT 0,
            marks_awarded INTEGER NOT NULL DEFAULT 0,
            UNIQUE(mock_test_id, question_id)
        );

        CREATE TABLE IF NOT EXISTS app_meta (
            meta_key TEXT PRIMARY KEY,
            meta_value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sync_tombstones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            sync_uuid TEXT NOT NULL,
            deleted_at TEXT NOT NULL,
            UNIQUE(entity_type, sync_uuid)
        );

        CREATE TABLE IF NOT EXISTS sync_local_state (
            entity_type TEXT NOT NULL,
            sync_uuid TEXT NOT NULL,
            local_id INTEGER NOT NULL,
            content_hash TEXT NOT NULL,
            synced_updated_at TEXT NOT NULL,
            PRIMARY KEY (entity_type, sync_uuid)
        );

        CREATE INDEX IF NOT EXISTS idx_questions_status ON questions(status);
        CREATE INDEX IF NOT EXISTS idx_questions_author ON questions(author_id);
        CREATE INDEX IF NOT EXISTS idx_attempts_user ON attempts(user_id);
        CREATE INDEX IF NOT EXISTS idx_mock_tests_user ON mock_tests(user_id);
        CREATE INDEX IF NOT EXISTS idx_otp_lookup ON otp_codes(mobile_number, purpose, created_at);
        """
    )

    u_cols = _sqlite_table_cols(conn, "users")
    if "email" not in u_cols:
        conn.execute("ALTER TABLE users ADD COLUMN email TEXT")
    if "blocked_until" not in u_cols:
        conn.execute("ALTER TABLE users ADD COLUMN blocked_until TEXT")
    if "block_reason" not in u_cols:
        conn.execute("ALTER TABLE users ADD COLUMN block_reason TEXT NOT NULL DEFAULT ''")
    for col, ddl in [
        ("first_name", "TEXT NOT NULL DEFAULT ''"),
        ("surname", "TEXT NOT NULL DEFAULT ''"),
        ("city", "TEXT NOT NULL DEFAULT ''"),
        ("district", "TEXT NOT NULL DEFAULT ''"),
        ("state_name", "TEXT NOT NULL DEFAULT ''"),
        ("user_category", "TEXT NOT NULL DEFAULT 'student'"),
        ("student_class", "TEXT NOT NULL DEFAULT ''"),
        ("updated_at", "TEXT"),
        ("sync_uuid", "TEXT"),
    ]:
        if col not in u_cols:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users(email)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_users_sync_uuid ON users(sync_uuid)")

    q_cols = _sqlite_table_cols(conn, "questions")
    for col, ddl in [
        ("state_name", "TEXT NOT NULL DEFAULT 'All'"),
        ("stream", "TEXT NOT NULL DEFAULT 'All'"),
        ("image_data", "TEXT"),
        ("content_gu", "TEXT"),
        ("sync_uuid", "TEXT"),
    ]:
        if col not in q_cols:
            conn.execute(f"ALTER TABLE questions ADD COLUMN {col} {ddl}")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_questions_sync_uuid ON questions(sync_uuid)")

    mt_cols = _sqlite_table_cols(conn, "mock_tests")
    for col, ddl in [
        ("state_name", "TEXT NOT NULL DEFAULT 'all'"),
        ("stream", "TEXT NOT NULL DEFAULT 'all'"),
        ("difficulty", "TEXT NOT NULL DEFAULT 'all'"),
        ("negative_marks_per_wrong", "INTEGER NOT NULL DEFAULT 0"),
    ]:
        if col not in mt_cols:
            conn.execute(f"ALTER TABLE mock_tests ADD COLUMN {col} {ddl}")

    conn.commit()


def _init_postgres_schema(conn: DbConnection) -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS users (
            id BIGSERIAL PRIMARY KEY,
            username VARCHAR(32) NOT NULL UNIQUE,
            display_name VARCHAR(80) NOT NULL,
            first_name VARCHAR(60) NOT NULL DEFAULT '',
            surname VARCHAR(60) NOT NULL DEFAULT '',
            mobile_number VARCHAR(20) UNIQUE,
            email VARCHAR(160) UNIQUE,
            city VARCHAR(80) NOT NULL DEFAULT '',
            district VARCHAR(80) NOT NULL DEFAULT '',
            state_name VARCHAR(80) NOT NULL DEFAULT '',
            role VARCHAR(16) NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'admin')),
            user_category VARCHAR(16) NOT NULL DEFAULT 'student',
            student_class VARCHAR(40) NOT NULL DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            blocked_until TIMESTAMP NULL,
            block_reason VARCHAR(255) NOT NULL DEFAULT '',
            preferred_medium VARCHAR(8) NOT NULL DEFAULT 'en' CHECK (preferred_medium IN ('en', 'hi', 'gu')),
            password_hash VARCHAR(128) NOT NULL,
            salt VARCHAR(64) NOT NULL,
            created_at TIMESTAMP NOT NULL,
            updated_at TIMESTAMP NULL,
            sync_uuid VARCHAR(36) UNIQUE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS otp_codes (
            id BIGSERIAL PRIMARY KEY,
            mobile_number VARCHAR(160) NOT NULL,
            purpose VARCHAR(32) NOT NULL CHECK (purpose IN ('register', 'reset_password')),
            otp_code VARCHAR(10) NOT NULL,
            verified INTEGER NOT NULL DEFAULT 0,
            expires_at TIMESTAMP NOT NULL,
            created_at TIMESTAMP NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS sessions (
            token VARCHAR(128) PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TIMESTAMP NOT NULL,
            expires_at TIMESTAMP NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS questions (
            id BIGSERIAL PRIMARY KEY,
            author_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            qtype VARCHAR(24) NOT NULL DEFAULT 'objective' CHECK (qtype IN ('objective', 'true_false', 'one_word', 'matching', 'fill_blank')),
            exam_category VARCHAR(24) NOT NULL DEFAULT 'competitive' CHECK (exam_category IN ('competitive', 'school_exam')),
            exam_name VARCHAR(80) NOT NULL,
            state_name VARCHAR(64) NOT NULL DEFAULT 'All',
            grade VARCHAR(255) NOT NULL DEFAULT 'All',
            stream VARCHAR(32) NOT NULL DEFAULT 'All',
            subject VARCHAR(64) NOT NULL,
            topic VARCHAR(120) NOT NULL,
            difficulty VARCHAR(16) NOT NULL DEFAULT 'medium' CHECK (difficulty IN ('easy', 'medium', 'hard')),
            marks INTEGER NOT NULL DEFAULT 1,
            available_mediums VARCHAR(24) NOT NULL DEFAULT 'en,hi,gu',
            image_data TEXT NULL,
            content_en TEXT NULL,
            content_hi TEXT NULL,
            content_gu TEXT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'verified', 'rejected')),
            admin_note VARCHAR(500) NOT NULL DEFAULT '',
            verified_by BIGINT NULL REFERENCES users(id) ON DELETE SET NULL,
            verified_at TIMESTAMP NULL,
            created_at TIMESTAMP NOT NULL,
            updated_at TIMESTAMP NOT NULL,
            sync_uuid VARCHAR(36) UNIQUE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS attempts (
            id BIGSERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            question_id BIGINT NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
            is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
            created_at TIMESTAMP NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS mock_tests (
            id BIGSERIAL PRIMARY KEY,
            user_id BIGINT NULL REFERENCES users(id) ON DELETE SET NULL,
            exam_category VARCHAR(32) NOT NULL DEFAULT 'all',
            exam_name VARCHAR(80) NOT NULL DEFAULT 'All',
            state_name VARCHAR(64) NOT NULL DEFAULT 'all',
            grade VARCHAR(40) NOT NULL DEFAULT 'All',
            stream VARCHAR(32) NOT NULL DEFAULT 'all',
            medium VARCHAR(16) NOT NULL DEFAULT 'en',
            subject VARCHAR(64) NOT NULL DEFAULT 'all',
            topic VARCHAR(120) NOT NULL DEFAULT 'All',
            difficulty VARCHAR(16) NOT NULL DEFAULT 'all',
            question_ids TEXT NOT NULL,
            total_questions INTEGER NOT NULL,
            marks_per_question INTEGER NOT NULL DEFAULT 1,
            negative_marks_per_wrong INTEGER NOT NULL DEFAULT 0,
            total_marks INTEGER NOT NULL,
            score INTEGER NULL,
            correct_count INTEGER NULL,
            wrong_count INTEGER NULL,
            unanswered_count INTEGER NULL,
            time_taken_sec INTEGER NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'completed')),
            started_at TIMESTAMP NOT NULL,
            completed_at TIMESTAMP NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS mock_test_answers (
            id BIGSERIAL PRIMARY KEY,
            mock_test_id BIGINT NOT NULL REFERENCES mock_tests(id) ON DELETE CASCADE,
            question_id BIGINT NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
            user_answer TEXT NULL,
            is_correct INTEGER NOT NULL DEFAULT 0,
            marks_awarded INTEGER NOT NULL DEFAULT 0,
            UNIQUE (mock_test_id, question_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS app_meta (
            meta_key VARCHAR(64) PRIMARY KEY,
            meta_value VARCHAR(255) NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS sync_tombstones (
            id BIGSERIAL PRIMARY KEY,
            entity_type VARCHAR(24) NOT NULL,
            sync_uuid VARCHAR(36) NOT NULL,
            deleted_at TIMESTAMP NOT NULL,
            UNIQUE (entity_type, sync_uuid)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS sync_local_state (
            entity_type VARCHAR(24) NOT NULL,
            sync_uuid VARCHAR(36) NOT NULL,
            local_id BIGINT NOT NULL,
            content_hash VARCHAR(64) NOT NULL,
            synced_updated_at VARCHAR(32) NOT NULL,
            PRIMARY KEY (entity_type, sync_uuid)
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_questions_status ON questions(status)",
        "CREATE INDEX IF NOT EXISTS idx_questions_author ON questions(author_id)",
        "CREATE INDEX IF NOT EXISTS idx_attempts_user ON attempts(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_mock_tests_user ON mock_tests(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_otp_lookup ON otp_codes(mobile_number, purpose, created_at)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name VARCHAR(60) NOT NULL DEFAULT ''",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS surname VARCHAR(60) NOT NULL DEFAULT ''",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS city VARCHAR(80) NOT NULL DEFAULT ''",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS district VARCHAR(80) NOT NULL DEFAULT ''",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS state_name VARCHAR(80) NOT NULL DEFAULT ''",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS user_category VARCHAR(16) NOT NULL DEFAULT 'student'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS student_class VARCHAR(40) NOT NULL DEFAULT ''",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP NULL",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS sync_uuid VARCHAR(36)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_sync_uuid ON users(sync_uuid)",
        "ALTER TABLE questions ADD COLUMN IF NOT EXISTS sync_uuid VARCHAR(36)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_questions_sync_uuid ON questions(sync_uuid)",
        "ALTER TABLE questions ALTER COLUMN grade TYPE VARCHAR(255)",
        "ALTER TABLE mock_tests ADD COLUMN IF NOT EXISTS difficulty VARCHAR(16) NOT NULL DEFAULT 'all'",
    ]
    for stmt in statements:
        conn.execute(stmt)
    conn.commit()


def init_db(cfg: AppConfig | None = None) -> None:
    """Create database/tables if missing and seed initial Admin user if empty (zero pre-seeded questions)."""
    cfg = cfg or get_config()
    if cfg.db_backend == "mysql":
        _init_mysql_schema(cfg)
        conn = get_connection(cfg)
    elif cfg.db_backend in {"postgres", "postgresql"}:
        conn = get_connection(cfg)
        _init_postgres_schema(conn)
    else:
        conn = get_connection(cfg)
        _init_sqlite_schema(conn)

    try:
        _seed_if_empty(conn)
        ensure_sync_uuids(conn)
        _run_data_migrations(conn)
    finally:
        conn.close()


def _run_data_migrations(conn: DbConnection) -> None:
    """Apply idempotent one-time data migrations tracked in app_meta."""
    row = conn.execute(
        "SELECT meta_value FROM app_meta WHERE meta_key = ?",
        ("migration_nism_va_v1",),
    ).fetchone()
    if row is None:
        now = utc_now_str()
        conn.execute(
            """
            UPDATE questions
            SET subject = 'V-A', updated_at = ?
            WHERE LOWER(subject) IN ('mutual_fund_distributors', 'mutual fund distributors', 'v_a', 'v a', 'v-a')
            """,
            (now,),
        )
        conn.execute(
            "INSERT INTO app_meta (meta_key, meta_value) VALUES (?, ?)",
            ("migration_nism_va_v1", "done"),
        )
        conn.commit()

    row_ip = conn.execute(
        "SELECT meta_value FROM app_meta WHERE meta_key = ?",
        ("migration_ip065_svgs_v1",),
    ).fetchone()
    if row_ip is None:
        from ip_diagrams_migration import match_ip_diagram

        now = utc_now_str()
        ip_rows = conn.execute(
            "SELECT id, content_en FROM questions WHERE LOWER(subject) = 'ip_065' AND image_data IS NOT NULL AND image_data != ''"
        ).fetchall()
        for r in ip_rows:
            raw_en = r.get("content_en")
            if not raw_en:
                continue
            try:
                block = raw_en if isinstance(raw_en, dict) else json.loads(raw_en)
            except Exception:
                continue
            prompt_en = str(block.get("prompt") or "") if isinstance(block, dict) else ""
            new_uri = match_ip_diagram(prompt_en)
            if new_uri:
                conn.execute(
                    "UPDATE questions SET image_data = ?, updated_at = ? WHERE id = ?",
                    (new_uri, now, r["id"]),
                )
        conn.execute(
            "INSERT INTO app_meta (meta_key, meta_value) VALUES (?, ?)",
            ("migration_ip065_svgs_v1", "done"),
        )
        conn.commit()


def ensure_sync_uuids(conn: DbConnection) -> int:
    """Assign sync_uuid and updated_at to any users/questions missing them (e.g. direct SQL inserts)."""
    now = utc_now_str()
    updated = 0
    u_rows = conn.execute(
        "SELECT id, created_at, updated_at, sync_uuid FROM users WHERE sync_uuid IS NULL OR sync_uuid = '' OR updated_at IS NULL"
    ).fetchall()
    for r in u_rows:
        su = (r.get("sync_uuid") or "").strip() or str(uuid.uuid4())
        ua = r.get("updated_at") or r.get("created_at") or now
        conn.execute("UPDATE users SET sync_uuid = ?, updated_at = ? WHERE id = ?", (su, ua, r["id"]))
        updated += 1

    q_rows = conn.execute(
        "SELECT id, created_at, updated_at, sync_uuid FROM questions WHERE sync_uuid IS NULL OR sync_uuid = ''"
    ).fetchall()
    for r in q_rows:
        su = str(uuid.uuid4())
        ua = r.get("updated_at") or r.get("created_at") or now
        conn.execute("UPDATE questions SET sync_uuid = ?, updated_at = ? WHERE id = ?", (su, ua, r["id"]))
        updated += 1

    if updated:
        conn.commit()
    return updated


def drop_and_recreate_db(cfg: AppConfig | None = None) -> None:
    """Drop the entire database/all tables and recreate a clean empty schema with only the Admin account."""
    cfg = cfg or get_config()
    if cfg.db_backend == "mysql":
        if mysql is None:
            raise RuntimeError("mysql-connector-python is not installed.")
        conn = mysql.connector.connect(
            host=cfg.mysql_host,
            port=cfg.mysql_port,
            user=cfg.mysql_user,
            password=cfg.mysql_password,
            charset="utf8mb4",
            use_unicode=True,
        )
        try:
            cur = conn.cursor()
            cur.execute(f"DROP DATABASE IF EXISTS `{cfg.mysql_database}`")
            conn.commit()
        finally:
            conn.close()
    elif cfg.db_backend in {"postgres", "postgresql"}:
        conn = get_connection(cfg)
        try:
            conn.execute(
                "DROP TABLE IF EXISTS sync_local_state, sync_tombstones, mock_test_answers, mock_tests, attempts, questions, sessions, otp_codes, users, app_meta CASCADE"
            )
            conn.commit()
        finally:
            conn.close()
    else:
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(cfg.sqlite_path) + suffix)
            if p.exists():
                p.unlink()
    init_db(cfg)


def _seed_if_empty(conn: DbConnection) -> None:
    """Seed only the initial Admin user when the users table is completely empty."""
    now = utc_now_str()
    row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
    if not row or row["cnt"] == 0:
        for username, display_name, mobile_number, role, medium, password in get_seed_users():
            pw_hash, salt = hash_password(password)
            conn.execute(
                """
                INSERT INTO users (username, display_name, mobile_number, role, is_active, blocked_until, block_reason, preferred_medium, password_hash, salt, created_at, updated_at, sync_uuid)
                VALUES (?, ?, ?, ?, 1, NULL, '', ?, ?, ?, ?, ?, ?)
                """,
                (username, display_name, mobile_number, role, medium, pw_hash, salt, now, now, str(uuid.uuid4())),
            )
    conn.commit()
