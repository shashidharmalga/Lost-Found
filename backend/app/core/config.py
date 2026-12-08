from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "LostAndFoundAI"
    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database
    DATABASE_URL: str = "postgresql+psycopg://lostfound:lostfound_dev_password@127.0.0.1:5433/lostfound"

    # Redis & Celery
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    CELERY_BROKER_URL: str = "redis://127.0.0.1:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://127.0.0.1:6379/1"
    CELERY_TASK_MAX_RETRIES: int = 3
    CELERY_TASK_RETRY_BACKOFF_SECONDS: int = 30
    CELERY_TASK_ALWAYS_EAGER: bool = False

    # Auth & Security
    JWT_SECRET: str = Field(..., min_length=16)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 10080
    RATE_LIMIT_AUTH_REQUESTS: int = 30
    RATE_LIMIT_AUTH_WINDOW_SECONDS: int = 60

    # Storage
    STORAGE_PROVIDER: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_PATH: str = str(ROOT_DIR / "storage_data")
    STORAGE_BUCKET: str = "lost-and-found-media"
    STORAGE_ENDPOINT: str | None = None
    STORAGE_REGION: str = "us-east-1"
    STORAGE_ACCESS_KEY: str | None = None
    STORAGE_SECRET_KEY: str | None = None
    STORAGE_SIGNED_URL_EXPIRE_SECONDS: int = 900

    # Uploads
    MAX_IMAGE_SIZE_BYTES: int = 10 * 1024 * 1024
    MAX_IMAGES_PER_REPORT: int = 5
    MAX_EVIDENCE_FILES_PER_CLAIM: int = 5
    ALLOWED_IMAGE_MIME_TYPES: str = "image/jpeg,image/png,image/webp"

    # AI Runtime
    AI_DEVICE: Literal["auto", "cuda", "cpu"] = "auto"
    CLIP_MODEL: str = "openai/clip-vit-base-patch32"
    CLIP_MODEL_VERSION: str = "patch32-v1"
    TEXT_EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    TEXT_EMBEDDING_MODEL_VERSION: str = "minilm-l6-v2"
    YOLO_MODEL: str = "yolo11n.pt"
    YOLO_CONFIDENCE_THRESHOLD: float = 0.25
    ENABLE_IMAGE_CAPTIONING: bool = False
    CAPTION_MODEL: str = "Salesforce/blip-image-captioning-base"
    MODEL_CACHE_DIR: str = str(ROOT_DIR / "model_cache")

    # Matching & Scoring Weights
    WEIGHT_IMAGE_SIMILARITY: float = 0.40
    WEIGHT_TEXT_SIMILARITY: float = 0.25
    WEIGHT_LOCATION_COMPATIBILITY: float = 0.15
    WEIGHT_CATEGORY_COMPATIBILITY: float = 0.10
    WEIGHT_DATE_COMPATIBILITY: float = 0.10

    THRESHOLD_STRONG_MATCH: float = 85.0
    THRESHOLD_POSSIBLE_MATCH: float = 70.0
    THRESHOLD_WEAK_MATCH: float = 50.0

    CANDIDATE_VECTOR_TOP_K: int = 30
    CANDIDATE_TIME_WINDOW_DAYS: int = 90
    MAX_SAVED_MATCHES_PER_REPORT: int = 15

    # Optional SMTP Notifications
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM_EMAIL: str | None = None
    SMTP_USE_TLS: bool = True

    # Configurable Map / Geocoding Provider (OpenStreetMap Nominatim by default)
    MAP_GEOCODER_URL: str = "https://nominatim.openstreetmap.org"
    MAP_GEOCODER_USER_AGENT: str = "RecoverGridLostAndFound/1.0"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_mime_types_set(self) -> set[str]:
        return {m.strip().lower() for m in self.ALLOWED_IMAGE_MIME_TYPES.split(",") if m.strip()}

    @model_validator(mode="after")
    def validate_weights_and_urls(self) -> "Settings":
        if self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len("postgres://") :]
        elif self.DATABASE_URL.startswith("postgresql://"):
            self.DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len("postgresql://") :]

        total = (
            self.WEIGHT_IMAGE_SIMILARITY
            + self.WEIGHT_TEXT_SIMILARITY
            + self.WEIGHT_LOCATION_COMPATIBILITY
            + self.WEIGHT_CATEGORY_COMPATIBILITY
            + self.WEIGHT_DATE_COMPATIBILITY
        )
        if abs(total - 1.0) > 1e-4:
            raise ValueError(f"Scoring weights must sum to 1.0, got {total:.4f}")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
