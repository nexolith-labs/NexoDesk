from __future__ import annotations

import json

import httpx2 as httpx
import pytest
from typer.testing import CliRunner

from nexodesk.models import TicketBatchCreate, TicketBatchRead, TicketRead, TicketStatus
from simulator import cli
from simulator.client import submit_batch
from simulator.generator import GeneratorConfig, SyntheticTicketGenerator


def test_fixed_seed_is_deterministic_and_contains_no_pii() -> None:
    config = GeneratorConfig(min_batch_size=10, max_batch_size=10)
    first = SyntheticTicketGenerator(42, config).next_batch()
    second = SyntheticTicketGenerator(42, config).next_batch()

    assert first == second
    serialized = json.dumps(first.model_dump(mode="json"))
    assert "synthetic" in serialized.casefold()
    assert "@" not in serialized
    assert "phone" not in serialized.casefold()
    assert "address" not in serialized.casefold()


@pytest.mark.parametrize("minimum,maximum", [(10, 10), (100, 100), (10, 100)])
def test_generated_batch_stays_within_bounds(minimum: int, maximum: int) -> None:
    generator = SyntheticTicketGenerator(
        7, GeneratorConfig(min_batch_size=minimum, max_batch_size=maximum)
    )
    for _ in range(20):
        assert minimum <= len(generator.next_batch().tickets) <= maximum


def test_generated_interval_stays_within_bounds() -> None:
    generator = SyntheticTicketGenerator(
        7, GeneratorConfig(min_interval_seconds=0.25, max_interval_seconds=0.75)
    )
    assert all(0.25 <= generator.next_interval() <= 0.75 for _ in range(100))


def test_retry_reuses_identical_batch_identifier() -> None:
    batch = SyntheticTicketGenerator(
        9, GeneratorConfig(min_batch_size=10, max_batch_size=10)
    ).next_batch()
    seen_batch_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        seen_batch_ids.append(payload["batch_id"])
        if len(seen_batch_ids) == 1:
            return httpx.Response(503, json={"detail": "temporary"})
        tickets = [
            TicketRead(
                id=ticket.external_id,
                external_id=ticket.external_id,
                subject=ticket.subject,
                description=ticket.description,
                channel=ticket.channel,
                severity=ticket.severity,
                status=TicketStatus.NEW,
                batch_id=batch.batch_id,
                source_at=ticket.source_at,
                received_at=ticket.source_at,
            ).model_dump(mode="json")
            for ticket in batch.tickets
        ]
        return httpx.Response(
            201,
            json=TicketBatchRead(
                batch_id=batch.batch_id,
                accepted_count=10,
                replayed=True,
                tickets=[TicketRead.model_validate(ticket) for ticket in tickets],
            ).model_dump(mode="json"),
        )

    result = submit_batch(
        "http://127.0.0.1:8000/api/v1/ticket-batches",
        batch,
        transport=httpx.MockTransport(handler),
        sleeper=lambda _: None,
    )

    assert result.replayed is True
    assert seen_batch_ids == [str(batch.batch_id), str(batch.batch_id)]


def test_cli_once_submits_one_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    def fake_submit(_url: str, batch: TicketBatchCreate, **_kwargs: object) -> TicketBatchRead:
        nonlocal calls
        calls += 1
        return TicketBatchRead(
            batch_id=batch.batch_id,
            accepted_count=len(batch.tickets),
            replayed=False,
            tickets=[],
        )

    monkeypatch.setattr(cli, "submit_batch", fake_submit)
    result = CliRunner().invoke(
        cli.app,
        ["--once", "--seed", "1", "--min-batch-size", "10", "--max-batch-size", "10"],
    )
    assert result.exit_code == 0
    assert calls == 1
    assert "accepted 10 tickets" in result.stdout


def test_cli_stops_cleanly_on_keyboard_interrupt(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupt(*_args: object, **_kwargs: object) -> TicketBatchRead:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "submit_batch", interrupt)
    result = CliRunner().invoke(cli.app, ["--seed", "1"])
    assert result.exit_code == 0
    assert "Simulator stopped." in result.stdout
