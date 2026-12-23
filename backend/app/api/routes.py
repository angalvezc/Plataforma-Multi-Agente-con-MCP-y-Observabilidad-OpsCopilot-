from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, StringConstraints

from app.agents.runtime import Event, pending_proposal, thread_config
from app.api.turns import ProposalNotPendingError, ThreadBusyError, TurnRunner

router = APIRouter(prefix="/api")

ThreadId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class MessageIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class ApprovalIn(BaseModel):
    proposal_id: str
    approved: bool
    feedback: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class MessageOut(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class ProposalOut(BaseModel):
    id: str
    action: Literal["create_ticket", "update_ticket"]
    arguments: dict
    current: dict | None


class ThreadOut(BaseModel):
    messages: list[MessageOut]
    proposal: ProposalOut | None
    busy: bool


def get_runner(request: Request) -> TurnRunner:
    return request.app.state.runner


Runner = Annotated[TurnRunner, Depends(get_runner)]


# The turns start in dependencies: once the stream begins, it is too late for an error status.
# They must be async, because sync dependencies run in a thread without an event loop.
async def start_message(
    thread_id: ThreadId, body: MessageIn, runner: Runner
) -> AsyncIterator[Event]:
    try:
        return runner.send_message(thread_id, body.text)
    except ThreadBusyError:
        raise HTTPException(409, "La conversación todavía está procesando un mensaje") from None


async def start_approval(
    thread_id: ThreadId, body: ApprovalIn, runner: Runner
) -> AsyncIterator[Event]:
    try:
        return await runner.answer_proposal(
            thread_id, body.proposal_id, body.approved, body.feedback
        )
    except ThreadBusyError:
        raise HTTPException(409, "La conversación todavía está procesando un mensaje") from None
    except ProposalNotPendingError:
        raise HTTPException(409, "Esa propuesta ya no está pendiente") from None


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/threads/{thread_id}")
async def read_thread(thread_id: ThreadId, request: Request, runner: Runner) -> ThreadOut:
    """Conversation so far. Lets the interface recover after reloading the page."""
    state = await request.app.state.graph.aget_state(thread_config(thread_id))
    return ThreadOut(
        messages=[
            MessageOut(
                role="user" if isinstance(message, HumanMessage) else "assistant",
                text=message.text,
            )
            for message in state.values.get("messages", [])
        ],
        proposal=pending_proposal(state),
        busy=runner.is_busy(thread_id),
    )


@router.post("/threads/{thread_id}/messages", response_class=EventSourceResponse)
async def send_message(
    events: Annotated[AsyncIterator[Event], Depends(start_message)],
) -> AsyncIterator[ServerSentEvent]:
    """Send a message. Events: step, proposal, answer, error. Drops a pending proposal."""
    async for event in events:
        yield ServerSentEvent(event=event.type, data=event.data)


@router.post("/threads/{thread_id}/approval", response_class=EventSourceResponse)
async def answer_proposal(
    events: Annotated[AsyncIterator[Event], Depends(start_approval)],
) -> AsyncIterator[ServerSentEvent]:
    """Approve or reject the pending proposal. Events: step, ticket_saved, answer, error."""
    async for event in events:
        yield ServerSentEvent(event=event.type, data=event.data)
