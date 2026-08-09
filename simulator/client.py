from __future__ import annotations

import time
from collections.abc import Callable

import httpx2 as httpx

from nexodesk.models import TicketBatchCreate, TicketBatchRead


class SimulatorRequestError(RuntimeError):
    pass


def submit_batch(
    target: str,
    batch: TicketBatchCreate,
    *,
    timeout_seconds: float = 5.0,
    attempts: int = 3,
    sleeper: Callable[[float], None] = time.sleep,
    transport: httpx.BaseTransport | None = None,
) -> TicketBatchRead:
    """Retry one immutable batch request; its identifier never changes between attempts."""
    if attempts < 1:
        raise ValueError("attempts must be positive")
    payload = batch.model_dump(mode="json")
    last_error: Exception | None = None
    with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
        for attempt in range(attempts):
            try:
                response = client.post(target, json=payload)
                if response.status_code in {200, 201}:
                    return TicketBatchRead.model_validate(response.json())
                if response.status_code < 500:
                    raise SimulatorRequestError(
                        f"API rejected batch {batch.batch_id} with status {response.status_code}."
                    )
                last_error = SimulatorRequestError(
                    f"API temporarily rejected batch {batch.batch_id}."
                )
            except httpx.TransportError as exc:
                last_error = exc
            if attempt + 1 < attempts:
                sleeper(min(2.0**attempt, 5.0))
    raise SimulatorRequestError(f"Could not submit batch {batch.batch_id}.") from last_error
