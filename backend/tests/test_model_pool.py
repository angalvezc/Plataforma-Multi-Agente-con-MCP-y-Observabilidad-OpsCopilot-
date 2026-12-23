import pytest
from langchain_core.exceptions import ModelAPIError, ModelRateLimitError

from app.agents.llm import TEMPORARY_ERRORS, create_llm
from app.agents.model_pool import (
    COOLDOWN_SECONDS,
    ModelPool,
    ModelsUnavailableError,
    PooledModel,
)
from app.config import Settings


class FakeTime:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeModel:
    """Answers with its name, or raises the error it has been given."""

    def __init__(self, name: str, error: Exception | None = None):
        self.name = name
        self.error = error
        self.calls = 0

    def bind_tools(self, tools):
        return self

    def with_structured_output(self, schema):
        return self

    async def ainvoke(self, messages):
        self.calls += 1
        if self.error:
            raise self.error
        return self.name


@pytest.fixture
def fake_time():
    return FakeTime()


def make_pool(fake_time, *models: FakeModel, limit: int = 100) -> ModelPool:
    return ModelPool(
        [PooledModel(model.name, model, limit) for model in models],
        TEMPORARY_ERRORS,
        clock=fake_time.clock,
        sleep=fake_time.sleep,
    )


@pytest.mark.parametrize("error", [ModelAPIError("503"), ModelRateLimitError("429")])
async def test_moves_to_the_next_model_and_returns_after_the_cooldown(fake_time, error):
    main, backup = FakeModel("main", error), FakeModel("backup")
    pool = make_pool(fake_time, main, backup)
    assert await pool.ainvoke([]) == "backup"
    assert await pool.bind_tools([]).ainvoke([]) == "backup"
    assert main.calls == 1  # The failure is remembered, also with tools bound.

    main.error = None
    fake_time.now += COOLDOWN_SECONDS
    assert await pool.ainvoke([]) == "main"


async def test_other_errors_are_not_hidden(fake_time):
    backup = FakeModel("backup")
    pool = make_pool(fake_time, FakeModel("main", ValueError("invalid key")), backup)
    with pytest.raises(ValueError, match="invalid key"):
        await pool.ainvoke([])
    assert backup.calls == 0


async def test_each_model_is_tried_once_when_all_fail(fake_time):
    models = [FakeModel(name, ModelAPIError("503")) for name in ("a", "b")]
    pool = make_pool(fake_time, *models)
    with pytest.raises(ModelsUnavailableError, match="a, b"):
        await pool.ainvoke([])
    assert [model.calls for model in models] == [1, 1]

    models[0].error = None  # A cooling model is still better than giving up.
    assert await pool.ainvoke([]) == "a"


async def test_uses_the_other_quota_before_waiting(fake_time):
    pool = make_pool(fake_time, FakeModel("main"), FakeModel("backup"), limit=2)
    assert [await pool.ainvoke([]) for _ in range(4)] == ["main", "main", "backup", "backup"]
    assert fake_time.sleeps == []
    assert await pool.ainvoke([]) == "main"
    assert fake_time.sleeps == [60.0]


async def test_never_exceeds_the_limit_in_any_minute(fake_time):
    pool = make_pool(fake_time, FakeModel("main"), limit=3)
    times = []
    for _ in range(10):
        await pool.ainvoke([])
        times.append(fake_time.now)
        fake_time.now += 7
    assert all(later - earlier >= 60 for earlier, later in zip(times, times[3:], strict=False))


def test_fallback_models_are_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "a")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "b, a,")
    settings = Settings(_env_file=None, llm_provider="gemini", gemini_api_key="x")
    assert settings.gemini_fallback_models == ["b", "a"]
    assert [model.name for model in create_llm(settings)._models] == ["a", "b"]
