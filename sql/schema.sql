-- svlexamsaathi — MySQL Schema (MySQL 8.0+ / MariaDB 10.4+)
-- Run directly in MySQL Workbench or via `python setup_mysql.py`

CREATE DATABASE IF NOT EXISTS svlexamsaathi
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE svlexamsaathi;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS sessions (
    token VARCHAR(128) NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    created_at DATETIME NOT NULL,
    expires_at DATETIME NOT NULL,
    PRIMARY KEY (token),
    KEY idx_sessions_user (user_id),
    CONSTRAINT fk_sessions_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS sync_tombstones (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    entity_type VARCHAR(24) NOT NULL,
    sync_uuid VARCHAR(36) NOT NULL,
    deleted_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_sync_tombstone (entity_type, sync_uuid),
    KEY idx_sync_tombstone_time (deleted_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS sync_local_state (
    entity_type VARCHAR(24) NOT NULL,
    sync_uuid VARCHAR(36) NOT NULL,
    local_id BIGINT NOT NULL,
    content_hash VARCHAR(64) NOT NULL,
    synced_updated_at VARCHAR(32) NOT NULL,
    PRIMARY KEY (entity_type, sync_uuid)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
