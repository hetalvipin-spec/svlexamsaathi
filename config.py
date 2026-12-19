"""Configuration loader for svlexamsaathi (MySQL / PostgreSQL / SQLite + OTP + Sync + server settings)."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent


def load_dotenv(env_path: Path | None = None) -> None:
    """Load key=value pairs from .env into os.environ without overwriting existing vars."""
    path = env_path or (BASE_DIR / ".env")
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class AppConfig:
    db_backend: str
    mysql_host: str
    mysql_port: int
    mysql_user: str
    mysql_password: str
    mysql_database: str
    sqlite_path: Path
    host: str
    port: int
    sms_webhook_url: str = ""
    sms_api_key: str = ""
    email_otp_provider: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    brevo_api_key: str = ""
    resend_api_key: str = ""
    email_webhook_url: str = ""
    email_webhook_key: str = ""
    otp_front_notice: str = ""
    postgres_url: str = ""
    allow_demo_otp: bool | None = None
    sync_secret: str = ""
    sync_remote_url: str = ""
    sync_interval_sec: int = 5
    sync_auto_start: bool = False


def _env_first(*keys: str, default: str = "") -> str:
    """Return the first non-empty stripped environment variable from keys."""
    for key in keys:
        val = os.environ.get(key)
        if val is not None and val.strip() != "":
            return val.strip()
    return default


def _parse_postgres_url() -> str:
    """Return normalized postgresql:// URL if DATABASE_URL / POSTGRES_URL points to PostgreSQL."""
    raw = _env_first("POSTGRES_URL", "POSTGRESQL_URL", "DATABASE_URL")
    if not raw:
        return ""
    parsed = urlparse(raw)
    scheme = parsed.scheme.lower()
    if scheme in {"postgres", "postgresql"}:
        if scheme == "postgres":
            return "postgresql://" + raw[len("postgres://") :]
        return raw
    return ""


def _parse_mysql_url() -> dict[str, str]:
    """Extract MySQL connection fields from MYSQL_URL / DATABASE_URL if configured."""
    raw = _env_first("MYSQL_URL", "MYSQL_PUBLIC_URL", "DATABASE_URL")
    if not raw:
        return {}
    parsed = urlparse(raw)
    if not parsed.scheme.lower().startswith("mysql"):
        return {}
    return {
        "host": parsed.hostname or "",
        "port": str(parsed.port) if parsed.port else "",
        "user": unquote(parsed.username) if parsed.username else "",
        "password": unquote(parsed.password) if parsed.password else "",
        "database": parsed.path.lstrip("/") if parsed.path else "",
    }


def is_cloud_environment() -> bool:
    """Return True when running inside a hosted cloud platform (Render, Railway, Heroku, etc.)."""
    return bool(_env_first("RENDER", "RAILWAY_ENVIRONMENT", "DYNO", "FLY_APP_NAME", "K_SERVICE", default=""))


def allow_demo_otp(cfg: AppConfig) -> bool:
    """Return True only when demo/on-screen OTP fallback is permitted (disabled on cloud by default)."""
    if cfg.allow_demo_otp is not None:
        return bool(cfg.allow_demo_otp)
    explicit = _env_first("SVLEXAMSAATHI_ALLOW_DEMO_OTP", "EXAMSETU_ALLOW_DEMO_OTP", default="").lower()
    if explicit in {"1", "true", "yes"}:
        return True
    if explicit in {"0", "false", "no"}:
        return False
    return not is_cloud_environment()


def is_email_otp_configured(cfg: AppConfig) -> bool:
    """Return True when an external Email OTP gateway has valid configuration."""
    provider = (cfg.email_otp_provider or "").strip().lower()
    has_brevo = bool((cfg.brevo_api_key or "").strip())
    has_resend = bool((cfg.resend_api_key or "").strip())
    has_webhook = bool((cfg.email_webhook_url or "").strip())
    has_smtp = bool((cfg.smtp_host or "").strip() and (cfg.smtp_user or "").strip() and (cfg.smtp_password or "").strip())
    if provider == "brevo":
        return has_brevo
    if provider == "resend":
        return has_resend
    if provider == "webhook":
        return has_webhook
    if provider == "smtp":
        return has_smtp
    if not provider:
        return has_brevo or has_resend or has_webhook or has_smtp
    return False


def is_sms_otp_configured(cfg: AppConfig) -> bool:
    """Return True when an external SMS/Arattai webhook is configured."""
    return bool((cfg.sms_webhook_url or "").strip())


def is_ephemeral_db(cfg: AppConfig) -> bool:
    """Return True if SQLite is pointing to volatile container/temp storage."""
    if cfg.db_backend != "sqlite":
        return False
    if _env_first("SVLEXAMSAATHI_PERSISTENT_SQLITE", "EXAMSETU_PERSISTENT_SQLITE", default="").lower() in {"1", "true", "yes"}:
        return False
    norm_path = str(cfg.sqlite_path).replace("\\", "/")
    if norm_path == "/tmp" or norm_path.startswith("/tmp/"):
        return True
    if _env_first("RENDER", "RAILWAY_ENVIRONMENT", "DYNO", default=""):
        return True
    return False


