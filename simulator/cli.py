from __future__ import annotations

import time
from typing import Annotated

import typer

from simulator.client import SimulatorRequestError, submit_batch
from simulator.generator import GeneratorConfig, SyntheticTicketGenerator

app = typer.Typer(add_completion=False, no_args_is_help=False)


@app.command()
def run(
    min_batch_size: Annotated[int, typer.Option(min=10, max=100)] = 10,
    max_batch_size: Annotated[int, typer.Option(min=10, max=100)] = 100,
    min_interval_seconds: Annotated[float, typer.Option(min=0)] = 10.0,
    max_interval_seconds: Annotated[float, typer.Option(min=0)] = 180.0,
    seed: Annotated[int | None, typer.Option()] = None,
    once: Annotated[bool, typer.Option("--once", help="Generate one batch and stop.")] = False,
    api_url: Annotated[
        str, typer.Option(help="Local NexoDesk ingestion endpoint.")
    ] = "http://127.0.0.1:8000/api/v1/ticket-batches",
    timeout_seconds: Annotated[float, typer.Option(min=0.1, max=60)] = 5.0,
) -> None:
    """Send obviously synthetic ticket batches to a local NexoDesk API."""
    try:
        config = GeneratorConfig(
            min_batch_size=min_batch_size,
            max_batch_size=max_batch_size,
            min_interval_seconds=min_interval_seconds,
            max_interval_seconds=max_interval_seconds,
        )
    except ValueError as exc:
        typer.echo(f"Invalid simulator configuration: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    generator = SyntheticTicketGenerator(seed, config)
    try:
        while True:
            batch = generator.next_batch()
            result = submit_batch(api_url, batch, timeout_seconds=timeout_seconds)
            action = "replayed" if result.replayed else "accepted"
            typer.echo(f"Batch {result.batch_id}: {action} {result.accepted_count} tickets.")
            if once:
                return
            time.sleep(generator.next_interval())
    except SimulatorRequestError as exc:
        typer.echo(f"Simulator stopped: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    except KeyboardInterrupt:
        typer.echo("Simulator stopped.")


if __name__ == "__main__":
    app()
