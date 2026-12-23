"""OpsCopilot MCP server (stdio): python -m app.mcp_server.server

stdout carries the MCP protocol, so nothing here may print to it.
"""

from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field
from sqlalchemy import func, select

from app.db import (
    Incident,
    IncidentStatus,
    Priority,
    Severity,
    Ticket,
    init_db,
    session_scope,
)
from app.mcp_server.schemas import DocSearchResult, IncidentList, IncidentOut, TicketOut

mcp = MCPServer(
    "opscopilot",
    instructions="Tools to search technical docs, inspect incidents and create support tickets.",
)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def search_docs(
    query: Annotated[str, Field(min_length=1, description="What to look for, in plain language")],
    top_k: Annotated[int, Field(ge=1, le=20, description="Maximum number of matches")] = 5,
) -> DocSearchResult:
    """Search the technical documentation. Not available yet: it always returns no matches."""
    # TODO: query ChromaDB through app.rag.
    return DocSearchResult(
        available=False,
        message="Documentation search is not implemented yet. Do not infer that no docs exist.",
        matches=[],
    )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def query_incidents(
    incident_id: Annotated[int | None, Field(description="Exact incident id")] = None,
    service: Annotated[str | None, Field(description="Exact name, e.g. payments-api")] = None,
    severity: Severity | None = None,
    status: IncidentStatus | None = None,
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
) -> IncidentList:
    """List incidents, newest first. Filters are optional and combined with AND."""
    filters = {
        Incident.id: incident_id,
        Incident.service: service,
        Incident.severity: severity,
        Incident.status: status,
    }
    conditions = [column == value for column, value in filters.items() if value is not None]
    with session_scope() as session:
        total = session.scalar(select(func.count()).select_from(Incident).where(*conditions))
        incidents = session.scalars(
            select(Incident)
            .where(*conditions)
            .order_by(Incident.created_at.desc(), Incident.id.desc())
            .limit(limit)
        )
        return IncidentList(
            total=total or 0,
            incidents=[IncidentOut.model_validate(incident) for incident in incidents],
        )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
def create_ticket(
    title: Annotated[str, Field(min_length=3, max_length=200)],
    description: Annotated[str, Field(min_length=1)],
    priority: Priority = Priority.MEDIUM,
    incident_id: Annotated[int | None, Field(description="Related incident, if any")] = None,
) -> TicketOut:
    """Create a support ticket. Writes immediately: get human approval before calling it."""
    with session_scope() as session:
        if incident_id is not None and session.get(Incident, incident_id) is None:
            raise ToolError(f"Incident {incident_id} does not exist")
        ticket = Ticket(
            title=title, description=description, priority=priority, incident_id=incident_id
        )
        session.add(ticket)
        session.flush()
        return TicketOut.model_validate(ticket)


def main() -> None:
    init_db()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
