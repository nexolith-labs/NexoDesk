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

export async function fetchRecentTickets(signal?: AbortSignal): Promise<TicketListResponse> {
  const response = await fetch("/api/v1/tickets?limit=100", {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw new Error("Ticket service is unavailable.");
  const payload: unknown = await response.json();
  if (
    typeof payload !== "object" ||
    payload === null ||
    !("total_count" in payload) ||
    !Number.isSafeInteger((payload as TicketListResponse).total_count) ||
    (payload as TicketListResponse).total_count < 0 ||
    !("processed_count" in payload) ||
    !Number.isSafeInteger((payload as TicketListResponse).processed_count) ||
    (payload as TicketListResponse).processed_count < 0 ||
    (payload as TicketListResponse).processed_count >
      (payload as TicketListResponse).total_count ||
    !("latest_batch_id" in payload) ||
    ((payload as TicketListResponse).latest_batch_id !== null &&
      typeof (payload as TicketListResponse).latest_batch_id !== "string") ||
    !("tickets" in payload) ||
    !Array.isArray((payload as TicketListResponse).tickets) ||
    !(payload as TicketListResponse).tickets.every(isTicket)
  ) {
    throw new Error("Ticket service returned an unexpected response.");
  }
  return payload as TicketListResponse;
}
