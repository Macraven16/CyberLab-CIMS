import os


def _bool(v: str | None, default: bool = False) -> bool:
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


class Settings:
    TEST_MODE: bool = _bool(os.getenv("TEST_MODE"), False)
    DATABASE_URL: str = os.getenv("DATABASE_URL", "postgresql://cims_app:cims_app_local@localhost:5432/cyberlab")
    OWNER_DATABASE_URL: str = os.getenv("OWNER_DATABASE_URL", "postgresql://cims_owner:cims_owner_local@localhost:5432/cyberlab")
    APP_DB_PASSWORD: str = os.getenv("APP_DB_PASSWORD", "cims_app_local")
    JWT_SECRET: str = os.getenv("JWT_SECRET", "local-dev-only-change-me")
    JWT_HOURS: int = int(os.getenv("JWT_HOURS", "12"))
    STORAGE_BACKEND: str = os.getenv("STORAGE_BACKEND", "filesystem")  # minio | filesystem
    FS_STORE_PATH: str = os.getenv("FS_STORE_PATH", "./local_evidence_store")
    MINIO_ENDPOINT: str = os.getenv("MINIO_ENDPOINT", "localhost:9000")
    MINIO_ACCESS_KEY: str = os.getenv("MINIO_ACCESS_KEY", "cimsminio")
    MINIO_SECRET_KEY: str = os.getenv("MINIO_SECRET_KEY", "cimsminio-local")
    MINIO_BUCKET: str = os.getenv("MINIO_BUCKET", "evidence")
    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "100"))
    BRAND_ORG: str = os.getenv("BRAND_ORG", "Ghana Police Service")
    BRAND_UNIT: str = os.getenv("BRAND_UNIT", "Cybercrime Unit — Digital Forensics Laboratory")
    BRAND_SHORT: str = os.getenv("BRAND_SHORT", "GPS Cybercrime Lab")
    BRAND_REF_PREFIX: str = os.getenv("BRAND_REF_PREFIX", "GPS-CCU")
    BRAND_CLASSIFICATION: str = os.getenv("BRAND_CLASSIFICATION", "RESTRICTED — LAW ENFORCEMENT SENSITIVE")
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "http://localhost:3000").rstrip("/")
    BRAND_LOGO_PATH: str = os.getenv("BRAND_LOGO_PATH", "")
    CORS_ORIGINS: list[str] = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")


settings = Settings()
