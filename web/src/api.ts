import type { Ticket, TicketListResponse } from "./types";

function isTicket(value: unknown): value is Ticket {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate.id === "string" &&
    typeof candidate.subject === "string" &&
    typeof candidate.channel === "string" &&
    typeof candidate.severity === "string" &&
    candidate.status === "new" &&
    typeof candidate.batch_id === "string" &&
    typeof candidate.received_at === "string"
  );
}

export async function fetchRecentTickets(signal?: AbortSignal): Promise<Ticket[]> {
  const response = await fetch("/api/v1/tickets?limit=100", {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw new Error("Ticket service is unavailable.");
  const payload: unknown = await response.json();
  if (
    typeof payload !== "object" ||
    payload === null ||
    !("tickets" in payload) ||
    !Array.isArray((payload as TicketListResponse).tickets) ||
    !(payload as TicketListResponse).tickets.every(isTicket)
  ) {
    throw new Error("Ticket service returned an unexpected response.");
  }
  return (payload as TicketListResponse).tickets;
}
