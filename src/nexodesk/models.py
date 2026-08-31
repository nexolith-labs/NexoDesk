from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class TicketChannel(StrEnum):
    CHAT = "chat"
    EMAIL = "email"
    PORTAL = "portal"
    WEBHOOK = "webhook"


class TicketSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TicketStatus(StrEnum):
    NEW = "new"


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_id: UUID
    subject: Annotated[str, Field(min_length=1, max_length=160)]
    description: Annotated[str, Field(min_length=1, max_length=2000)]
    channel: TicketChannel
    severity: TicketSeverity
    source_at: datetime

    @field_validator("source_at")
    @classmethod
    def source_timestamp_must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("source_at must include a timezone")
        return value.astimezone(UTC)


class TicketBatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: UUID
    tickets: Annotated[list[TicketCreate], Field(min_length=10, max_length=100)]

    @model_validator(mode="after")
    def external_ids_must_be_unique(self) -> TicketBatchCreate:
        external_ids = [ticket.external_id for ticket in self.tickets]
        if len(external_ids) != len(set(external_ids)):
            raise ValueError("ticket external_id values must be unique within a batch")
        return self


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    external_id: UUID
    subject: str
    description: str
    channel: TicketChannel
    severity: TicketSeverity
    status: TicketStatus
    batch_id: UUID
    source_at: datetime
    received_at: datetime


class TicketBatchRead(BaseModel):
    batch_id: UUID
    accepted_count: int
    replayed: bool
    tickets: list[TicketRead]


class TicketList(BaseModel):
    total_count: int
    processed_count: int
    latest_batch_id: UUID | None
    tickets: list[TicketRead]


class HealthResponse(BaseModel):
    status: str


class ErrorResponse(BaseModel):
    detail: str


class TicketEvent(BaseModel):
    id: int
    event: str = "ticket_batch_committed"
    batch_id: UUID
    ticket_ids: list[UUID]
    created_at: datetime
