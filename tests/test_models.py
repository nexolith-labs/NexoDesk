from __future__ import annotations

from datetime import datetime

import pytest
from conftest import make_batch
from pydantic import ValidationError

from nexodesk.models import TicketBatchCreate


@pytest.mark.parametrize("size", [10, 100])
def test_batch_boundaries_accept_10_and_100(size: int) -> None:
    assert len(make_batch(size).tickets) == size


@pytest.mark.parametrize("size", [9, 101])
def test_batch_boundaries_reject_outside_range(size: int) -> None:
    valid = make_batch(10).model_dump()
    valid["tickets"] = (valid["tickets"] * 11)[:size]
    for index, ticket in enumerate(valid["tickets"]):
        ticket["external_id"] = f"00000000-0000-0000-0000-{index + 1:012d}"
    with pytest.raises(ValidationError):
        TicketBatchCreate.model_validate(valid)


def test_naive_source_timestamp_is_rejected() -> None:
    payload = make_batch().model_dump()
    payload["tickets"][0]["source_at"] = datetime(2025, 1, 1)
    with pytest.raises(ValidationError, match="timezone"):
        TicketBatchCreate.model_validate(payload)


def test_duplicate_external_id_is_rejected() -> None:
    payload = make_batch().model_dump()
    payload["tickets"][1]["external_id"] = payload["tickets"][0]["external_id"]
    with pytest.raises(ValidationError, match="unique"):
        TicketBatchCreate.model_validate(payload)
