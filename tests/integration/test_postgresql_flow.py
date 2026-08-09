from __future__ import annotations

import os
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from conftest import make_batch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from nexodesk.api import create_app
from nexodesk.config import Settings
from nexodesk.events import TicketEventBroker
from nexodesk.models import TicketEvent


class RecordingBroker(TicketEventBroker):
    def __init__(self) -> None:
        super().__init__()
        self.published_batches: list[str] = []

    async def publish(self, batch_id: UUID, ticket_ids: list[UUID]) -> TicketEvent:
        self.published_batches.append(str(batch_id))
        return await super().publish(batch_id, ticket_ids)


@pytest.mark.postgres
def test_migration_ingestion_event_and_restart_persistence() -> None:
    database_url = os.environ.get("NEXODESK_TEST_POSTGRES_URL")
    if database_url is None:
        pytest.skip("set NEXODESK_TEST_POSTGRES_URL to run PostgreSQL integration tests")

    migration_config = Config("alembic.ini")
    migration_config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(migration_config, "head")
    try:
        batch = make_batch(batch_number=uuid4().int % 1_000_000_000)
        broker = RecordingBroker()

        first_engine = create_engine(database_url, pool_pre_ping=True)
        with TestClient(
            create_app(Settings(database_url=database_url), engine=first_engine, broker=broker)
        ) as client:
            created = client.post("/api/v1/ticket-batches", json=batch.model_dump(mode="json"))
            assert created.status_code == 201
            assert created.json()["accepted_count"] == 10
            assert broker.published_batches == [str(batch.batch_id)]

        second_engine = create_engine(database_url, pool_pre_ping=True)
        with TestClient(
            create_app(Settings(database_url=database_url), engine=second_engine)
        ) as client:
            listed = client.get("/api/v1/tickets")
            assert listed.status_code == 200
            matching = [
                ticket
                for ticket in listed.json()["tickets"]
                if ticket["batch_id"] == str(batch.batch_id)
            ]
            assert len(matching) == 10
            replay = client.post("/api/v1/ticket-batches", json=batch.model_dump(mode="json"))
            assert replay.status_code == 201
            assert replay.json()["replayed"] is True
    finally:
        command.downgrade(migration_config, "base")
