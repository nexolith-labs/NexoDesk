from __future__ import annotations

import csv
import runpy
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

PIPELINES_DIR = Path(__file__).parents[1] / "pipelines"
SUMMARY_JOB = PIPELINES_DIR / "jobs" / "summarize_ticket_metrics.py"
PUBLICATION_JOB = PIPELINES_DIR / "jobs" / "publish_processed_tickets.py"


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_nexolith_summary_job_produces_operational_metrics(tmp_path: Path) -> None:
    ticket_path = tmp_path / "tickets.csv"
    batch_path = tmp_path / "batches.csv"
    metrics_path = tmp_path / "metrics.csv"
    _write_csv(
        ticket_path,
        [
            {"dimension": "severity", "metric": "critical", "value": "1"},
            {"dimension": "severity", "metric": "high", "value": "1"},
            {"dimension": "severity", "metric": "low", "value": "1"},
            {"dimension": "severity", "metric": "medium", "value": "0"},
            {"dimension": "channel", "metric": "chat", "value": "0"},
            {"dimension": "channel", "metric": "email", "value": "2"},
            {"dimension": "channel", "metric": "portal", "value": "1"},
            {"dimension": "channel", "metric": "webhook", "value": "0"},
        ],
    )
    _write_csv(
        batch_path,
        [
            {
                "total_batches": "2",
                "total_tickets": "3",
                "average_batch_size": "1.5",
                "smallest_batch_size": "1",
                "largest_batch_size": "2",
            }
        ],
    )

    namespace = runpy.run_path(SUMMARY_JOB)
    run = cast(Callable[[object], None], namespace["run"])
    run(
        SimpleNamespace(
            parameters={
                "ticket_metrics_path": str(ticket_path.resolve()),
                "batch_metrics_path": str(batch_path.resolve()),
                "metrics_path": str(metrics_path.resolve()),
            }
        )
    )

    with metrics_path.open(newline="", encoding="utf-8") as handle:
        metrics = {
            (row["dimension"], row["metric"]): row["value"] for row in csv.DictReader(handle)
        }
    assert metrics[("summary", "total_tickets")] == "3"
    assert metrics[("summary", "total_batches")] == "2"
    assert metrics[("summary", "average_batch_size")] == "1.50"
    assert metrics[("summary", "smallest_batch_size")] == "1"
    assert metrics[("summary", "largest_batch_size")] == "2"
    assert metrics[("summary", "high_priority_tickets")] == "2"
    assert metrics[("summary", "high_priority_share_percent")] == "66.67"
    assert metrics[("severity", "critical")] == "1"
    assert metrics[("channel", "email")] == "2"
    serialized = metrics_path.read_text(encoding="utf-8").casefold()
    assert "subject" not in serialized
    assert "description" not in serialized


def test_nexolith_summary_job_is_zero_safe_and_deterministic(tmp_path: Path) -> None:
    ticket_path = tmp_path / "tickets.csv"
    batch_path = tmp_path / "batches.csv"
    metrics_path = tmp_path / "metrics.csv"
    _write_csv(
        ticket_path,
        [
            {"dimension": dimension, "metric": metric, "value": "0"}
            for dimension, values in (
                ("severity", ("low", "medium", "high", "critical")),
                ("channel", ("chat", "email", "portal", "webhook")),
            )
            for metric in values
        ],
    )
    _write_csv(
        batch_path,
        [
            {
                "total_batches": "0",
                "total_tickets": "0",
                "average_batch_size": "0",
                "smallest_batch_size": "0",
                "largest_batch_size": "0",
            }
        ],
    )
    run = cast(Callable[[object], None], runpy.run_path(SUMMARY_JOB)["run"])
    context = SimpleNamespace(
        parameters={
            "ticket_metrics_path": str(ticket_path),
            "batch_metrics_path": str(batch_path),
            "metrics_path": str(metrics_path),
        }
    )

    run(context)
    first = metrics_path.read_bytes()
    run(context)

    assert metrics_path.read_bytes() == first
    with metrics_path.open(newline="", encoding="utf-8") as handle:
        metrics = {
            (row["dimension"], row["metric"]): row["value"] for row in csv.DictReader(handle)
        }
    assert metrics[("summary", "total_tickets")] == "0"
    assert metrics[("summary", "total_batches")] == "0"
    assert metrics[("summary", "average_batch_size")] == "0.00"
    assert metrics[("summary", "high_priority_share_percent")] == "0.00"


def test_publication_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NEXODESK_PIPELINE_DATABASE_URL", raising=False)
    run = cast(Callable[[object], None], runpy.run_path(PUBLICATION_JOB)["run"])

    with pytest.raises(RuntimeError, match="NEXODESK_PIPELINE_DATABASE_URL is required"):
        run(SimpleNamespace())
