from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RequestSizeLimitMiddleware:
    """Buffer one bounded ingestion request, rejecting oversized bodies before validation."""

    def __init__(self, app: ASGIApp, max_bytes: int, path: str) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.path = path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != self.path:
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                if int(content_length) > self.max_bytes:
                    await self._reject(scope, receive, send)
                    return
            except ValueError:
                await self._reject(scope, receive, send)
                return

        messages: list[Message] = []
        body_size = 0
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body_size += len(message.get("body", b""))
            if body_size > self.max_bytes:
                await self._reject(scope, receive, send)
                return
            messages.append(message)
            more_body = bool(message.get("more_body", False))

        index = 0

        async def replay() -> Message:
            nonlocal index
            if index >= len(messages):
                return {"type": "http.request", "body": b"", "more_body": False}
            message = messages[index]
            index += 1
            return message

        await self.app(scope, replay, send)

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse({"detail": "Request body is too large."}, status_code=413)
        await response(scope, receive, send)


ASGICallable = Callable[[Scope, Receive, Send], Awaitable[Any]]
