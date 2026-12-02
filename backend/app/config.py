"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    """Typed application settings backed by environment variables or .env file."""

    app_name: str = "MatchMind AI – Intelligent Job Matching & Recruitment Assistant"
    app_version: str = "1.0.0"

    # Gemini API configuration (never hardcode keys)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Database configuration
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'matchmind.db').as_posix()}"

    # Embeddings configuration
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384

    # Default ranking weights (must be non-negative; normalized at runtime)
    default_semantic_weight: float = 0.45
    default_skills_weight: float = 0.30
    default_experience_weight: float = 0.15
    default_location_weight: float = 0.10

    # Resume upload safety limits
    max_resume_bytes: int = 5 * 1024 * 1024  # 5 MB

    # CORS & Logging
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # Sample data path
    sample_jobs_csv: str = str(DATA_DIR / "sample_jobs.csv")
    evaluation_dataset_path: str = str(DATA_DIR / "evaluation_dataset.json")

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def has_gemini_key(self) -> bool:
        key = (self.gemini_api_key or "").strip()
        return bool(key) and "your_" not in key.lower() and "placeholder" not in key.lower()


@lru_cache()
def get_settings() -> Settings:
    return Settings()
