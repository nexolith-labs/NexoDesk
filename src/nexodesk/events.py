from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID

from nexodesk.models import TicketEvent

EventQueue = asyncio.Queue[TicketEvent | None]


class TicketEventBroker:
    """Single-process event fan-out with bounded subscriber memory."""

    def __init__(self, buffer_size: int = 64) -> None:
        if buffer_size < 1:
            raise ValueError("buffer_size must be positive")
        self._buffer_size = buffer_size
        self._next_event_id = 1
        self._next_subscriber_id = 1
        self._subscribers: dict[int, EventQueue] = {}
        self._lock = asyncio.Lock()

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    async def publish(self, batch_id: UUID, ticket_ids: list[UUID]) -> TicketEvent:
        async with self._lock:
            event = TicketEvent(
                id=self._next_event_id,
                batch_id=batch_id,
                ticket_ids=ticket_ids,
                created_at=datetime.now(UTC),
            )
            self._next_event_id += 1
            slow_subscribers: list[int] = []
            for subscriber_id, queue in self._subscribers.items():
                try:
                    queue.put_nowait(event)
                except asyncio.QueueFull:
                    slow_subscribers.append(subscriber_id)
            for subscriber_id in slow_subscribers:
                queue = self._subscribers.pop(subscriber_id)
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None)
            return event

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[EventQueue]:
        async with self._lock:
            subscriber_id = self._next_subscriber_id
            self._next_subscriber_id += 1
            queue: EventQueue = asyncio.Queue(maxsize=self._buffer_size)
            self._subscribers[subscriber_id] = queue
        try:
            yield queue
        finally:
            async with self._lock:
                self._subscribers.pop(subscriber_id, None)
