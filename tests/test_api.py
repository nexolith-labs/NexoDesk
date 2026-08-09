from __future__ import annotations

from uuid import UUID

from conftest import make_batch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from nexodesk.api import create_app
from nexodesk.config import Settings
from nexodesk.db import TicketRecord
from nexodesk.events import TicketEventBroker
from nexodesk.models import TicketEvent


class CommitObservingBroker(TicketEventBroker):
    def __init__(self, engine: Engine) -> None:
        super().__init__()
        self.engine = engine
        self.ticket_count_when_published: int | None = None

    async def publish(self, batch_id: UUID, ticket_ids: list[UUID]) -> TicketEvent:
        with Session(self.engine) as session:
            self.ticket_count_when_published = session.scalar(
                select(func.count()).select_from(TicketRecord)
            )
        return await super().publish(batch_id, ticket_ids)


def test_health_readiness_and_ticket_flow(client: TestClient) -> None:
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    assert client.get("/api/v1/readiness").json() == {"status": "ready"}

    request = make_batch()
    created = client.post("/api/v1/ticket-batches", json=request.model_dump(mode="json"))
    assert created.status_code == 201
    assert created.json()["accepted_count"] == 10
    assert created.json()["replayed"] is False

    replay = client.post("/api/v1/ticket-batches", json=request.model_dump(mode="json"))
    assert replay.status_code == 201
    assert replay.json()["replayed"] is True

    listed = client.get("/api/v1/tickets")
    assert listed.status_code == 200
    assert len(listed.json()["tickets"]) == 10
    ticket_id = listed.json()["tickets"][0]["id"]
    assert client.get(f"/api/v1/tickets/{ticket_id}").status_code == 200
    assert client.get(f"/api/v1/tickets/{UUID(int=999_999)}").status_code == 404


def test_conflicting_batch_has_safe_response(client: TestClient) -> None:
    request = make_batch()
    assert (
        client.post("/api/v1/ticket-batches", json=request.model_dump(mode="json")).status_code
        == 201
    )
    request.tickets[0].subject = "Synthetic changed content"
    conflict = client.post("/api/v1/ticket-batches", json=request.model_dump(mode="json"))
    assert conflict.status_code == 409
    assert conflict.json() == {"detail": "Batch identifier was already used for different content."}
    assert "sql" not in conflict.text.casefold()


def test_event_is_published_only_after_commit(sqlite_engine: Engine) -> None:
    broker = CommitObservingBroker(sqlite_engine)
    app = create_app(Settings(database_url="sqlite://"), engine=sqlite_engine, broker=broker)
    with TestClient(app) as local_client:
        response = local_client.post(
            "/api/v1/ticket-batches", json=make_batch().model_dump(mode="json")
        )
    assert response.status_code == 201
    assert broker.ticket_count_when_published == 10


def test_oversized_body_is_rejected_without_traceback(sqlite_engine: Engine) -> None:
    app = create_app(Settings(database_url="sqlite://", max_batch_bytes=16), engine=sqlite_engine)
    with TestClient(app) as local_client:
        response = local_client.post("/api/v1/ticket-batches", content=b"{" + b"x" * 100 + b"}")
    assert response.status_code == 413
    assert response.json() == {"detail": "Request body is too large."}
    assert "traceback" not in response.text.casefold()


def test_unmigrated_database_is_safe() -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    app = create_app(Settings(database_url="sqlite://"), engine=engine)
    try:
        with TestClient(app) as local_client:
            assert local_client.get("/api/v1/readiness").status_code == 503
            response = local_client.get("/api/v1/tickets")
            assert response.status_code == 503
            assert response.json() == {"detail": "Ticket storage is not ready."}
    finally:
        engine.dispose()
