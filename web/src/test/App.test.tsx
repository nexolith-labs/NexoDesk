import { act, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../App";
import type { Ticket } from "../types";

class MockEventSource {
  static latest: MockEventSource | null = null;
  readonly listeners = new Map<string, Set<EventListener>>();
  onopen: ((event: Event) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  readonly url: string;

  constructor(url: string | URL) {
    this.url = String(url);
    MockEventSource.latest = this;
  }

  addEventListener(type: string, listener: EventListenerOrEventListenerObject) {
    const callable = typeof listener === "function" ? listener : listener.handleEvent.bind(listener);
    const listeners = this.listeners.get(type) ?? new Set<EventListener>();
    listeners.add(callable);
    this.listeners.set(type, listeners);
  }

  close() {
    this.listeners.clear();
  }

  emit(type: string) {
    const event = new Event(type);
    this.listeners.get(type)?.forEach((listener) => {
      listener(event);
    });
  }

  open() {
    this.onopen?.(new Event("open"));
  }

  fail() {
    this.onerror?.(new Event("error"));
  }
}

const ticket = (id: string, batchId = "batch-0001"): Ticket => ({
  id,
  external_id: `external-${id}`,
  subject: `Synthetic report ${id}`,
  description: `Synthetic demonstration ticket ${id}; contains no personal data.`,
  channel: "portal",
  severity: "medium",
  status: "new",
  batch_id: batchId,
  source_at: "2025-01-01T00:00:00Z",
  received_at: "2025-01-01T00:01:00Z",
});

function response(
  tickets: Ticket[],
  totalCount = tickets.length,
  processedCount = tickets.length,
  latestBatchId = tickets[0]?.batch_id ?? null,
): Response {
  return new Response(
    JSON.stringify({
      total_count: totalCount,
      processed_count: processedCount,
      latest_batch_id: latestBatchId,
      tickets,
    }),
    {
    status: 200,
    headers: { "Content-Type": "application/json" },
    },
  );
}

describe("NexoDesk live inbox", () => {
  beforeEach(() => {
    MockEventSource.latest = null;
    vi.stubGlobal("EventSource", MockEventSource);
  });

  it("shows loading and then the empty inbox", async () => {
    let resolveFetch: ((value: Response) => void) | undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>((resolve) => (resolveFetch = resolve))),
    );
    render(<App />);
    expect(screen.getByText("Loading recent tickets…")).toBeInTheDocument();
    resolveFetch?.(response([]));
    expect(
      await screen.findByText("No tickets have been processed by Nexolith yet."),
    ).toBeInTheDocument();
  });

  it("renders initial tickets and accessible rows", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response([ticket("one")])));
    render(<App />);
    const row = await screen.findByRole("article", { name: "Ticket: Synthetic report one" });
    expect(row).toHaveAttribute("tabindex", "0");
    expect(screen.getByText("Synthetic report one")).toBeInTheDocument();
    expect(screen.getAllByText("1")).toHaveLength(2);
  });

  it("shows the authoritative total beyond the recent-ticket window", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response([ticket("latest")], 137, 100)));
    render(<App />);
    expect(await screen.findByText("Synthetic report latest")).toBeInTheDocument();
    expect(screen.getByText("137")).toBeInTheDocument();
    expect(screen.getByText("100")).toBeInTheDocument();
    expect(screen.getByText("37")).toBeInTheDocument();
  });

  it("shows a newly received batch while processing remains pending", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response([], 10, 0, "batch-0042")));
    render(<App />);
    const summary = await screen.findByRole("region", { name: "Inbox summary" });
    expect(within(summary).getAllByText("10")).toHaveLength(2);
    expect(within(summary).getByText("0")).toBeInTheDocument();
    expect(screen.getByText("batch-00")).toBeInTheDocument();
    expect(
      screen.getByText("No tickets have been processed by Nexolith yet."),
    ).toBeInTheDocument();
  });

  it("refreshes from authoritative state after an SSE event", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response([ticket("one")]))
      .mockResolvedValue(response([ticket("two", "batch-0002"), ticket("one")]));
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    await screen.findByText("Synthetic report one");
    act(() => {
      MockEventSource.latest?.emit("ticket_batch_committed");
    });
    expect(await screen.findByText("Synthetic report two")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("deduplicates tickets by stable identifier", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(response([ticket("one"), ticket("one")], 1, 1)),
    );
    render(<App />);
    await screen.findByText("Synthetic report one");
    expect(screen.getAllByText("Synthetic report one")).toHaveLength(1);
    expect(screen.getAllByText("1")).toHaveLength(2);
  });

  it("announces disconnection and refreshes after reconnect", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response([ticket("one")]))
      .mockResolvedValue(response([ticket("two")]));
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    await screen.findByText("Synthetic report one");
    act(() => {
      MockEventSource.latest?.fail();
    });
    expect(screen.getByRole("status")).toHaveTextContent("Live connection interrupted");
    act(() => {
      MockEventSource.latest?.open();
    });
    expect(await screen.findByText("Synthetic report two")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("API connected")).toBeInTheDocument();
    });
  });

  it("does not let an older refresh overwrite newer authoritative state", async () => {
    let resolveFirst: ((value: Response) => void) | undefined;
    let resolveSecond: ((value: Response) => void) | undefined;
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(
        () => new Promise<Response>((resolve) => (resolveFirst = resolve)),
      )
      .mockImplementationOnce(
        () => new Promise<Response>((resolve) => (resolveSecond = resolve)),
      );
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    act(() => {
      MockEventSource.latest?.open();
    });
    resolveSecond?.(response([ticket("new", "batch-new")], 20, 20, "batch-new"));
    expect(await screen.findByText("Synthetic report new")).toBeInTheDocument();

    resolveFirst?.(response([ticket("old", "batch-old")], 10, 10, "batch-old"));
    await waitFor(() => {
      expect(screen.getByText("Synthetic report new")).toBeInTheDocument();
      expect(screen.queryByText("Synthetic report old")).not.toBeInTheDocument();
      expect(screen.getAllByText("20")).toHaveLength(2);
    });
  });

  it("shows a safe failure state", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("bad", { status: 503 })));
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Ticket service is unavailable");
    expect(screen.queryByText(/traceback/i)).not.toBeInTheDocument();
  });

  it("labels the project as an early local demonstration", () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response([])));
    render(<App />);
    expect(screen.getByText("Early local demonstration")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "NexoDesk" })).toBeInTheDocument();
  });
});
