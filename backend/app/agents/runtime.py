"""What the terminal chat and the API share: opening the graph and following a run."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Literal

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import StateSnapshot

from app.agents.graph import build_graph
from app.agents.llm import create_llm
from app.agents.toolbox import open_toolbox
from app.config import get_settings
from app.observability import setup_tracing


@dataclass(frozen=True)
class Event:
    type: Literal["step", "ticket_saved", "proposal", "answer", "error"]
    data: dict[str, Any]


@asynccontextmanager
async def open_graph() -> AsyncIterator[CompiledStateGraph]:
    settings = get_settings()
    llm = create_llm(settings)
    setup_tracing()
    async with (
        AsyncSqliteSaver.from_conn_string(str(settings.checkpoints_path)) as checkpointer,
        open_toolbox() as toolbox,
    ):
        yield build_graph(llm, toolbox, checkpointer)


def thread_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def pending_proposal(state: StateSnapshot) -> dict | None:
    """Proposal waiting for approval, with the id that identifies it."""
    if not state.interrupts:
        return None
    interrupt = state.interrupts[0]
    return {"id": interrupt.id, **interrupt.value}


async def run_events(
    graph: CompiledStateGraph, thread_id: str, graph_input: Any
) -> AsyncIterator[Event]:
    """Run the graph until it answers or needs an approval, reporting the progress."""
    config = thread_config(thread_id)
    async for mode, chunk in graph.astream(graph_input, config, stream_mode=["tasks", "updates"]):
        if mode == "tasks":
            if "input" in chunk and chunk["name"] != "approval":
                yield Event("step", {"agent": chunk["name"], "status": "started"})
            continue
        for node, values in chunk.items():
            if node in ("approval", "__interrupt__"):
                continue
            yield Event("step", {"agent": node, "status": "finished"})
            if node == "apply_proposal" and values["saved_ticket"]:
                # Reported now: the answer that follows could still fail.
                yield Event("ticket_saved", {"ticket": values["saved_ticket"]})
            elif node == "responder":
                yield Event("answer", {"text": values["messages"][-1].text})
    proposal = pending_proposal(await graph.aget_state(config))
    if proposal:
        yield Event("proposal", proposal)
