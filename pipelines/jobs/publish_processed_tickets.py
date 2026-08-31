from __future__ import annotations

import os

from sqlalchemy import create_engine, text


def run(_context: object) -> None:
    connection_url = os.environ.get("NEXODESK_PIPELINE_DATABASE_URL")
    if not connection_url:
        raise RuntimeError("NEXODESK_PIPELINE_DATABASE_URL is required")

    engine = create_engine(connection_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO nexolith_processed_tickets (ticket_id, processed_at)
                    SELECT tickets.id, CURRENT_TIMESTAMP
                    FROM tickets
                    LEFT JOIN nexolith_processed_tickets processed
                      ON processed.ticket_id = tickets.id
                    WHERE processed.ticket_id IS NULL
                    ON CONFLICT (ticket_id) DO NOTHING
                    """
                )
            )
    finally:
        engine.dispose()
