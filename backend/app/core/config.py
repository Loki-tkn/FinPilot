"""Environment-driven application settings.

Values are read once at import time. Tests override ``DATABASE_URL`` and
``SEED_ON_STARTUP`` before importing the app.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


def _load_env_file() -> None:
    """Load ``backend/.env`` without overriding real environment variables."""
    path = Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return int(raw)


def _str(name: str, default: str) -> str:
    raw = os.getenv(name)
    return raw if raw is not None else default


DEFAULT_JWT_SECRET = "finpilot-local-dev-secret-change-me"


def validate_production_settings(cfg: "Settings") -> None:
    """Refuse to run in production with the default or missing JWT secret."""
    if cfg.is_production and (
        not cfg.jwt_secret or cfg.jwt_secret == DEFAULT_JWT_SECRET or len(cfg.jwt_secret) < 16
    ):
        raise RuntimeError(
            "JWT_SECRET không được để giá trị mặc định hoặc quá ngắn khi APP_ENV=production."
        )


@dataclass(frozen=True)
class Settings:
    app_name: str
    environment: str
    api_prefix: str
    database_url: str
    jwt_secret: str
    jwt_algorithm: str
    access_token_minutes: int
    cors_origins: tuple[str, ...]
    seed_on_startup: bool
    demo_email: str
    demo_password: str
    gemini_api_key: str
    gemini_model: str
    gemini_timeout_seconds: int
    ai_max_history_messages: int
    ai_max_output_tokens: int
    ai_rate_limit_per_hour: int
    coach_max_message_chars: int
    max_upload_bytes: int
    # Local OCR (Tesseract). Empty values mean "auto-detect".
    tesseract_cmd: str = ""
    tessdata_dir: str = ""
    ocr_languages: str = "vie+eng"
    ocr_timeout_seconds: int = 40
    # Receipt OCR engine: "paddle" (PaddleOCR, primary) or "tesseract" (fallback/legacy).
    ocr_engine: str = "paddle"
    # Use Tesseract when PaddleOCR is not installed (e.g. Python 3.14 without paddlepaddle).
    ocr_fallback_tesseract: bool = True
    # Official PaddleOCR models, downloaded automatically on first use. PP-OCRv6 recognises
    # 50 languages in one model, including Vietnamese and English.
    paddle_det_model: str = "PP-OCRv6_small_det"
    paddle_rec_model: str = "PP-OCRv6_small_rec"
    paddle_device: str = "cpu"
    paddle_enable_mkldnn: bool = True
    paddle_cpu_threads: int = 0  # 0 = library default
    # Where model weights are cached (PADDLE_PDX_CACHE_HOME). Empty = ~/.paddlex.
    paddle_model_dir: str = ""
    # Load the models in the background at startup so the first scan is not slow.
    paddle_preload: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    origins = tuple(
        origin.strip()
        for origin in _str(
            "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
        ).split(",")
        if origin.strip()
    )
    return Settings(
        app_name="FinPilot API",
        environment=_str("APP_ENV", "development"),
        api_prefix=_str("API_PREFIX", "/api"),
        database_url=_str(
            "DATABASE_URL",
            "postgresql+psycopg://postgres:postgres@localhost:5432/finpilot",
        ),
        jwt_secret=_str("JWT_SECRET", DEFAULT_JWT_SECRET),
        jwt_algorithm=_str("JWT_ALGORITHM", "HS256"),
        access_token_minutes=_int("ACCESS_TOKEN_MINUTES", 60 * 24 * 7),
        cors_origins=origins or ("http://localhost:3000",),
        seed_on_startup=_bool("SEED_ON_STARTUP", True),
        demo_email=_str("DEMO_EMAIL", "demo@finpilot.vn").lower(),
        demo_password=_str("DEMO_PASSWORD", "finpilot2026"),
        gemini_api_key=_str("GEMINI_API_KEY", "").strip(),
        gemini_model=_str("GEMINI_MODEL", "gemini-2.5-flash"),
        gemini_timeout_seconds=_int("GEMINI_TIMEOUT_SECONDS", 30),
        ai_max_history_messages=_int("AI_MAX_HISTORY_MESSAGES", 16),
        ai_max_output_tokens=_int("AI_MAX_OUTPUT_TOKENS", 900),
        ai_rate_limit_per_hour=_int("AI_RATE_LIMIT_PER_HOUR", 40),
        coach_max_message_chars=_int("COACH_MAX_MESSAGE_CHARS", 2000),
        max_upload_bytes=_int("MAX_UPLOAD_BYTES", 8 * 1024 * 1024),
        tesseract_cmd=_str("TESSERACT_CMD", "").strip(),
        tessdata_dir=_str("TESSDATA_DIR", "").strip(),
        ocr_languages=_str("OCR_LANGUAGES", "vie+eng").strip() or "vie+eng",
        ocr_timeout_seconds=_int("OCR_TIMEOUT_SECONDS", 40),
        ocr_engine=(_str("OCR_ENGINE", "paddle").strip().lower() or "paddle"),
        ocr_fallback_tesseract=_bool("OCR_FALLBACK_TESSERACT", True),
        paddle_det_model=_str("PADDLE_OCR_DET_MODEL", "PP-OCRv6_small_det").strip() or "PP-OCRv6_small_det",
        paddle_rec_model=_str("PADDLE_OCR_REC_MODEL", "PP-OCRv6_small_rec").strip() or "PP-OCRv6_small_rec",
        paddle_device=_str("PADDLE_OCR_DEVICE", "cpu").strip() or "cpu",
        paddle_enable_mkldnn=_bool("PADDLE_OCR_ENABLE_MKLDNN", True),
        paddle_cpu_threads=_int("PADDLE_OCR_CPU_THREADS", 0),
        paddle_model_dir=_str("PADDLE_OCR_MODEL_DIR", "").strip(),
        paddle_preload=_bool("PADDLE_OCR_PRELOAD", True),
    )


settings = get_settings()
