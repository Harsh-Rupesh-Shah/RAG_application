import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    embedding_model: str
    mongodb_uri: str
    mongodb_db_name: str
    judge_model: str


def get_settings() -> Settings:
    load_dotenv(ROOT / ".env")  # real environment variables win over .env
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite",
        embedding_model=os.getenv("EMBEDDING_MODEL") or "gemini-embedding-2",
        mongodb_uri=os.getenv("MONGODB_URI", ""),
        mongodb_db_name=os.getenv("MONGODB_DB_NAME", ""),
        # a different, stronger model than the one being graded
        judge_model=os.getenv("JUDGE_MODEL") or "gemini-3.8-flash",
    )


def require_settings() -> Settings:
    """Settings for code that talks to the services: stop early if a secret is missing."""
    settings = get_settings()
    # no default database name: a guess could write into another project's database
    needed = ("gemini_api_key", "mongodb_uri", "mongodb_db_name")
    missing = [name.upper() for name in needed if not getattr(settings, name)]
    if missing:
        raise SystemExit(f"Missing in .env: {', '.join(missing)}")
    return settings
