"""
FoodieAI – Application Configuration
Handles dev / production / testing environments.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # ── Core ──────────────────────────────────────────────────────────────────
    SECRET_KEY: str = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
    MAX_CONTENT_LENGTH: int = 16 * 1024 * 1024  # 16 MB

    # ── Database ───────────────────────────────────────────────────────────────
    SQLALCHEMY_DATABASE_URI: str = os.environ.get(
        "DATABASE_URL", "sqlite:///foodieai.db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    SQLALCHEMY_ECHO: bool = False

    # ── AI / Groq ──────────────────────────────────────────────────────────────
    GROQ_API_KEY: str = os.environ.get("GROQ_API_KEY", "")
    SPOONACULAR_API_KEY: str = os.environ.get("SPOONACULAR_API_KEY", "")
    GROQ_MODEL: str = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
    GROQ_TIMEOUT: int = int(os.environ.get("GROQ_TIMEOUT", "30"))
    GROQ_MAX_RETRIES: int = int(os.environ.get("GROQ_MAX_RETRIES", "3"))
    GROQ_MAX_TOKENS: int = int(os.environ.get("GROQ_MAX_TOKENS", "1024"))
    GROQ_TEMPERATURE: float = float(os.environ.get("GROQ_TEMPERATURE", "0.7"))

    # ── CORS ───────────────────────────────────────────────────────────────────
    CORS_ORIGINS: list = os.environ.get(
        "CORS_ORIGINS", "http://localhost:5173,http://localhost:3000"
    ).split(",")

    # ── Rate Limiting ──────────────────────────────────────────────────────────
    RATELIMIT_ENABLED: bool = os.environ.get("RATELIMIT_ENABLED", "true").lower() == "true"
    RATELIMIT_DEFAULT: str = os.environ.get("RATELIMIT_DEFAULT", "200 per minute")
    RATELIMIT_CHAT: str = os.environ.get("RATELIMIT_CHAT", "30 per minute")
    RATELIMIT_STORAGE_URI: str = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")

    # ── Session ────────────────────────────────────────────────────────────────
    SESSION_CONTEXT_LIMIT: int = int(os.environ.get("SESSION_CONTEXT_LIMIT", "20"))

    # ── Firebase ───────────────────────────────────────────────────────────────
    FIREBASE_PROJECT_ID: str = os.environ.get("FIREBASE_PROJECT_ID", "")

    # ── Logging ────────────────────────────────────────────────────────────────
    LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")


class DevelopmentConfig(Config):
    DEBUG: bool = True
    SQLALCHEMY_ECHO: bool = False  # set True to debug SQL


class ProductionConfig(Config):
    DEBUG: bool = False
    SQLALCHEMY_ECHO: bool = False


class TestingConfig(Config):
    TESTING: bool = True
    DEBUG: bool = True
    SQLALCHEMY_DATABASE_URI: str = "sqlite:///:memory:"
    RATELIMIT_ENABLED: bool = False
    GROQ_API_KEY: str = "test-key"
    WTF_CSRF_ENABLED: bool = False


config: dict = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}
