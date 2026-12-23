import pytest

from app.config import get_settings
from app.db import get_engine
from app.db.seed import seed


@pytest.fixture
def database(tmp_path, monkeypatch):
    """Empty temporary database, isolated from backend/data."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_engine().dispose()
    get_engine.cache_clear()
    get_settings.cache_clear()


@pytest.fixture
def seeded_database(database):
    assert seed()
