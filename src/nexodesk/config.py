from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    max_batch_bytes: int = 262_144
    subscriber_buffer_size: int = 64
    heartbeat_seconds: float = 15.0

    @classmethod
    def from_environment(cls) -> Settings:
        return cls(
            database_url=os.environ.get(
                "NEXODESK_DATABASE_URL",
                "postgresql+psycopg://nexodesk:nexodesk-local-only@127.0.0.1:5432/nexodesk",
            )
        )
