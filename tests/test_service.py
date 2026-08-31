from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from conftest import make_batch
from sqlalchemy import func, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from nexodesk.db import NexolithProcessedTicketRecord, TicketBatchRecord, TicketRecord
from nexodesk.service import (
    BatchIdentifierConflictError,
    TicketIdentifierConflictError,
    get_ticket,
    get_ticket_processing_summary,
    ingest_batch,
    list_recent_tickets,
)


def test_atomic_ingestion_and_idempotent_replay(sqlite_engine: Engine) -> None:
    batch = make_batch()
    with Session(sqlite_engine) as session:
        first = ingest_batch(session, batch)
        replay = ingest_batch(session, batch)
        batch_count = session.scalar(select(func.count()).select_from(TicketBatchRecord))
        ticket_count = session.scalar(select(func.count()).select_from(TicketRecord))

    assert first.should_publish is True
    assert first.response.replayed is False
    assert replay.should_publish is False
    assert replay.response.replayed is True
    assert batch_count == 1
    assert ticket_count == 10


def test_conflicting_batch_identifier_fails(sqlite_engine: Engine) -> None:
    first = make_batch()
    changed = first.model_copy(deep=True)
    changed.tickets[0].subject = "Synthetic changed content"
    with Session(sqlite_engine) as session:
        ingest_batch(session, first)
        with pytest.raises(BatchIdentifierConflictError):
            ingest_batch(session, changed)


def test_ticket_identifier_conflict_rolls_back_whole_batch(sqlite_engine: Engine) -> None:
    first = make_batch(batch_number=1)
    second = make_batch(batch_number=2)
    second.tickets[0].external_id = first.tickets[0].external_id
    with Session(sqlite_engine) as session:
        ingest_batch(session, first)
        with pytest.raises(TicketIdentifierConflictError):
            ingest_batch(session, second)
        assert session.get(TicketBatchRecord, second.batch_id) is None
        new_ticket = session.scalar(
            select(TicketRecord).where(TicketRecord.external_id == second.tickets[1].external_id)
        )
    assert new_ticket is None


def test_recent_ticket_order_and_lookup(sqlite_engine: Engine) -> None:
    with Session(sqlite_engine) as session:
        first = ingest_batch(session, make_batch(batch_number=1)).response
        second = ingest_batch(session, make_batch(batch_number=2)).response
        baseline = datetime(2025, 1, 1, tzinfo=UTC)
        session.execute(
            update(TicketRecord)
            .where(TicketRecord.batch_id == first.batch_id)
            .values(received_at=baseline)
        )
        session.execute(
            update(TicketRecord)
            .where(TicketRecord.batch_id == second.batch_id)
            .values(received_at=baseline + timedelta(seconds=1))
        )
        session.commit()
        processed_ids = session.scalars(select(TicketRecord.id)).all()
        session.add_all(
            NexolithProcessedTicketRecord(ticket_id=ticket_id) for ticket_id in processed_ids
        )
        session.commit()
        recent = list_recent_tickets(session, 15)
        summary = get_ticket_processing_summary(session)
        ticket = get_ticket(session, first.tickets[0].id)
        missing = get_ticket(session, UUID(int=999_999))

    assert [item.batch_id for item in recent[:10]] == [second.batch_id] * 10
    assert summary.total_count == 20
    assert summary.processed_count == 20
    assert summary.latest_batch_id == second.batch_id
    assert ticket is not None
    assert ticket.id == first.tickets[0].id
    assert ticket.external_id == first.tickets[0].external_id
    assert missing is None
