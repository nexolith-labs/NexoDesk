from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from nexodesk.api import create_app
from nexodesk.config import Settings
from nexodesk.db import Base
from nexodesk.events import TicketEventBroker
from nexodesk.models import TicketBatchCreate, TicketChannel, TicketCreate, TicketSeverity


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def make_batch(size: int = 10, *, batch_number: int = 1) -> TicketBatchCreate:
    return TicketBatchCreate(
        batch_id=UUID(int=batch_number),
        tickets=[
            TicketCreate(
                external_id=UUID(int=batch_number * 1_000 + index + 1),
                subject=f"Synthetic report {index + 1:03d}",
                description=f"Synthetic test ticket {index + 1:03d}; no personal data.",
                channel=TicketChannel.PORTAL,
                severity=TicketSeverity.MEDIUM,
                source_at=datetime(2025, 1, 1, tzinfo=UTC) + timedelta(seconds=index),
            )
            for index in range(size)
        ],
    )


@pytest.fixture
def sqlite_engine() -> Iterator[Engine]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def broker() -> TicketEventBroker:
    return TicketEventBroker(buffer_size=2)


@pytest.fixture
def client(sqlite_engine: Engine, broker: TicketEventBroker) -> Iterator[TestClient]:
    app = create_app(
        Settings(database_url="sqlite+pysqlite:///:memory:", heartbeat_seconds=0.01),
        engine=sqlite_engine,
        broker=broker,
    )
    with TestClient(app) as test_client:
        yield test_client
