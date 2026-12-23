from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.db import IncidentStatus, Priority, Severity, TicketStatus


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    service: str
    severity: Severity
    status: IncidentStatus
    root_cause: str | None
    created_at: datetime
    resolved_at: datetime | None


class IncidentList(BaseModel):
    total: int
    """Number of matches, which can be higher than the number of incidents returned."""
    incidents: list[IncidentOut]


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    priority: Priority
    status: TicketStatus
    incident_id: int | None
    created_at: datetime
    updated_at: datetime


class TicketList(BaseModel):
    total: int
    """Number of matches, which can be higher than the number of tickets returned."""
    tickets: list[TicketOut]


class DocMatch(BaseModel):
    source: str
    section: str
    content: str
    score: float


class DocSearchResult(BaseModel):
    available: bool
    message: str
    matches: list[DocMatch]
