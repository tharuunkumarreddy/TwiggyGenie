from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = f"sqlite:///{(ROOT / 'twiggy.db').as_posix()}"
    data_dir: Path = ROOT / "data" / "raw" / "twiggy_genie_v1"

    @field_validator("database_url")
    @classmethod
    def use_psycopg3(cls, url: str) -> str:
        """Accept Neon's connection string as pasted."""
        return url.replace("postgresql://", "postgresql+psycopg://", 1)


settings = Settings()