def get_config() -> AppConfig:
    """Return current application configuration from environment variables and .env."""
    load_dotenv()
    pg_url = _parse_postgres_url()
    url_cfg = _parse_mysql_url()
    sqlite_path = Path(
        _env_first("SVLEXAMSAATHI_SQLITE_PATH", "EXAMSETU_SQLITE_PATH", default=str(BASE_DIR / "svlexamsaathi_dev.db"))
    )
    explicit_backend = _env_first("SVLEXAMSAATHI_DB_BACKEND", "EXAMSETU_DB_BACKEND", default="").lower()
    if explicit_backend in {"postgres", "postgresql"}:
        db_backend = "postgres"
    elif explicit_backend in {"mysql", "sqlite"}:
        db_backend = explicit_backend
        # If an old Render/cloud config left sqlite on /tmp while a persistent cloud DB URL is now attached, prefer it.
        norm_sqlite = str(sqlite_path).replace("\\", "/")
        if (
            db_backend == "sqlite"
            and (norm_sqlite.startswith("/tmp/") or _env_first("RENDER", "RAILWAY_ENVIRONMENT", default=""))
            and (pg_url or url_cfg)
        ):
            db_backend = "postgres" if pg_url else "mysql"
    else:
        if pg_url:
            db_backend = "postgres"
        elif url_cfg or _env_first("MYSQL_HOST", "MYSQLHOST", default=""):
            db_backend = "mysql"
        else:
            db_backend = "sqlite"

    return AppConfig(
        db_backend=db_backend,
        mysql_host=_env_first("MYSQL_HOST", "MYSQLHOST", default=url_cfg.get("host") or "127.0.0.1"),
        mysql_port=int(_env_first("MYSQL_PORT", "MYSQLPORT", default=url_cfg.get("port") or "3306")),
        mysql_user=_env_first("MYSQL_USER", "MYSQLUSER", default=url_cfg.get("user") or "root"),
        mysql_password=_env_first("MYSQL_PASSWORD", "MYSQLPASSWORD", default=url_cfg.get("password") or ""),
        mysql_database=_env_first("MYSQL_DATABASE", "MYSQLDATABASE", default=url_cfg.get("database") or "svlexamsaathi"),
        sqlite_path=sqlite_path,
        host=_env_first("SVLEXAMSAATHI_HOST", "EXAMSETU_HOST", default="0.0.0.0"),
        port=int(_env_first("SVLEXAMSAATHI_PORT", "EXAMSETU_PORT", "PORT", default="8080")),
        sms_webhook_url=_env_first("SMS_WEBHOOK_URL", default=""),
        sms_api_key=_env_first("SMS_API_KEY", default=""),
        email_otp_provider=_env_first("EMAIL_OTP_PROVIDER", default="").lower(),
        smtp_host=_env_first("SMTP_HOST", default=""),
        smtp_port=int(_env_first("SMTP_PORT", default="587")),
        smtp_user=_env_first("SMTP_USER", default=""),
        smtp_password=_env_first("SMTP_PASSWORD", default=""),
        email_from=_env_first("EMAIL_FROM", "SMTP_USER", default=""),
        brevo_api_key=_env_first("BREVO_API_KEY", default=""),
        resend_api_key=_env_first("RESEND_API_KEY", default=""),
        email_webhook_url=_env_first("EMAIL_WEBHOOK_URL", default=""),
        email_webhook_key=_env_first("EMAIL_WEBHOOK_KEY", default=""),
        otp_front_notice=_env_first("OTP_FRONT_NOTICE", default=""),
        postgres_url=pg_url,
        allow_demo_otp=(
            True
            if _env_first("SVLEXAMSAATHI_ALLOW_DEMO_OTP", "EXAMSETU_ALLOW_DEMO_OTP", default="").lower() in {"1", "true", "yes"}
            else (
                False
                if _env_first("SVLEXAMSAATHI_ALLOW_DEMO_OTP", "EXAMSETU_ALLOW_DEMO_OTP", default="").lower() in {"0", "false", "no"}
                else None
            )
        ),
        sync_secret=_env_first("SVLEXAMSAATHI_SYNC_SECRET", "SYNC_SECRET", default=""),
        sync_remote_url=_env_first("SYNC_REMOTE_URL", "SVLEXAMSAATHI_SYNC_REMOTE_URL", default="").rstrip("/"),
        sync_interval_sec=max(2, int(_env_first("SYNC_INTERVAL_SEC", default="5"))),
        sync_auto_start=_env_first("SYNC_AUTO_START", default="").lower() in {"1", "true", "yes"},
    )
