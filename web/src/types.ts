export type TicketChannel = "chat" | "email" | "portal" | "webhook";
export type TicketSeverity = "low" | "medium" | "high" | "critical";
export type TicketStatus = "new";

export interface Ticket {
  id: string;
  external_id: string;
  subject: string;
  description: string;
  channel: TicketChannel;
  severity: TicketSeverity;
  status: TicketStatus;
  batch_id: string;
  source_at: string;
  received_at: string;
}

export interface TicketListResponse {
  total_count: number;
  processed_count: number;
  latest_batch_id: string | null;
  tickets: Ticket[];
}
