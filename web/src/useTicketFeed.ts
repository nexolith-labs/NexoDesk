import { useEffect, useMemo, useState } from "react";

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
  const [error, setError] = useState<string | null>(null);
  const [connection, setConnection] = useState<ConnectionState>("connecting");

  useEffect(() => {
    let active = true;
    const controller = new AbortController();

    const refresh = async () => {
      try {
        const current = await fetchRecentTickets(controller.signal);
        if (active) {
          setTickets(uniqueTickets(current));
          setError(null);
        }
      } catch (cause) {
        if (active && !(cause instanceof DOMException && cause.name === "AbortError")) {
          setError(cause instanceof Error ? cause.message : "Ticket service is unavailable.");
        }
      }
    };

    void refresh();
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
      controller.abort();
      source.close();
    };
  }, []);

  const latestBatch = useMemo(() => tickets?.[0]?.batch_id ?? null, [tickets]);
  return { tickets, error, connection, latestBatch };
}
