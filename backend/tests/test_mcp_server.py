import pytest
from mcp import Client
from sqlalchemy import func, select

from app.db import Ticket, session_scope
from app.mcp_server.server import mcp

pytestmark = pytest.mark.usefixtures("seeded_database")


async def call(name: str, **arguments):
    async with Client(mcp) as client:
        return await client.call_tool(name, arguments)


def count_tickets() -> int:
    with session_scope() as session:
        return session.scalar(select(func.count()).select_from(Ticket))


async def test_lists_the_tools():
    async with Client(mcp) as client:
        tools = (await client.list_tools()).tools
    assert {tool.name: tool.annotations.read_only_hint for tool in tools} == {
        "search_docs": True,
        "query_incidents": True,
        "query_tickets": True,
        "create_ticket": False,
        "update_ticket": False,
    }


async def test_query_incidents_combines_filters():
    result = await call("query_incidents", service="payments-api", status="investigating")
    assert result.structured_content["total"] == 1
    assert result.structured_content["incidents"][0]["severity"] == "critical"


async def test_query_incidents_unresolved_includes_those_under_investigation():
    result = await call("query_incidents", unresolved_only=True)
    statuses = [incident["status"] for incident in result.structured_content["incidents"]]
    assert sorted(statuses) == ["investigating", "open", "open", "open"]


async def test_query_incidents_limits_and_sorts():
    result = await call("query_incidents", limit=2)
    incidents = result.structured_content["incidents"]
    assert result.structured_content["total"] == 7
    assert len(incidents) == 2
    assert incidents[0]["created_at"] > incidents[1]["created_at"]


async def test_create_ticket_persists_it():
    result = await call("create_ticket", title="Revisar pool", description="x", incident_id=2)
    assert not result.is_error
    with session_scope() as session:
        ticket = session.get(Ticket, result.structured_content["id"])
        assert (ticket.title, ticket.incident_id) == ("Revisar pool", 2)


@pytest.mark.parametrize(
    "arguments, message",
    [({"incident_id": 9999}, "does not exist"), ({"priority": "banana"}, "priority")],
)
async def test_create_ticket_rejects_invalid_input(arguments, message):
    before = count_tickets()
    result = await call("create_ticket", title="Inválido", description="x", **arguments)
    assert result.is_error
    assert message in result.content[0].text
    assert count_tickets() == before


@pytest.mark.parametrize(
    "arguments, ids",
    [
        ({"active_only": True}, [1, 2, 4]),
        ({"status": "closed"}, [3]),
        ({"incident_id": 1}, [1]),
        ({"ticket_id": 2, "priority": "low"}, [2]),
        ({"ticket_id": 99}, []),
    ],
)
async def test_query_tickets_filters(arguments, ids):
    result = (await call("query_tickets", **arguments)).structured_content
    assert sorted(ticket["id"] for ticket in result["tickets"]) == ids
    assert result["total"] == len(ids)


async def test_update_ticket_changes_only_the_given_fields():
    before = (await call("query_tickets", ticket_id=2)).structured_content["tickets"][0]
    after = (await call("update_ticket", ticket_id=2, status="closed")).structured_content
    assert after["status"] == "closed"
    assert after["updated_at"] > before["updated_at"]
    unchanged = {"title", "description", "priority", "incident_id", "created_at"}
    assert {field: after[field] for field in unchanged} == {
        field: before[field] for field in unchanged
    }


@pytest.mark.parametrize(
    "arguments, message",
    [
        ({"ticket_id": 99, "status": "closed"}, "Ticket 99 does not exist"),
        ({"ticket_id": 2, "incident_id": 99, "title": "Otro"}, "Incident 99 does not exist"),
        ({"ticket_id": 2}, "No changes"),
        ({"ticket_id": 2, "title": "x"}, "title"),
    ],
)
async def test_update_ticket_rejects_invalid_input(arguments, message):
    before = (await call("query_tickets")).structured_content
    result = await call("update_ticket", **arguments)
    assert result.is_error
    assert message in result.content[0].text
    assert (await call("query_tickets")).structured_content == before
