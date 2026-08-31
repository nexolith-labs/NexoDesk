from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, cast
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from nexodesk import __version__
from nexodesk.config import Settings
from nexodesk.db import create_session_factory
from nexodesk.events import TicketEventBroker
from nexodesk.middleware import RequestSizeLimitMiddleware
from nexodesk.models import (
    ErrorResponse,
    HealthResponse,
    TicketBatchCreate,
    TicketBatchRead,
    TicketList,
    TicketRead,
)
from nexodesk.service import (
    BatchIdentifierConflictError,
    TicketIdentifierConflictError,
    get_ticket,
    get_ticket_processing_summary,
    ingest_batch,
    list_recent_tickets,
)

INGEST_PATH = "/api/v1/ticket-batches"


def _database_unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="Ticket storage is not ready.")


def session_dependency(request: Request) -> Iterator[Session]:
    sessions = cast(sessionmaker[Session], request.app.state.sessions)
    with sessions() as session:
        yield session


SessionDependency = Annotated[Session, Depends(session_dependency)]


async def stream_ticket_events(
    request: Request, broker: TicketEventBroker, heartbeat_seconds: float
) -> AsyncIterator[str]:
    async with broker.subscribe() as queue:
        while not await request.is_disconnected():
            try:
                event = await asyncio.wait_for(queue.get(), timeout=heartbeat_seconds)
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            if event is None:
                yield 'event: resync\ndata: {"reason":"slow_subscriber"}\n\n'
                return
            data = json.dumps(event.model_dump(mode="json"), separators=(",", ":"))
            yield f"id: {event.id}\nevent: {event.event}\ndata: {data}\n\n"


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
    broker: TicketEventBroker | None = None,
) -> FastAPI:
    configured = settings or Settings.from_environment()
    database_engine = engine or create_engine(configured.database_url, pool_pre_ping=True)
    sessions = create_session_factory(database_engine)
    event_broker = broker or TicketEventBroker(configured.subscriber_buffer_size)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        database_engine.dispose()

    app = FastAPI(
        title="NexoDesk API",
        description="Experimental local ticket ingestion API.",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.engine = database_engine
    app.state.sessions = sessions
    app.state.broker = event_broker
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_bytes=configured.max_batch_bytes,
        path=INGEST_PATH,
    )

    @app.get(
        "/api/v1/health",
        response_model=HealthResponse,
        operation_id="getHealth",
        tags=["system"],
    )
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.get(
        "/api/v1/readiness",
        response_model=HealthResponse,
        responses={503: {"model": ErrorResponse}},
        operation_id="getReadiness",
        tags=["system"],
    )
    def readiness() -> HealthResponse:
        try:
            with database_engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                inspector = inspect(connection)
                if not all(
                    inspector.has_table(table)
                    for table in ("tickets", "nexolith_processed_tickets")
                ):
                    raise _database_unavailable()
        except HTTPException:
            raise
        except SQLAlchemyError as exc:
            raise _database_unavailable() from exc
        return HealthResponse(status="ready")

    @app.post(
        INGEST_PATH,
        response_model=TicketBatchRead,
        status_code=status.HTTP_201_CREATED,
        responses={
            409: {"model": ErrorResponse},
            413: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
        },
        operation_id="ingestTicketBatch",
        tags=["tickets"],
    )
    async def ingest(request: TicketBatchCreate, session: SessionDependency) -> TicketBatchRead:
        try:
            result = ingest_batch(session, request)
        except BatchIdentifierConflictError as exc:
            raise HTTPException(
                status_code=409, detail="Batch identifier was already used for different content."
            ) from exc
        except TicketIdentifierConflictError as exc:
            raise HTTPException(
                status_code=409, detail="One or more ticket identifiers already exist."
            ) from exc
        except SQLAlchemyError as exc:
            session.rollback()
            raise _database_unavailable() from exc
        if result.should_publish:
            await event_broker.publish(
                result.response.batch_id, [ticket.id for ticket in result.response.tickets]
            )
        return result.response

    @app.get(
        "/api/v1/tickets",
        response_model=TicketList,
        responses={503: {"model": ErrorResponse}},
        operation_id="listRecentTickets",
        tags=["tickets"],
    )
    def list_tickets(
        session: SessionDependency,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ) -> TicketList:
        try:
            tickets = list_recent_tickets(session, limit)
            summary = get_ticket_processing_summary(session)
            return TicketList(
                total_count=summary.total_count,
                processed_count=summary.processed_count,
                latest_batch_id=summary.latest_batch_id,
                tickets=tickets,
            )
        except SQLAlchemyError as exc:
            raise _database_unavailable() from exc

    @app.get(
        "/api/v1/tickets/{ticket_id}",
        response_model=TicketRead,
        responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
        operation_id="getTicket",
        tags=["tickets"],
    )
    def read_ticket(ticket_id: UUID, session: SessionDependency) -> TicketRead:
        try:
            ticket = get_ticket(session, ticket_id)
        except SQLAlchemyError as exc:
            raise _database_unavailable() from exc
        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket was not found.")
        return ticket

    @app.get(
        "/api/v1/ticket-events",
        response_class=StreamingResponse,
        responses={200: {"content": {"text/event-stream": {}}}},
        operation_id="subscribeTicketEvents",
        tags=["tickets"],
    )
    async def ticket_events(request: Request) -> StreamingResponse:
        return StreamingResponse(
            stream_ticket_events(request, event_broker, configured.heartbeat_seconds),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app


app = create_app()
