from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AnyMessage, HumanMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class Finding(TypedDict):
    agent: str
    task: str
    result: str


class Proposal(TypedDict):
    """Write operation waiting for the user's approval."""

    action: Literal["create_ticket", "update_ticket"]
    arguments: dict
    current: dict | None
    """Ticket as it is in the database, when updating it."""


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    """Conversation with the user. The rest of the state only lasts one turn."""
    findings: list[Finding]
    steps: int
    task: str
    proposal: Proposal | None
    ticket_outcome: str | None
    saved_ticket: dict | None


def new_turn(text: str) -> AgentState:
    """Graph input for a user message. Drops any proposal still waiting for approval."""
    return {
        "messages": [HumanMessage(text)],
        "findings": [],
        "steps": 0,
        "task": "",
        "proposal": None,
        "ticket_outcome": None,
        "saved_ticket": None,
    }


class Decision(BaseModel):
    """Next step chosen by the orchestrator."""

    next: Literal["incidents", "docs", "tickets", "create_ticket", "update_ticket", "respond"] = (
        Field(description="Agent that acts next, or 'respond' to answer the user")
    )
    task: str = Field(description="Precise and self-contained instruction for that agent")


class TicketDraft(BaseModel):
    """Support ticket proposed to the user."""

    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=1, description="Problem, evidence and proposed steps")
    priority: Literal["low", "medium", "high", "urgent"]
    incident_id: int | None = Field(
        default=None, description="Id of an incident seen in the findings, or null"
    )


class TicketChanges(BaseModel):
    """Changes proposed for an existing ticket. Null means that the field stays the same."""

    ticket_id: int = Field(description="Id of the ticket to change")
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(
        default=None, min_length=1, description="Full new text: it replaces the current one"
    )
    priority: Literal["low", "medium", "high", "urgent"] | None = None
    status: Literal["open", "in_progress", "closed"] | None = None
    incident_id: int | None = Field(default=None, description="Incident to link to the ticket")
