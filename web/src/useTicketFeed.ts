import { useEffect, useRef, useState } from "react";

import { fetchRecentTickets } from "./api";
import type { Ticket } from "./types";

export type ConnectionState = "connecting" | "connected" | "disconnected";

function uniqueTickets(tickets: Ticket[]): Ticket[] {
  const seen = new Set<string>();
  return tickets.filter((ticket) => {
    if (seen.has(ticket.id)) return false;
    seen.add(ticket.id);
    return true;
  });
}

export function useTicketFeed() {
  const [tickets, setTickets] = useState<Ticket[] | null>(null);
  const [totalCount, setTotalCount] = useState<number | null>(null);
  const [processedCount, setProcessedCount] = useState<number | null>(null);
  const [latestBatch, setLatestBatch] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [connection, setConnection] = useState<ConnectionState>("connecting");
  const latestRequest = useRef(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();

    const refresh = async () => {
      const request = ++latestRequest.current;
      try {
        const current = await fetchRecentTickets(controller.signal);
        if (active && request === latestRequest.current) {
          setTickets(uniqueTickets(current.tickets));
          setTotalCount(current.total_count);
          setProcessedCount(current.processed_count);
          setLatestBatch(current.latest_batch_id);
          setError(null);
        }
      } catch (cause) {
        if (
          active &&
          request === latestRequest.current &&
          !(cause instanceof DOMException && cause.name === "AbortError")
        ) {
          setError(cause instanceof Error ? cause.message : "Ticket service is unavailable.");
        }
      }
    };

    void refresh();
    const polling = window.setInterval(() => void refresh(), 2_000);
    const source = new EventSource("/api/v1/ticket-events");
    source.onopen = () => {
      if (active) {
        setConnection("connected");
        void refresh();
      }
    };
    source.onerror = () => {
      if (active) setConnection("disconnected");
    };
    const refreshFromEvent = () => void refresh();
    source.addEventListener("ticket_batch_committed", refreshFromEvent);
    source.addEventListener("resync", refreshFromEvent);

    return () => {
      active = false;
      latestRequest.current += 1;
      controller.abort();
      window.clearInterval(polling);
      source.close();
    };
  }, []);

  return { tickets, totalCount, processedCount, error, connection, latestBatch };
}
