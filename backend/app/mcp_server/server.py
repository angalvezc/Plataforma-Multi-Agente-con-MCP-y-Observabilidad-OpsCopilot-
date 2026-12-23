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
from app.mcp_server.schemas import DocMatch, DocSearchResult, IncidentList, IncidentOut, TicketOut
from app.rag import store

mcp = MCPServer(
    "opscopilot",
    instructions="Tools to search technical docs, inspect incidents and create support tickets.",
)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def search_docs(
    query: Annotated[str, Field(min_length=1, description="What to look for, in plain language")],
    top_k: Annotated[int, Field(ge=1, le=20, description="Maximum number of matches")] = 5,
) -> DocSearchResult:
    """Search runbooks and technical guides by meaning.

    Always returns the closest chunks, even when none is relevant: judge them by their content
    and cite the source.
    """
    if store.is_empty():
        return DocSearchResult(
            available=False,
            message="The documentation is not indexed. Do not infer that no docs exist.",
            matches=[],
        )
    matches = [
        DocMatch(source=m.source, section=m.section, content=m.content, score=m.score)
        for m in store.search(query, top_k)
    ]
    return DocSearchResult(available=True, message=f"{len(matches)} matches", matches=matches)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def query_incidents(
    incident_id: Annotated[int | None, Field(description="Exact incident id")] = None,
    service: Annotated[str | None, Field(description="Exact name, e.g. payments-api")] = None,
    severity: Severity | None = None,
    unresolved_only: Annotated[
        bool, Field(description="Only open and investigating incidents, i.e. all active ones")
    ] = False,
    status: Annotated[
        IncidentStatus | None,
        Field(
            description="Exact status. 'open' means nobody has started on it, so it leaves out "
            "active incidents under investigation: for those, use unresolved_only"
        ),
    ] = None,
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
    if unresolved_only:
        conditions.append(Incident.status != IncidentStatus.RESOLVED)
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
