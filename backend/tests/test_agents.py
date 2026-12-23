import subprocess
import sys

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from mcp import Client
from sqlalchemy import select

from app.agents.chat import describe_proposal
from app.agents.graph import MAX_STEPS, build_graph
from app.agents.llm import MissingApiKeyError, create_llm
from app.agents.state import Decision, TicketChanges, TicketDraft, new_turn
from app.agents.toolbox import Toolbox
from app.config import BACKEND_DIR, Settings
from app.db import Ticket, session_scope
from app.mcp_server.server import mcp

pytestmark = pytest.mark.usefixtures("seeded_database")

CONFIG = {"configurable": {"thread_id": "test"}}
DRAFT = TicketDraft(title="Revisar 504", description="Pagos falla", priority="high", incident_id=1)


class ScriptedLLM:
    """Returns the scripted replies in order and records what it was asked."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.bound_tools = []

    def bind_tools(self, tools):
        self.bound_tools.append([tool["function"]["name"] for tool in tools])
        return self

    def with_structured_output(self, schema):
        return self

    async def ainvoke(self, messages):
        self.requests.append(messages)
        return self.replies.pop(0)


def tool_call(name: str, **arguments) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": arguments, "id": "1"}])


def tickets(title: str = DRAFT.title) -> list[tuple]:
    with session_scope() as session:
        found = session.scalars(select(Ticket).where(Ticket.title == title))
        return [(t.title, t.description, t.priority, t.incident_id) for t in found]


@pytest.fixture
async def run_graph():
    """Runs one graph input against the real MCP server, connected in memory."""
    saver = InMemorySaver()

    async def run(llm, graph_input, checkpointer=saver):
        async with Client(mcp) as client:
            graph = build_graph(llm, await Toolbox.create(client), checkpointer)
            return await graph.ainvoke(graph_input, CONFIG)

    return run


async def test_consults_incidents_and_answers(run_graph):
    llm = ScriptedLLM(
        Decision(next="incidents", task="Incidentes de payments-api"),
        tool_call("query_incidents", service="payments-api"),
        AIMessage("Incidente 1 crítico"),
        Decision(next="respond", task=""),
        AIMessage("Hay un incidente crítico."),
    )
    result = await run_graph(llm, new_turn("¿Qué pasa con pagos?"))
    assert result["messages"][-1].text == "Hay un incidente crítico."
    assert result["findings"][0]["result"] == "Incidente 1 crítico"
    assert llm.bound_tools == [["query_incidents"]]
    assert "checkout" in llm.requests[2][-1].text  # The agent saw the database rows.
    assert "Incidente 1 crítico" in llm.requests[-1][-1].text  # So did the responder.


async def test_ticket_is_created_only_after_approval(run_graph):
    llm = ScriptedLLM(Decision(next="create_ticket", task=""), DRAFT, AIMessage("Creado."))
    result = await run_graph(llm, new_turn("Crea un ticket"))
    assert result["__interrupt__"][0].value["arguments"] == DRAFT.model_dump()
    assert tickets() == []

    result = await run_graph(llm, Command(resume={"approved": True}))
    assert tickets() == [("Revisar 504", "Pagos falla", "high", 1)]
    assert result["ticket_outcome"].startswith("Ticket creado")
    assert llm.replies == []


@pytest.mark.parametrize(
    "answer", [{"approved": False, "feedback": "Duplicado"}, {"approved": "no"}, {"x": 1}, "sí"]
)
async def test_ticket_is_not_created_without_explicit_approval(run_graph, answer):
    llm = ScriptedLLM(Decision(next="create_ticket", task=""), DRAFT, AIMessage("No creado."))
    await run_graph(llm, new_turn("Crea un ticket"))
    result = await run_graph(llm, Command(resume=answer))
    assert tickets() == []
    assert "rechazó" in result["ticket_outcome"]
    if answer == {"approved": False, "feedback": "Duplicado"}:
        assert "Duplicado" in result["ticket_outcome"]


async def test_pending_approval_survives_a_restart(run_graph, tmp_path):
    path = str(tmp_path / "checkpoints.db")
    async with AsyncSqliteSaver.from_conn_string(path) as saver:
        llm = ScriptedLLM(Decision(next="create_ticket", task=""), DRAFT)
        await run_graph(llm, new_turn("Crea un ticket"), saver)
    async with AsyncSqliteSaver.from_conn_string(path) as saver:
        await run_graph(
            ScriptedLLM(AIMessage("Creado.")), Command(resume={"approved": True}), saver
        )
    assert len(tickets()) == 1


async def test_new_message_discards_the_pending_ticket(run_graph):
    llm = ScriptedLLM(
        Decision(next="create_ticket", task=""),
        DRAFT,
        Decision(next="respond", task=""),
        AIMessage("De acuerdo."),
    )
    await run_graph(llm, new_turn("Crea un ticket"))
    result = await run_graph(llm, new_turn("Déjalo, gracias"))
    assert "__interrupt__" not in result
    assert result["proposal"] is None
    assert tickets() == []


async def test_failed_creation_is_reported(run_graph):
    draft = DRAFT.model_copy(update={"incident_id": 9999})
    llm = ScriptedLLM(Decision(next="create_ticket", task=""), draft, AIMessage("Falló."))
    await run_graph(llm, new_turn("Crea un ticket"))
    result = await run_graph(llm, Command(resume={"approved": True}))
    assert "Incident 9999 does not exist" in result["ticket_outcome"]
    assert result["ticket_outcome"].startswith("Error")


async def test_read_agents_cannot_write(run_graph):
    llm = ScriptedLLM(
        Decision(next="incidents", task="x"),
        tool_call("create_ticket", title=DRAFT.title, description="x"),
        AIMessage("No puedo."),
        Decision(next="respond", task=""),
        AIMessage("Fin."),
    )
    await run_graph(llm, new_turn("Hola"))
    assert tickets() == []
    assert "not allowed" in llm.requests[2][-1].text


async def test_orchestrator_stops_at_the_step_limit(run_graph):
    replies = [Decision(next="incidents", task="x"), AIMessage("nada")] * MAX_STEPS
    llm = ScriptedLLM(*replies, AIMessage("Fin."))
    result = await run_graph(llm, new_turn("Hola"))
    assert result["messages"][-1].text == "Fin."
    assert len(result["findings"]) == MAX_STEPS


async def test_turns_share_messages_but_not_findings(run_graph):
    llm = ScriptedLLM(
        Decision(next="incidents", task="x"),
        AIMessage("hallazgo antiguo"),
        Decision(next="respond", task=""),
        AIMessage("Primera."),
        Decision(next="respond", task=""),
        AIMessage("Segunda."),
    )
    await run_graph(llm, new_turn("Uno"))
    result = await run_graph(llm, new_turn("Dos"))
    assert [m.text for m in result["messages"]] == ["Uno", "Primera.", "Dos", "Segunda."]
    assert isinstance(result["messages"][0], HumanMessage)
    assert result["findings"] == []


@pytest.mark.parametrize("provider", ["gemini", "groq"])
def test_missing_key_is_explained(provider, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(MissingApiKeyError, match=provider.upper()):
        create_llm(Settings(_env_file=None, llm_provider=provider))


def test_agents_do_not_import_the_database_or_the_rag():
    code = (
        "import sys, app.agents.chat; "
        "sys.exit(any(m.startswith(('app.db', 'app.rag', 'app.mcp_server')) for m in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", code], cwd=BACKEND_DIR).returncode == 0


# The graph reads the ticket before drafting, although the model asks to update it directly.
UPDATE_STEPS = (
    Decision(next="update_ticket", task="el 2"),
    AIMessage("Ticket consultado"),
    Decision(next="update_ticket", task=""),
)


def get_ticket(ticket_id: int) -> tuple:
    with session_scope() as session:
        ticket = session.get(Ticket, ticket_id)
        return ticket.title, ticket.priority, ticket.status


async def test_update_shows_real_values_and_waits_for_approval(run_graph):
    before = get_ticket(2)
    # The title is the one it already has, so it is not a change.
    changes = TicketChanges(ticket_id=2, title=before[0], priority="urgent", status="closed")
    llm = ScriptedLLM(*UPDATE_STEPS, changes, AIMessage("Hecho."))
    result = await run_graph(llm, new_turn("Cierra el ticket 2 y ponlo urgente"))
    proposal = result["__interrupt__"][0].value
    assert proposal["arguments"] == {"ticket_id": 2, "priority": "urgent", "status": "closed"}
    text = describe_proposal(proposal)
    assert result["findings"][0]["agent"] == "tickets"
    assert "Prioridad: low -> urgent" in text
    assert "Estado: open -> closed" in text
    assert get_ticket(2) == before

    result = await run_graph(llm, Command(resume={"approved": True}))
    assert get_ticket(2) == (before[0], "urgent", "closed")
    assert result["ticket_outcome"].startswith("Ticket actualizado")


async def test_rejected_update_changes_nothing(run_graph):
    before = get_ticket(2)
    changes = TicketChanges(ticket_id=2, status="closed")
    llm = ScriptedLLM(*UPDATE_STEPS, changes, AIMessage("Vale."))
    await run_graph(llm, new_turn("Cierra el ticket 2"))
    await run_graph(llm, Command(resume={"approved": False}))
    assert get_ticket(2) == before


@pytest.mark.parametrize(
    "changes, outcome",
    [
        (TicketChanges(ticket_id=99, status="closed"), "no existe"),
        (TicketChanges(ticket_id=2, status="open"), "ya tiene esos valores"),
    ],
)
async def test_update_without_effect_does_not_ask_for_approval(run_graph, changes, outcome):
    llm = ScriptedLLM(*UPDATE_STEPS, changes, AIMessage("Fin."))
    result = await run_graph(llm, new_turn("Cambia el ticket"))
    assert "__interrupt__" not in result
    assert outcome in result["ticket_outcome"]


async def test_tickets_agent_can_only_read(run_graph):
    llm = ScriptedLLM(
        Decision(next="tickets", task="Cerrar el 2"),
        tool_call("update_ticket", ticket_id=2, status="closed"),
        AIMessage("No puedo."),
        Decision(next="respond", task=""),
        AIMessage("Fin."),
    )
    before = get_ticket(2)
    await run_graph(llm, new_turn("Hola"))
    assert llm.bound_tools == [["query_tickets"]]
    assert get_ticket(2) == before
