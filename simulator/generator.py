from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from nexodesk.models import TicketBatchCreate, TicketChannel, TicketCreate, TicketSeverity

SYNTHETIC_EPOCH = datetime(2025, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class GeneratorConfig:
    min_batch_size: int = 10
    max_batch_size: int = 100
    min_interval_seconds: float = 10.0
    max_interval_seconds: float = 180.0

    def __post_init__(self) -> None:
        if not 10 <= self.min_batch_size <= self.max_batch_size <= 100:
            raise ValueError("batch sizes must satisfy 10 <= minimum <= maximum <= 100")
        if not 0 <= self.min_interval_seconds <= self.max_interval_seconds:
            raise ValueError("intervals must satisfy 0 <= minimum <= maximum")


class SyntheticTicketGenerator:
    def __init__(self, seed: int | None, config: GeneratorConfig) -> None:
        self._random = random.Random(seed)
        self._config = config
        self._sequence = 0

    def next_interval(self) -> float:
        return self._random.uniform(
            self._config.min_interval_seconds, self._config.max_interval_seconds
        )

    def next_batch(self) -> TicketBatchCreate:
        batch_size = self._random.randint(self._config.min_batch_size, self._config.max_batch_size)
        batch_id = UUID(int=self._random.getrandbits(128), version=4)
        tickets: list[TicketCreate] = []
        channels = list(TicketChannel)
        severities = list(TicketSeverity)
        for _ in range(batch_size):
            self._sequence += 1
            sequence = self._sequence
            external_id = UUID(int=self._random.getrandbits(128), version=4)
            category = self._random.choice(("access", "billing", "integration", "workflow"))
            tickets.append(
                TicketCreate(
                    external_id=external_id,
                    subject=f"Synthetic {category} report {sequence:06d}",
                    description=(
                        f"Synthetic demonstration ticket {sequence:06d}; contains no personal data."
                    ),
                    channel=self._random.choice(channels),
                    severity=self._random.choice(severities),
                    source_at=SYNTHETIC_EPOCH + timedelta(seconds=sequence),
                )
            )
        return TicketBatchCreate(batch_id=batch_id, tickets=tickets)
