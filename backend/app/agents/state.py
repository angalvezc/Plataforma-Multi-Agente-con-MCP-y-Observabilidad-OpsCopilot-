from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AnyMessage, HumanMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class Finding(TypedDict):
    agent: str
    task: str
    result: str


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    """Conversation with the user. The rest of the state only lasts one turn."""
    findings: list[Finding]
    steps: int
    task: str
    draft: dict | None
    ticket_outcome: str | None


def new_turn(text: str) -> AgentState:
    """Graph input for a user message. Drops any ticket still waiting for approval."""
    return {
        "messages": [HumanMessage(text)],
        "findings": [],
        "steps": 0,
        "task": "",
        "draft": None,
        "ticket_outcome": None,
    }


class Decision(BaseModel):
    """Next step chosen by the orchestrator."""

    next: Literal["incidents", "docs", "ticket", "respond"] = Field(
        description="Agent that acts next, or 'respond' to answer the user"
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
