# Nexolith analytics

NexoDesk owns HTTP ingestion, ticket validation, idempotency, persistence, and realtime delivery.
Nexolith reads the committed PostgreSQL state for bounded analytics; it does not participate in the
request path and never becomes the source of truth for tickets.

The `nexodesk_analytics` DAG runs every ten seconds. It publishes newly committed tickets into a
small processing index, then executes two independent extracts and one dependent summary job:

- `jobs/publish_processed_tickets.py` atomically adds only ticket identifiers not processed by an
  earlier run; this is the boundary that makes tickets visible in the live inbox;
- `extract_ticket_snapshot.yaml` exports zero-safe severity and channel metrics without subjects or
  descriptions;
- `extract_batch_throughput.yaml` exports zero-safe aggregate batch-size metrics;
- `jobs/summarize_ticket_metrics.py` combines both extracts into ticket, batch-size, priority,
  severity, and channel metrics.

Outputs are generated under `build/analytics/` and remain untracked. Install the PostgreSQL extra
in a separate Nexolith source checkout, then set both checkout locations once. The commands remain
independent of the caller's current directory:

```powershell
$nexodesk = "C:\path\to\NexoDesk"
$nexolith = "C:\path\to\Nexolith"
$env:NEXODESK_PIPELINE_DATABASE_URL = `
  "postgresql+psycopg://nexodesk:nexodesk-local-only@127.0.0.1:5432/nexodesk"

uv sync --project $nexolith --extra postgres --extra dev
uv run --project $nexolith nexolith validate `
  "$nexodesk\pipelines\nexodesk_analytics.yaml"
uv run --project $nexolith nexolith dag register `
  "$nexodesk\pipelines\nexodesk_analytics.yaml"
uv run --project $nexolith nexolith scheduler start
```

The scheduler is a foreground process. Stop it from another terminal, or execute one run manually:

```powershell
uv run --project $nexolith nexolith scheduler stop
uv run --project $nexolith nexolith run `
  "$nexodesk\pipelines\nexodesk_analytics.yaml"
```

The local-only credentials shown above match `compose.yaml`; production credentials must be passed
through the environment and must never be committed.

The ten-second polling interval is deliberate for the local demonstration. Ingestion remains
durable while Nexolith is stopped: the UI reports those rows as pending, and the next successful
scheduled run catches up without duplicating processing records. This is not presented as a
high-throughput queue or event bus.

The publication task commits before the extract tasks. If publication succeeds and a later extract
or summary fails, published tickets remain processed while the metrics output may be stale or
partial; the next run regenerates it. No atomic transaction spans the whole DAG.
