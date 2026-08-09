from __future__ import annotations

import asyncio
from uuid import UUID

import pytest
from starlette.requests import Request
from starlette.types import Message

from nexodesk.api import stream_ticket_events
from nexodesk.events import TicketEventBroker


@pytest.mark.anyio
async def test_events_are_ordered_and_monotonic() -> None:
    broker = TicketEventBroker(buffer_size=4)
    async with broker.subscribe() as queue:
        first = await broker.publish(UUID(int=1), [UUID(int=11)])
        second = await broker.publish(UUID(int=2), [UUID(int=22)])
        assert await queue.get() == first
        assert await queue.get() == second
        assert second.id == first.id + 1


@pytest.mark.anyio
async def test_slow_subscriber_is_disconnected_with_bounded_buffer() -> None:
    broker = TicketEventBroker(buffer_size=1)
    async with broker.subscribe() as queue:
        await broker.publish(UUID(int=1), [UUID(int=11)])
        await broker.publish(UUID(int=2), [UUID(int=22)])
        assert queue.maxsize == 1
        assert await queue.get() is None
        assert broker.subscriber_count == 0


@pytest.mark.anyio
async def test_subscription_cleanup_on_disconnect() -> None:
    broker = TicketEventBroker()
    async with broker.subscribe():
        assert broker.subscriber_count == 1
    assert broker.subscriber_count == 0


@pytest.mark.anyio
async def test_waiting_subscriber_can_be_cancelled_cleanly() -> None:
    broker = TicketEventBroker()
    async with broker.subscribe() as queue:
        waiting = asyncio.create_task(queue.get())
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
    assert broker.subscriber_count == 0


@pytest.mark.anyio
async def test_event_stream_emits_heartbeat_and_cleans_up() -> None:
    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    request = Request({"type": "http", "method": "GET", "path": "/events"}, receive)
    broker = TicketEventBroker()
    stream = stream_ticket_events(request, broker, heartbeat_seconds=0.001)
    assert await anext(stream) == ": heartbeat\n\n"
    await stream.aclose()
    assert broker.subscriber_count == 0
