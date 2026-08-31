from __future__ import annotations

import os
import runpy
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from conftest import make_batch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from nexodesk.api import create_app
from nexodesk.config import Settings
from nexodesk.events import TicketEventBroker
from nexodesk.models import TicketEvent
from nexodesk.service import ingest_batch

PUBLICATION_JOB = Path(__file__).parents[2] / "pipelines" / "jobs" / "publish_processed_tickets.py"


class RecordingBroker(TicketEventBroker):
    def __init__(self) -> None:
        super().__init__()
        self.published_batches: list[str] = []

    async def publish(self, batch_id: UUID, ticket_ids: list[UUID]) -> TicketEvent:
        self.published_batches.append(str(batch_id))
        return await super().publish(batch_id, ticket_ids)


def _database_url() -> str:
    database_url = os.environ.get("NEXODESK_TEST_POSTGRES_URL")
    if database_url is None:
        pytest.skip("set NEXODESK_TEST_POSTGRES_URL to run PostgreSQL integration tests")
    return database_url


def _migration_config(database_url: str) -> Config:
    migration_config = Config("alembic.ini")
    migration_config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return migration_config


def _publication_run() -> Callable[[object], None]:
    return cast(Callable[[object], None], runpy.run_path(PUBLICATION_JOB)["run"])


@pytest.mark.postgres
def test_migration_ingestion_publication_and_restart_persistence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = _database_url()
    migration_config = _migration_config(database_url)
    monkeypatch.setenv("NEXODESK_PIPELINE_DATABASE_URL", database_url)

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

        run = _publication_run()
        run(SimpleNamespace())
        run(SimpleNamespace())

        second_engine = create_engine(database_url, pool_pre_ping=True)
        with TestClient(
            create_app(Settings(database_url=database_url), engine=second_engine)
        ) as client:
            listed = client.get("/api/v1/tickets")
            assert listed.status_code == 200
            assert listed.json()["total_count"] == 10
            assert listed.json()["processed_count"] == 10
            assert listed.json()["latest_batch_id"] == str(batch.batch_id)
            matching = [
                ticket
                for ticket in listed.json()["tickets"]
                if ticket["batch_id"] == str(batch.batch_id)
            ]
            assert len(matching) == 10
            replay = client.post("/api/v1/ticket-batches", json=batch.model_dump(mode="json"))
            assert replay.status_code == 201
            assert replay.json()["replayed"] is True
        with second_engine.connect() as connection:
            published = connection.scalar(text("SELECT COUNT(*) FROM nexolith_processed_tickets"))
        assert published == 10
    finally:
        command.downgrade(migration_config, "base")


@pytest.mark.postgres
def test_processed_ticket_migration_preserves_data_and_is_reversible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = _database_url()
    migration_config = _migration_config(database_url)
    monkeypatch.setenv("NEXODESK_PIPELINE_DATABASE_URL", database_url)
    command.upgrade(migration_config, "0001")
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        batch = make_batch(batch_number=uuid4().int % 1_000_000_000)
        with Session(engine) as session:
            ingested = ingest_batch(session, batch)
            first_ticket_id = ingested.response.tickets[0].id

        command.upgrade(migration_config, "head")
        database_inspector = inspect(engine)
        assert database_inspector.get_pk_constraint("nexolith_processed_tickets")[
            "constrained_columns"
        ] == ["ticket_id"]
        assert any(
            foreign_key["referred_table"] == "tickets"
            and foreign_key["options"].get("ondelete") == "CASCADE"
            for foreign_key in database_inspector.get_foreign_keys("nexolith_processed_tickets")
        )
        assert any(
            index["name"] == "ix_nexolith_processed_tickets_processed_at"
            for index in database_inspector.get_indexes("nexolith_processed_tickets")
        )
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT COUNT(*) FROM tickets")) == 10
            assert connection.scalar(text("SELECT COUNT(*) FROM nexolith_processed_tickets")) == 0

        run = _publication_run()
        run(SimpleNamespace())
        run(SimpleNamespace())
        with engine.begin() as connection:
            assert connection.scalar(text("SELECT COUNT(*) FROM nexolith_processed_tickets")) == 10
            processed_at = connection.scalar(
                text(
                    "SELECT processed_at FROM nexolith_processed_tickets "
                    "WHERE ticket_id = :ticket_id"
                ),
                {"ticket_id": first_ticket_id},
            )
            assert processed_at.tzinfo is not None
            connection.execute(
                text("DELETE FROM tickets WHERE id = :ticket_id"),
                {"ticket_id": first_ticket_id},
            )
            assert connection.scalar(text("SELECT COUNT(*) FROM nexolith_processed_tickets")) == 9

        command.downgrade(migration_config, "0001")
        assert not inspect(engine).has_table("nexolith_processed_tickets")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT COUNT(*) FROM tickets")) == 9
    finally:
        engine.dispose()
        command.downgrade(migration_config, "base")
