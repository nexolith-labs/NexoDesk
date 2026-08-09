# NexoDesk web interface

The React interface is an early local demonstration. It displays recent synthetic tickets from the
API and uses Server-Sent Events to refetch authoritative database state without manual refresh.

```bash
npm ci
npm run dev
```

Vite binds strictly to `127.0.0.1:5173` and proxies `/api` to the local API at
`http://127.0.0.1:8000`. Run `npm run lint`, `npm run typecheck`, `npm test`, and `npm run build`
before submitting changes.
