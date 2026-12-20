"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime settings for NearGuard AI backend."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NearGuard AI"
    app_env: str = "development"
    local_demo_mode: bool = True
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    secret_key: str = "dev-local-only-secret-change-in-production"
    access_token_expire_minutes: int = 480
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'nearguard.db').as_posix()}"
    storage_dir: str = str(BACKEND_DIR / "data" / "storage")
    simulation_output_dir: str = str(BACKEND_DIR / "data" / "simulations")

    upload_max_mb: int = 250
    retention_days: int = 30

    yolo_model_path: str = str(BACKEND_DIR / "models" / "yolov8n.pt")
    yolo_confidence_default: float = 0.35

    sumo_home: str = ""

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_postgres_url(cls, value: str) -> str:
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql+psycopg2://" + value[len("postgres://") :]
            if value.startswith("postgresql://"):
                return "postgresql+psycopg2://" + value[len("postgresql://") :]
        return value

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_dir)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def simulation_path(self) -> Path:
        p = Path(self.simulation_output_dir)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def model_path(self) -> Path:
        p = Path(self.yolo_model_path)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def ensure_directories(self) -> None:
        (BACKEND_DIR / "data").mkdir(parents=True, exist_ok=True)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        (self.storage_path / "videos").mkdir(parents=True, exist_ok=True)
        (self.storage_path / "evidence").mkdir(parents=True, exist_ok=True)
        (self.storage_path / "reports").mkdir(parents=True, exist_ok=True)
        (self.storage_path / "annotated").mkdir(parents=True, exist_ok=True)
        self.simulation_path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
