"""Authentication helpers using PBKDF2-HMAC-SHA256, DB-backed sessions, and mobile OTP verification."""

import hashlib
import hmac
import json
import re
import secrets
import smtplib
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

PBKDF2_ITERATIONS = 120_000
SESSION_TTL_DAYS = 14
OTP_TTL_MINUTES = 10


def utc_now_str() -> str:
    """Return current UTC timestamp formatted for MySQL DATETIME (YYYY-MM-DD HH:MM:SS)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def parse_utc_dt(value) -> datetime:
    """Parse an ISO/MySQL datetime value into an aware UTC datetime."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_utc_dt(value) -> datetime:
    return parse_utc_dt(value)


def normalize_mobile(raw: str) -> str:
    """Normalize an Indian/international mobile number to 10 digits (if +91/0 prefix) or digits."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Hash a password with a random or supplied hex salt using PBKDF2-HMAC-SHA256."""
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return dk.hex(), salt


def verify_password(password: str, expected_hash: str, salt: str) -> bool:
    """Verify a password in constant time."""
    actual_hash, _ = hash_password(password, salt)
    return hmac.compare_digest(actual_hash, expected_hash)


def create_session(conn, user_id: int) -> str:
    """Create and persist a new bearer session token for the given user."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=SESSION_TTL_DAYS)
    conn.execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token, user_id, now.strftime("%Y-%m-%d %H:%M:%S"), expires.strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()
    return token


def delete_user_sessions(conn, user_id: int) -> None:
    """Invalidate all sessions belonging to a user (used on deactivation or password reset)."""
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.commit()


def sync_user_block_state(conn, row: dict) -> tuple[bool, str | None, str]:
    """Evaluate block state, auto-expiring elapsed temporary blocks; returns (is_active, blocked_until_str, reason)."""
    raw_until = row.get("blocked_until")
    reason = str(row.get("block_reason") or "").strip()
    if raw_until:
        until_dt = parse_utc_dt(raw_until)
        if until_dt <= datetime.now(timezone.utc):
            conn.execute(
                "UPDATE users SET is_active = 1, blocked_until = NULL, block_reason = '', updated_at = ? WHERE id = ?",
                (utc_now_str(), row["id"]),
            )
            conn.commit()
            return True, None, ""
        return False, until_dt.strftime("%Y-%m-%d %H:%M:%S"), reason
    if not bool(row.get("is_active", 1)):
        return False, None, reason
    return True, None, ""


def format_block_message(blocked_until_str: str | None, reason: str = "") -> str:
    """Build a clear user-facing error message for temporarily or indefinitely blocked accounts."""
    base = (
        f"Your account is temporarily blocked until {blocked_until_str} UTC."
        if blocked_until_str
        else "Your account has been blocked/deactivated by Admin."
    )
    return f"{base} Reason: {reason}" if reason else base


def get_user_by_token(conn, token: str) -> dict | None:
    """Look up an active session token and return the active user dict or None."""
    if not token:
        return None
    row = conn.execute(
        """
        SELECT u.id, u.username, u.display_name, u.first_name, u.surname,
               u.mobile_number, u.email, u.city, u.district, u.state_name,
               u.role, u.user_category, u.student_class, u.is_active, u.blocked_until, u.block_reason, u.preferred_medium, s.expires_at
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token = ?
        """,
        (token,),
    ).fetchone()
    if row is None:
        return None
    expires_at = parse_utc_dt(row["expires_at"])
    is_active_now, _, _ = sync_user_block_state(conn, row)
    if expires_at <= datetime.now(timezone.utc) or not is_active_now:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        return None
    return {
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
        "blocked_until": None,
        "block_reason": "",
        "preferred_medium": row["preferred_medium"],
    }


def delete_session(conn, token: str) -> None:
    """Invalidate a session token."""
    if token:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()


def create_otp_code(conn, mobile_number: str, purpose: str) -> str:
    """Generate and store a 6-digit OTP valid for OTP_TTL_MINUTES."""
    code = f"{secrets.randbelow(900000) + 100000}"
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=OTP_TTL_MINUTES)
    # Mark previous unverified OTPs for this mobile+purpose as consumed
    conn.execute(
        "UPDATE otp_codes SET verified = 1 WHERE mobile_number = ? AND purpose = ? AND verified = 0",
        (mobile_number, purpose),
    )
    conn.execute(
        """
        INSERT INTO otp_codes (mobile_number, purpose, otp_code, verified, expires_at, created_at)
        VALUES (?, ?, ?, 0, ?, ?)
        """,
        (
            mobile_number,
            purpose,
            code,
            expires.strftime("%Y-%m-%d %H:%M:%S"),
            now.strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )
    conn.commit()
    return code


def dispatch_sms_otp(mobile_number: str, otp_code: str, purpose: str, sms_webhook_url: str = "", sms_api_key: str = "") -> bool:
    """Send OTP via configured SMS webhook if present; return True if external SMS sent, False for demo mode."""
    if not sms_webhook_url:
        return False
    payload = json.dumps(
        {
            "mobile_number": mobile_number,
            "otp_code": otp_code,
            "purpose": purpose,
            "message": f"Your svlexamsaathi OTP is {otp_code}. Valid for {OTP_TTL_MINUTES} minutes.",
        }
    ).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if sms_api_key:
        headers["Authorization"] = f"Bearer {sms_api_key}"
    req = urllib.request.Request(sms_webhook_url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=8):
        return True


def _post_json_checked(url: str, body: dict, headers: dict, provider_label: str, timeout: int = 10) -> None:
    """POST JSON payload and surface provider error body on HTTPError."""
    payload = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            return
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace").strip()
        except Exception:
            detail = ""
        finally:
            try:
                exc.close()
            except Exception:
                pass
        snippet = detail[:240] if detail else exc.reason
        raise RuntimeError(f"{provider_label} API error ({exc.code}): {snippet}") from exc


def dispatch_email_otp(email_address: str, otp_code: str, purpose: str, cfg) -> str:
    """Send OTP via configured free Email provider (Brevo, Resend, HTTPS webhook, or SMTP/Gmail). Return provider name or ''."""
    provider = (getattr(cfg, "email_otp_provider", "") or "").strip().lower()
    brevo_key = (getattr(cfg, "brevo_api_key", "") or "").strip()
    resend_key = (getattr(cfg, "resend_api_key", "") or "").strip()
    webhook_url = (getattr(cfg, "email_webhook_url", "") or "").strip()
    webhook_key = (getattr(cfg, "email_webhook_key", "") or "").strip()
    smtp_host = (getattr(cfg, "smtp_host", "") or "").strip()
    smtp_port = int(getattr(cfg, "smtp_port", 587) or 587)
    smtp_user = (getattr(cfg, "smtp_user", "") or "").strip()
    smtp_password = (getattr(cfg, "smtp_password", "") or "").strip()
    email_from = (getattr(cfg, "email_from", "") or smtp_user or "").strip()

    if not provider:
        if brevo_key:
            provider = "brevo"
        elif resend_key:
            provider = "resend"
        elif webhook_url:
            provider = "webhook"
        elif smtp_host and smtp_user and smtp_password:
            provider = "smtp"

    action_label = "Account Registration" if purpose == "register" else "Password Reset"
    subject = f"svlexamsaathi OTP: {otp_code} ({action_label})"
    text_body = (
        f"Your svlexamsaathi OTP for {action_label} is {otp_code}.\n"
        f"This code is valid for {OTP_TTL_MINUTES} minutes. Do not share it with anyone."
    )
    html_body = (
        f"<div style='font-family:Segoe UI,Arial,sans-serif;padding:16px'>"
        f"<h2 style='margin:0 0 8px;color:#4f46e5'>svlexamsaathi OTP</h2>"
        f"<p>Your verification code for <strong>{action_label}</strong> is:</p>"
        f"<p style='font-size:24px;font-weight:800;letter-spacing:4px;color:#0f172a'>{otp_code}</p>"
        f"<p style='color:#475569;font-size:13px'>Valid for {OTP_TTL_MINUTES} minutes.</p>"
        f"</div>"
    )

    if provider == "brevo" and brevo_key:
        sender_email = email_from or "no-reply@svlexamsaathi.app"
        _post_json_checked(
            "https://api.brevo.com/v3/smtp/email",
            {
                "sender": {"name": "svlexamsaathi", "email": sender_email},
                "to": [{"email": email_address}],
                "subject": subject,
                "textContent": text_body,
                "htmlContent": html_body,
            },
            {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "api-key": brevo_key,
            },
            "Brevo",
        )
        return "brevo"

    if provider == "resend" and resend_key:
        sender_email = email_from or "svlexamsaathi <onboarding@resend.dev>"
        _post_json_checked(
            "https://api.resend.com/emails",
            {
                "from": sender_email,
                "to": [email_address],
                "subject": subject,
                "text": text_body,
                "html": html_body,
            },
            {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {resend_key}",
            },
            "Resend",
        )
        return "resend"

    if provider == "webhook" and webhook_url:
        headers = {"Content-Type": "application/json"}
        payload_body = {
            "to": email_address,
            "email": email_address,
            "from": email_from,
            "subject": subject,
            "text": text_body,
            "html": html_body,
            "otp_code": otp_code,
            "purpose": purpose,
            "ttl_minutes": OTP_TTL_MINUTES,
        }
        if webhook_key:
            payload_body["secret"] = webhook_key
            if "script.google.com" not in webhook_url.lower():
                headers["Authorization"] = f"Bearer {webhook_key}"
        _post_json_checked(
            webhook_url,
            payload_body,
            headers,
            "Email Webhook",
            timeout=15,
        )
        return "webhook"

    if provider == "smtp" and smtp_host and smtp_user and smtp_password:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = email_from or smtp_user
        msg["To"] = email_address
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        return "smtp"

    return ""


def verify_and_consume_otp(conn, mobile_number: str, purpose: str, otp_code: str) -> bool:
    """Check the latest unused OTP for (mobile_number, purpose) and mark it verified if valid."""
    row = conn.execute(
        """
        SELECT id, otp_code, expires_at
        FROM otp_codes
        WHERE mobile_number = ? AND purpose = ? AND verified = 0
        ORDER BY id DESC
        LIMIT 1
        """,
        (mobile_number, purpose),
    ).fetchone()
    if row is None:
        return False
    if _parse_utc_dt(row["expires_at"]) <= datetime.now(timezone.utc):
        return False
    if not hmac.compare_digest(str(row["otp_code"]), str(otp_code).strip()):
        return False
    conn.execute("UPDATE otp_codes SET verified = 1 WHERE id = ?", (row["id"],))
    conn.commit()
    return True
