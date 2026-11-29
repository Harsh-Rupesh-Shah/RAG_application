import pytest

from regassist import config
from regassist.config import get_settings


def test_environment_overrides_defaults(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("EMBEDDING_MODEL", "")
    settings = get_settings()
    assert settings.gemini_model == "test-model"
    assert settings.embedding_model == "gemini-embedding-2"
    assert settings.judge_model


def test_missing_secret_stops_with_its_name(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda path: None)  # ignore the real .env
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("MONGODB_URI", "x")
    monkeypatch.delenv("MONGODB_DB_NAME", raising=False)
    with pytest.raises(SystemExit, match="MONGODB_DB_NAME"):
        config.require_settings()
