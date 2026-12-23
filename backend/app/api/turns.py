import asyncio
import logging
from collections.abc import AsyncIterator

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from app.agents.model_pool import ModelsUnavailableError
from app.agents.runtime import Event, pending_proposal, run_events, thread_config
from app.agents.state import new_turn

logger = logging.getLogger(__name__)

SHUTDOWN_SECONDS = 10


class ThreadBusyError(RuntimeError):
    """The conversation is still processing a previous request."""


class ProposalNotPendingError(RuntimeError):
    """There is no proposal waiting, or it is not the one that the user saw."""


class TurnRunner:
    """Runs one turn at a time per conversation.

    Each turn is a task of its own. If the browser disconnects, the turn still finishes, and the
    result can be read from the conversation.
    """

    def __init__(self, graph: CompiledStateGraph) -> None:
        self._graph = graph
        self._busy: set[str] = set()
        self._tasks: set[asyncio.Task] = set()

    def is_busy(self, thread_id: str) -> bool:
        return thread_id in self._busy

    def send_message(self, thread_id: str, text: str) -> AsyncIterator[Event]:
        self._reserve(thread_id)
        return self._start(thread_id, new_turn(text))

    async def answer_proposal(
        self, thread_id: str, proposal_id: str, approved: bool, feedback: str | None
    ) -> AsyncIterator[Event]:
        self._reserve(thread_id)
        try:
            state = await self._graph.aget_state(thread_config(thread_id))
            proposal = pending_proposal(state)
            if proposal is None or proposal["id"] != proposal_id:
                raise ProposalNotPendingError
        except BaseException:
            self._busy.discard(thread_id)
            raise
        answer = {"approved": approved, "feedback": feedback}
        return self._start(thread_id, Command(resume=answer))

    async def close(self) -> None:
        """Let the running turns finish, so no write is cut halfway."""
        if self._tasks:
            _, unfinished = await asyncio.wait(self._tasks, timeout=SHUTDOWN_SECONDS)
            for task in unfinished:
                task.cancel()
            await asyncio.gather(*unfinished, return_exceptions=True)

    def _reserve(self, thread_id: str) -> None:
        if thread_id in self._busy:
            raise ThreadBusyError
        self._busy.add(thread_id)

    def _start(self, thread_id: str, graph_input: object) -> AsyncIterator[Event]:
        queue: asyncio.Queue[Event | None] = asyncio.Queue()
        task = asyncio.create_task(self._run(thread_id, graph_input, queue))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return self._read(queue)

    async def _run(self, thread_id: str, graph_input: object, queue: asyncio.Queue) -> None:
        try:
            async for event in run_events(self._graph, thread_id, graph_input):
                queue.put_nowait(event)
        except ModelsUnavailableError as error:
            queue.put_nowait(Event("error", {"message": str(error)}))
        except Exception:
            # The details stay in the log: they may include internal data.
            logger.exception("Turn failed in thread %s", thread_id)
            message = "Se ha producido un error interno. Revisa el registro del servidor."
            queue.put_nowait(Event("error", {"message": message}))
        finally:
            self._busy.discard(thread_id)
            queue.put_nowait(None)

    @staticmethod
    async def _read(queue: asyncio.Queue) -> AsyncIterator[Event]:
        while (event := await queue.get()) is not None:
            yield event
