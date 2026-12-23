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


async def test_lists_the_three_tools():
    async with Client(mcp) as client:
        tools = (await client.list_tools()).tools
    assert {tool.name for tool in tools} == {"search_docs", "query_incidents", "create_ticket"}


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
