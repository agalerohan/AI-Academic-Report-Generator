from pathlib import Path
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AI Academic Report Generator"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api/v1"

    # Database: PostgreSQL in production (e.g. postgresql+psycopg2://user:pass@localhost:5432/reportgen)
    # Defaults to local SQLite inside workspace data/ for zero-config local development
    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'reportgen.db').as_posix()}"

    # Security & JWT (MUST be overridden via environment in production)
    SECRET_KEY: str = "dev-only-change-me-in-production-use-64-char-random-secret"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 12  # 12 hours
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14

    # Default Admin Seed Credentials (dev/first-run bootstrap, override via .env)
    DEFAULT_ADMIN_EMAIL: str = "admin@csmss.edu.in"
    DEFAULT_ADMIN_PASSWORD: str = "Admin@12345"
    DEFAULT_ADMIN_NAME: str = "Department Administrator"

    # Storage
    STORAGE_BACKEND: str = "local"  # "local" | "s3"
    STORAGE_DIR: str = str(BACKEND_DIR / "storage")
    TEMPLATE_SPEC_PATH: str = str(ROOT_DIR / "college_templates" / "template_spec_v1.json")
    TEMPLATE_ASSETS_DIR: str = str(ROOT_DIR / "college_templates" / "assets")
    MAX_UPLOAD_SIZE_MB: int = 50
    S3_BUCKET: str = ""
    S3_REGION: str = ""
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""

    # AI / LLM Configuration (never exposed to frontend)
    LLM_PROVIDER: str = "auto"  # "auto" | "gemini" | "openai" | "openai_compatible" | "deterministic"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    LLM_BASE_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    LLM_TIMEOUT_SECONDS: int = 60

    # Academic Research APIs
    RESEARCH_CONTACT_EMAIL: str = "academic-reports@csmss.edu.in"
    RESEARCH_TIMEOUT_SECONDS: int = 15

    # Document Rendering
    LIBREOFFICE_PATH: str = ""
    PREFER_WORD_COM_ON_WINDOWS: bool = False  # Opt-in; ReportLab/LibreOffice safe & non-blocking by default

    # Rate Limiting
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 180

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    (BACKEND_DIR / "data").mkdir(parents=True, exist_ok=True)
    s.storage_path.mkdir(parents=True, exist_ok=True)
    return s
