"""Central configuration. All secrets/tunables come from environment variables or backend/.env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_prefix="AIRA_", extra="ignore")

    app_name: str = "aira: AI Interactive Medical Assistant"
    environment: str = "development"

    # Database: PostgreSQL by default, SQLite fallback (e.g. sqlite:///./aira.db)
    database_url: str = "postgresql+psycopg://localhost/aira"

    # Auth
    secret_key: str = "change-me-in-backend-env"
    access_token_minutes: int = 60 * 12
    jwt_algorithm: str = "HS256"

    # Email verification (6-digit one-time codes)
    otp_ttl_minutes: int = 10           # a code expires after this many minutes
    otp_max_attempts: int = 5           # wrong guesses allowed per code before it is locked
    otp_resend_cooldown_seconds: int = 60
    otp_max_per_hour: int = 5           # codes that can be issued to one account per hour

    # Outgoing email. "console" writes emails to the backend log (local development);
    # "smtp" delivers them through the SMTP server below (e.g. for the final demonstration).
    email_backend: str = "console"
    email_from: str = "AIRA <no-reply@aira.local>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True           # STARTTLS on port 587
    smtp_use_ssl: bool = False          # implicit TLS, usually port 465
    smtp_timeout_seconds: float = 15.0

    # LLM provider (modular: "ollama" today; others can be plugged in via app/ai/llm.py)
    llm_provider: str = "ollama"
    ollama_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:7b"
    llm_temperature: float = 0.3
    llm_timeout_seconds: float = 180.0

    # Embeddings / vector DB
    embedding_model: str = "nomic-embed-text"
    qdrant_path: str = str(BACKEND_DIR / "storage" / "qdrant")
    rag_top_k: int = 4
    rag_min_score: float = 0.45

    # Speech-to-text (faster-whisper model size: tiny/base/small/medium)
    whisper_model: str = "small"

    # Local object storage (stand-in for S3/MinIO)
    upload_dir: str = str(BACKEND_DIR / "storage" / "uploads")
    max_upload_mb: int = 15
    # Doctors' credential documents: a separate private folder (never served publicly, never read by the AI)
    doctor_document_dir: str = str(BACKEND_DIR / "storage" / "doctor_documents")
    doctor_document_max_mb: int = 5
    doctor_document_max_files: int = 6

    # Data retention (days) for audit logs; used by the retention job
    audit_retention_days: int = 365

    # Emergency number shown in safety messages
    emergency_number: str = "112"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
