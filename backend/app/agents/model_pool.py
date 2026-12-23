"""Spread calls over several models to live within free tier limits and outages."""

import asyncio
import logging
import time
from collections import deque
from collections.abc import Callable, Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60.0
# How long a model that failed goes to the end of the queue.
COOLDOWN_SECONDS = 300.0


class ModelsUnavailableError(RuntimeError):
    """Every model failed with a temporary error."""


class PooledModel:
    """A model with its own quota, because providers limit each model separately."""

    def __init__(self, name: str, llm: BaseChatModel, requests_per_minute: int) -> None:
        self.name = name
        self.llm = llm
        self.cooling_until = 0.0
        self._calls: deque[float] = deque(maxlen=requests_per_minute)

    def quota_wait(self, now: float) -> float:
        """Seconds until another call fits in the last-minute window."""
        if len(self._calls) < (self._calls.maxlen or 0):
            return 0.0
        return max(0.0, self._calls[0] + WINDOW_SECONDS - now)

    def record_call(self, now: float) -> None:
        self._calls.append(now)


class ModelPool:
    """Uses the first model in the list that is available, and the others when it is not.

    Offers the part of the chat model interface that the graph needs.
    """

    def __init__(
        self,
        models: Sequence[PooledModel],
        temporary_errors: tuple[type[Exception], ...],
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Any] = asyncio.sleep,
        prepare: Callable[[BaseChatModel], Runnable] = lambda llm: llm,
    ) -> None:
        self._models = models
        self._temporary_errors = temporary_errors
        self._clock = clock
        self._sleep = sleep
        self._prepare = prepare

    def _with(self, prepare: Callable[[BaseChatModel], Runnable]) -> "ModelPool":
        # The models are shared, and with them their quota and cooldown.
        return ModelPool(
            self._models,
            self._temporary_errors,
            clock=self._clock,
            sleep=self._sleep,
            prepare=prepare,
        )

    def bind_tools(self, tools: list[dict]) -> "ModelPool":
        return self._with(lambda llm: llm.bind_tools(tools))

    def with_structured_output(self, schema: type) -> "ModelPool":
        return self._with(lambda llm: llm.with_structured_output(schema))

    async def ainvoke(self, messages: list) -> Any:
        untried = list(self._models)
        last_error: Exception | None = None
        while untried:
            now = self._clock()
            # min() keeps the configured order when several models are equally available.
            model = min(untried, key=lambda m: (m.cooling_until > now, m.quota_wait(now)))
            wait = model.quota_wait(now)
            if wait > 0:
                logger.warning("Límite por minuto alcanzado; esperando %.0f s", wait)
                await self._sleep(wait)
                continue  # Another call may have taken the slot meanwhile.
            model.record_call(now)
            try:
                return await self._prepare(model.llm).ainvoke(messages)
            except self._temporary_errors as error:
                logger.warning("%s no disponible (%s)", model.name, type(error).__name__)
                model.cooling_until = self._clock() + COOLDOWN_SECONDS
                untried.remove(model)
                last_error = error
        names = ", ".join(model.name for model in self._models)
        raise ModelsUnavailableError(
            f"Ningún modelo responde ahora mismo ({names}). Espera un minuto y repite la pregunta."
        ) from last_error
