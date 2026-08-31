# Architecture and limits

NexoDesk is an early local demonstration with four explicit boundaries:

1. The FastAPI application validates and owns ticket-domain HTTP operations.
2. PostgreSQL stores idempotent batches and tickets transactionally.
3. A single-process in-memory broker emits post-commit Server-Sent Events.
4. React fetches authoritative recent state and uses SSE as a refresh signal.

The simulator is a separate client. It creates obviously synthetic batches and retries the same
batch identifier, allowing the API and database uniqueness constraint to prevent duplication.

## Current limitations

- There is no authentication, assignment, routing, SLA model, or production deployment design.
- The event broker is process-local. Events are ordered only within one API process and are not
  resumable across restarts or replicas.
- A slow subscriber is disconnected when its bounded queue fills. The browser refetches database
  state after reconnecting.
- Docker Compose credentials and ports are for local development only.
- Nexolith analytics run outside the request path against committed PostgreSQL state. A scheduled
  DAG publishes newly processed ticket identifiers before exporting snapshots and deriving metrics.
  The inbox reads that processing index, making pending work observable while PostgreSQL remains
  authoritative.
- Publication commits independently of the later extract and summary tasks. A later task failure
  does not roll back published identifiers; a subsequent run regenerates the bounded analytics
  outputs. The ten-second schedule is polling, not a queue, event bus, or exactly-once workflow.
