import { useTicketFeed } from "./useTicketFeed";

function formatArrival(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(new Date(value));
}

export function App() {
  const { tickets, totalCount, processedCount, error, connection, latestBatch } = useTicketFeed();
  const pendingCount =
    totalCount === null || processedCount === null ? null : totalCount - processedCount;

  return (
    <div className="app-shell">
      <header className="masthead">
        <div className="brand-mark" aria-hidden="true">
          ND
        </div>
        <div>
          <p className="eyebrow">Early local demonstration</p>
          <h1>NexoDesk</h1>
          <p className="subtitle">Realtime synthetic ticket inbox</p>
        </div>
        <div className={`connection connection--${connection}`} aria-live="polite">
          <span aria-hidden="true" />
          API {connection}
        </div>
      </header>

      <main>
        <section className="summary" aria-label="Inbox summary">
          <div>
            <span>Received</span>
            <strong aria-live="polite">{totalCount ?? "—"}</strong>
          </div>
          <div>
            <span>Processed by Nexolith</span>
            <strong aria-live="polite">{processedCount ?? "—"}</strong>
          </div>
          <div>
            <span>Pending pipeline</span>
            <strong aria-live="polite">{pendingCount ?? "—"}</strong>
          </div>
          <div>
            <span>Latest batch</span>
            <strong className="batch-id">{latestBatch?.slice(0, 8) ?? "—"}</strong>
          </div>
          <p>
            Synthetic data only. Database state is authoritative after a connection interruption.
          </p>
        </section>

        <section className="inbox" aria-labelledby="inbox-title" aria-busy={tickets === null}>
          <div className="section-heading">
            <div>
              <p className="eyebrow">Incoming reports</p>
              <h2 id="inbox-title">Live inbox</h2>
            </div>
            {connection === "disconnected" && (
              <p className="notice" role="status">
                Live connection interrupted. Reconnecting…
              </p>
            )}
          </div>

          {tickets === null && !error && <p className="state">Loading recent tickets…</p>}
          {error && (
            <p className="state state--error" role="alert">
              {error}
            </p>
          )}
          {tickets?.length === 0 && (
            <p className="state">No tickets have been processed by Nexolith yet.</p>
          )}
          {tickets && tickets.length > 0 && (
            <ul className="ticket-list">
              {tickets.map((ticket) => (
                <li key={ticket.id}>
                  <article className="ticket" tabIndex={0} aria-label={`Ticket: ${ticket.subject}`}>
                    <div className="ticket-main">
                      <span className={`severity severity--${ticket.severity}`}>
                        {ticket.severity}
                      </span>
                      <h3>{ticket.subject}</h3>
                      <p>{ticket.description}</p>
                    </div>
                    <dl>
                      <div>
                        <dt>Channel</dt>
                        <dd>{ticket.channel}</dd>
                      </div>
                      <div>
                        <dt>Status</dt>
                        <dd>{ticket.status}</dd>
                      </div>
                      <div>
                        <dt>Arrived</dt>
                        <dd>{formatArrival(ticket.received_at)}</dd>
                      </div>
                    </dl>
                  </article>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </div>
  );
}
