from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from nexodesk.db import NexolithProcessedTicketRecord, TicketBatchRecord, TicketRecord
from nexodesk.models import TicketBatchCreate, TicketBatchRead, TicketRead


class BatchIdentifierConflictError(RuntimeError):
    pass


class TicketIdentifierConflictError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class IngestResult:
    response: TicketBatchRead
    should_publish: bool


@dataclass(frozen=True, slots=True)
class TicketProcessingSummary:
    total_count: int
    processed_count: int
    latest_batch_id: UUID | None


def _payload_hash(batch: TicketBatchCreate) -> str:
    payload = [ticket.model_dump(mode="json") for ticket in batch.tickets]
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _batch_response(batch: TicketBatchRecord, *, replayed: bool) -> TicketBatchRead:
    tickets = [TicketRead.model_validate(ticket) for ticket in batch.tickets]
    return TicketBatchRead(
        batch_id=batch.id,
        accepted_count=len(tickets),
        replayed=replayed,
        tickets=tickets,
    )


def ingest_batch(session: Session, request: TicketBatchCreate) -> IngestResult:
    digest = _payload_hash(request)
    existing = session.get(TicketBatchRecord, request.batch_id)
    if existing is not None:
        if existing.payload_hash != digest:
            raise BatchIdentifierConflictError
        return IngestResult(_batch_response(existing, replayed=True), should_publish=False)

    batch = TicketBatchRecord(id=request.batch_id, payload_hash=digest)
    batch.tickets = [
        TicketRecord(
            external_id=ticket.external_id,
            subject=ticket.subject,
            description=ticket.description,
            channel=ticket.channel.value,
            severity=ticket.severity.value,
            status="new",
            ordinal=index,
            source_at=ticket.source_at,
        )
        for index, ticket in enumerate(request.tickets)
    ]
    session.add(batch)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raced = session.get(TicketBatchRecord, request.batch_id)
        if raced is not None:
            if raced.payload_hash != digest:
                raise BatchIdentifierConflictError from exc
            return IngestResult(_batch_response(raced, replayed=True), should_publish=False)
        raise TicketIdentifierConflictError from exc
    return IngestResult(_batch_response(batch, replayed=False), should_publish=True)


def list_recent_tickets(session: Session, limit: int) -> list[TicketRead]:
    statement = (
        select(TicketRecord)
        .join(
            NexolithProcessedTicketRecord,
            NexolithProcessedTicketRecord.ticket_id == TicketRecord.id,
        )
        .order_by(TicketRecord.received_at.desc(), TicketRecord.id.desc())
    )
    records = session.scalars(statement.limit(limit)).all()
    return [TicketRead.model_validate(record) for record in records]


def get_ticket_processing_summary(session: Session) -> TicketProcessingSummary:
    total_count = select(func.count()).select_from(TicketRecord).scalar_subquery()
    processed_count = (
        select(func.count()).select_from(NexolithProcessedTicketRecord).scalar_subquery()
    )
    latest_batch_id = (
        select(TicketBatchRecord.id)
        .order_by(TicketBatchRecord.created_at.desc(), TicketBatchRecord.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    total, processed, latest = session.execute(
        select(total_count, processed_count, latest_batch_id)
    ).one()
    return TicketProcessingSummary(
        total_count=int(total),
        processed_count=int(processed),
        latest_batch_id=latest,
    )


def get_ticket(session: Session, ticket_id: UUID) -> TicketRead | None:
    record = session.get(TicketRecord, ticket_id)
    return None if record is None else TicketRead.model_validate(record)
