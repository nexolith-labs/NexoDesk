# NexoDesk

Open-source realtime ticketing and support analytics powered by Nexolith.

> **Project status:** NexoDesk is experimental and under active development. It is an early local
> demonstration, not a production ticketing system.

The first flow accepts batches of obviously synthetic tickets, commits them transactionally to
PostgreSQL, emits a process-local Server-Sent Event, and refreshes a React live inbox.

## Architecture

- FastAPI owns ticket validation and HTTP operations.
- PostgreSQL owns durable batch and ticket state.
- Server-Sent Events notify connected local browsers after commits.
- React renders recent authoritative state and refreshes after events or reconnection.
- The simulator sends deterministic synthetic batches with idempotent identifiers.
- Nexolith reads committed ticket state through a bounded analytics DAG; it is not part of the
  ingestion request path.

See [architecture and current limitations](docs/architecture.md).

## Local setup

Install Python 3.12–3.14, uv, Node 24, npm 11, and Docker Desktop or another Compose-compatible
runtime.

```bash
uv sync --extra dev
npm --prefix web ci
docker compose up -d postgres
uv run alembic upgrade head
```

PostgreSQL binds to local port `5432` by default. If that port is already in use, set
`NEXODESK_POSTGRES_PORT` for Compose and use the same port in `NEXODESK_DATABASE_URL`.

Start the API and frontend in separate terminals:

```bash
uv run uvicorn nexodesk.api:app --host 127.0.0.1 --port 8000 --reload
npm --prefix web run dev
```

Open `http://127.0.0.1:5173`, then submit one deterministic 10-ticket batch:

```bash
uv run nexodesk-simulator --once --seed 42 --min-batch-size 10 --max-batch-size 10
```

Without `--once`, the simulator runs continuously with a random interval of 10–180 seconds. Stop it
with `Ctrl+C`. Its default destination is the local API and its HTTP timeout is bounded.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Process health |
| `GET` | `/api/v1/readiness` | Database and migration readiness |
| `POST` | `/api/v1/ticket-batches` | Transactional idempotent batch ingestion |
| `GET` | `/api/v1/tickets` | Recent tickets, newest first |
| `GET` | `/api/v1/tickets/{ticket_id}` | One ticket |
| `GET` | `/api/v1/ticket-events` | Process-local SSE notification stream |

Batch size is 10–100 tickets. Replaying identical content with the same batch identifier returns the
stored batch without duplication; reusing the identifier for different content returns a conflict.
The list response includes authoritative received and Nexolith-processed counts plus the latest
received batch identifier. Its `tickets` array is a bounded recent window containing only tickets
indexed by a successful Nexolith publication step.

## Nexolith analytics

The real scheduled analytics DAG under [`pipelines/`](pipelines/README.md) publishes newly committed
ticket identifiers, extracts ticket and batch snapshots from PostgreSQL, then produces aggregate
operational metrics under `build/analytics/`. The live inbox only reads the published identifiers,
so stopping Nexolith leaves new tickets visibly pending until processing resumes. Publication is a
separate transaction: if a later metrics task fails, processed counts remain advanced and the next
run recomputes the bounded extracts. Analytics outputs exclude ticket subjects and descriptions,
while PostgreSQL remains authoritative.

## Tests

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy src simulator
uv run pytest -m "not postgres"
npm --prefix web run lint
npm --prefix web run typecheck
npm --prefix web test
npm --prefix web run build
```

PostgreSQL integration tests require a disposable migrated database:

```bash
NEXODESK_TEST_POSTGRES_URL=postgresql+psycopg://nexodesk:nexodesk-local-only@127.0.0.1:5432/nexodesk uv run pytest -m postgres
```

## Synthetic-data guarantee

The simulator emits numbered demonstration subjects and descriptions only. It does not generate
names, email addresses, telephone numbers, postal addresses, or other realistic personal data.

## License

Licensed under the [Apache License 2.0](LICENSE).
