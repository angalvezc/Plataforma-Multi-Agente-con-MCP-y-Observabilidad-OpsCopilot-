import asyncio
import json
from contextlib import asynccontextmanager

import pytest
from fakes import ScriptedLLM
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client

from app.agents.graph import build_graph
from app.agents.model_pool import ModelsUnavailableError
from app.agents.runtime import thread_config
from app.agents.state import Decision, TicketDraft
from app.agents.toolbox import Toolbox
from app.api.turns import ProposalNotPendingError, ThreadBusyError, TurnRunner
from app.db import Ticket, session_scope
from app.main import create_app
from app.mcp_server.server import mcp

pytestmark = pytest.mark.usefixtures("seeded_database")

DRAFT = TicketDraft(title="Revisar 504", description="Pagos falla", priority="high", incident_id=1)
CREATE = Decision(next="create_ticket", task="")
RESPOND = Decision(next="respond", task="")
THREAD = "/api/threads/test"


class FailingLLM(ScriptedLLM):
    """Raises the replies that are exceptions."""

    async def ainvoke(self, messages):
        reply = await super().ainvoke(messages)
        if isinstance(reply, Exception):
            raise reply
        return reply


@asynccontextmanager
async def scripted_graph(llm):
    async with Client(mcp) as client:
        yield build_graph(llm, await Toolbox.create(client), InMemorySaver())


@pytest.fixture
def open_client():
    """Starts the API with a scripted model."""
    clients = []

    def start(*replies) -> TestClient:
        app = create_app(lambda: scripted_graph(FailingLLM(*replies)))
        client = TestClient(app, base_url="http://localhost")
        clients.append(client.__enter__())
        return client

    yield start
    for client in clients:
        client.__exit__(None, None, None)


def events(response) -> list[tuple[str, dict]]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    found = []
    for block in response.text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in fields:
            found.append((fields["event"], json.loads(fields["data"])))
    return found


def saved_tickets() -> int:
    with session_scope() as session:
        return session.query(Ticket).filter_by(title=DRAFT.title).count()


def test_message_streams_progress_and_answer(open_client):
    client = open_client(RESPOND, AIMessage("¡Hola! ¿Qué tal?"))
    found = events(client.post(f"{THREAD}/messages", json={"text": "Hola"}))
    assert found == [
        ("step", {"agent": "orchestrator", "status": "started"}),
        ("step", {"agent": "orchestrator", "status": "finished"}),
        ("step", {"agent": "responder", "status": "started"}),
        ("step", {"agent": "responder", "status": "finished"}),
        ("answer", {"text": "¡Hola! ¿Qué tal?"}),
    ]
    assert client.get(THREAD).json() == {
        "messages": [
            {"role": "user", "text": "Hola"},
            {"role": "assistant", "text": "¡Hola! ¿Qué tal?"},
        ],
        "proposal": None,
        "busy": False,
    }


def test_ticket_is_saved_only_after_approval(open_client):
    client = open_client(CREATE, DRAFT, AIMessage("Creado."))
    kind, proposal = events(client.post(f"{THREAD}/messages", json={"text": "Crea"}))[-1]
    assert (kind, proposal["arguments"]) == ("proposal", DRAFT.model_dump())
    assert client.get(THREAD).json()["proposal"] == proposal
    assert saved_tickets() == 0

    body = {"proposal_id": proposal["id"], "approved": True}
    found = events(client.post(f"{THREAD}/approval", json=body))
    assert dict(found)["ticket_saved"]["ticket"]["title"] == DRAFT.title
    assert found[-1] == ("answer", {"text": "Creado."})
    assert saved_tickets() == 1

    # A double click must not create a second ticket.
    assert client.post(f"{THREAD}/approval", json=body).status_code == 409
    assert saved_tickets() == 1


def test_an_old_proposal_cannot_be_approved(open_client):
    other = DRAFT.model_copy(update={"title": "Otro ticket"})
    client = open_client(CREATE, DRAFT, CREATE, other, AIMessage("No creado."))
    old = events(client.post(f"{THREAD}/messages", json={"text": "Uno"}))[-1][1]
    new = events(client.post(f"{THREAD}/messages", json={"text": "Dos"}))[-1][1]
    body = {"proposal_id": old["id"], "approved": True}
    assert client.post(f"{THREAD}/approval", json=body).status_code == 409
    assert client.get(THREAD).json()["proposal"] == new

    body = {"proposal_id": new["id"], "approved": False, "feedback": "Duplicado"}
    found = events(client.post(f"{THREAD}/approval", json=body))
    assert "ticket_saved" not in dict(found)
    assert saved_tickets() == 0


def test_ticket_saved_is_reported_even_if_the_answer_fails(open_client):
    client = open_client(CREATE, DRAFT, ModelsUnavailableError("Espera un minuto"))
    proposal = events(client.post(f"{THREAD}/messages", json={"text": "Crea"}))[-1][1]
    body = {"proposal_id": proposal["id"], "approved": True}
    found = events(client.post(f"{THREAD}/approval", json=body))
    assert "ticket_saved" in dict(found)
    assert found[-1] == ("error", {"message": "Espera un minuto"})


def test_internal_errors_hide_details_and_free_the_thread(open_client):
    client = open_client(ValueError("clave-secreta"), RESPOND, AIMessage("Ya."))
    response = client.post(f"{THREAD}/messages", json={"text": "Hola"})
    assert events(response)[-1][0] == "error"
    assert "clave-secreta" not in response.text
    found = events(client.post(f"{THREAD}/messages", json={"text": "Otra vez"}))
    assert found[-1] == ("answer", {"text": "Ya."})


@pytest.mark.parametrize(
    "path, body",
    [
        (f"{THREAD}/messages", {"text": "   "}),
        (f"{THREAD}/messages", {"text": "x" * 4001}),
        ("/api/threads/no%20valido/messages", {"text": "Hola"}),
        (f"{THREAD}/approval", {"approved": True}),
    ],
)
def test_invalid_requests_are_rejected(open_client, path, body):
    assert open_client().post(path, json=body).status_code == 422


def test_only_known_hosts_and_origins_are_accepted(open_client):
    client = open_client()
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
    allowed = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers


async def test_turn_finishes_without_a_reader_and_blocks_the_thread_meanwhile():
    gate = asyncio.Event()

    class SlowLLM(ScriptedLLM):
        async def ainvoke(self, messages):
            await gate.wait()
            return await super().ainvoke(messages)

    async with scripted_graph(SlowLLM(RESPOND, AIMessage("Listo."))) as graph:
        runner = TurnRunner(graph)
        await runner.send_message("a", "Hola").aclose()  # The browser goes away.
        assert runner.is_busy("a")
        with pytest.raises(ThreadBusyError):
            runner.send_message("a", "Otro")
        with pytest.raises(ThreadBusyError):
            await runner.answer_proposal("a", "x", True, None)
        with pytest.raises(ProposalNotPendingError):  # Other conversations are not blocked.
            await runner.answer_proposal("b", "x", True, None)
        assert not runner.is_busy("b")

        gate.set()
        await runner.close()
        assert not runner.is_busy("a")
        state = await graph.aget_state(thread_config("a"))
        assert state.values["messages"][-1].text == "Listo."
