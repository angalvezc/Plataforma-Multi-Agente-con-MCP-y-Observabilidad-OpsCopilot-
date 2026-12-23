from datetime import UTC

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db import Incident, Ticket, session_scope
from app.db.seed import seed


def count(model) -> int:
    with session_scope() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_seed_does_not_duplicate_data(seeded_database):
    before = count(Incident), count(Ticket)
    assert seed() is False
    assert (count(Incident), count(Ticket)) == before


def test_seed_reset_discards_changes(seeded_database):
    before = count(Ticket)
    with session_scope() as session:
        session.add(Ticket(title="Extra", description="Extra"))
    assert seed(reset=True)
    assert count(Ticket) == before


def test_foreign_keys_are_enforced(seeded_database):
    with pytest.raises(IntegrityError), session_scope() as session:
        session.add(Ticket(title="Orphan", description="x", incident_id=9999))


def test_datetimes_are_utc_and_consistent(seeded_database):
    with session_scope() as session:
        for incident in session.scalars(select(Incident)):
            assert incident.created_at.tzinfo is UTC
            if incident.resolved_at:
                assert incident.resolved_at > incident.created_at
