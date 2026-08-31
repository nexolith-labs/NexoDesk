from __future__ import annotations

import csv
from pathlib import Path
from typing import Protocol, cast


class ScriptContext(Protocol):
    parameters: dict[str, object]


def _path(script_dir: Path, value: object) -> Path:
    if not isinstance(value, str):
        raise ValueError("analytics path parameters must be strings")
    return (script_dir / value).resolve()


def run(context: object) -> None:
    parameters = cast(ScriptContext, context).parameters
    script_dir = Path(__file__).parent
    ticket_path = _path(script_dir, parameters["ticket_metrics_path"])
    batch_path = _path(script_dir, parameters["batch_metrics_path"])
    metrics_path = _path(script_dir, parameters["metrics_path"])

    with ticket_path.open(newline="", encoding="utf-8") as handle:
        tickets = list(csv.DictReader(handle))
    with batch_path.open(newline="", encoding="utf-8") as handle:
        batches = list(csv.DictReader(handle))

    ticket_metrics = {(row["dimension"], row["metric"]): int(row["value"]) for row in tickets}
    batch = batches[0]
    total_tickets = int(batch["total_tickets"])
    high_priority_count = (
        ticket_metrics[("severity", "high")] + ticket_metrics[("severity", "critical")]
    )

    metrics: list[tuple[str, str, str]] = [
        ("summary", "total_tickets", batch["total_tickets"]),
        ("summary", "total_batches", batch["total_batches"]),
        ("summary", "average_batch_size", f"{float(batch['average_batch_size']):.2f}"),
        ("summary", "smallest_batch_size", batch["smallest_batch_size"]),
        ("summary", "largest_batch_size", batch["largest_batch_size"]),
        ("summary", "high_priority_tickets", str(high_priority_count)),
        (
            "summary",
            "high_priority_share_percent",
            f"{high_priority_count * 100 / total_tickets:.2f}" if total_tickets else "0.00",
        ),
    ]
    metrics.extend(
        (dimension, metric, str(value))
        for (dimension, metric), value in sorted(ticket_metrics.items())
    )

    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    with metrics_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["dimension", "metric", "value"])
        writer.writerows(metrics)
