# Future Nexolith integration

NexoDesk currently owns HTTP ingestion, ticket validation, idempotency, persistence, and realtime
delivery. No Nexolith pipeline is active in this repository.

A future integration may consume committed ticket or batch data for bounded analytics workflows.
That boundary must keep PostgreSQL authoritative and must not move request handling, authentication,
or ordinary ticket CRUD into Nexolith. Real pipeline definitions will be added only with a concrete,
tested workflow; this directory intentionally contains no placeholder pipeline.
