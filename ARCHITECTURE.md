# Architecture

Browser/PWA communicates with FastAPI over HTTP and authenticated WebSocket. FastAPI stores queue and account state in SQLite, delegates local transfers to the separately supervised aria2 RPC service, and uses AllDebrid for debrid/torrent/streaming resolution. Queue status calls are batched, WebSocket snapshots are emitted only when state changes, and AllDebrid network waits do not retain SQLite connections. Optional direct YouTube transfers run in isolated yt-dlp subprocesses so analysis and post-processing do not block the queue loop. The frontend is framework-free Vanilla JS.

This project is designed for a single self-hosted user. SQLite and the current service model are intentional for that scope.

## Data flow

1. The browser submits sources for duplicate checks. The user resolves conflicts before commit.
2. AllDebrid resolves supported sources. The scheduler checks destination access and storage reservations before dispatch.
3. aria2 writes to disk and reports progress over local RPC. Direct YouTube jobs use a separate engine.
4. The UI receives queue snapshots. When the socket is down it polls for revisions. History and optional media refresh follow completion.

## Boundaries for contributors

Keep credentials server-side. Do not log source links, signed URLs or cookies. Validate paths before file operations and preserve ambiguous partial data. Run filesystem work away from the API event loop.

## API orientation

Authenticated browser requests use the same origin. `GET /api/downloads/` returns the queue, `GET /api/downloads/snapshot` supports revision polling, and `GET /api/settings/runtime-status` reports service state. These are internal endpoints and may evolve. Consult the corresponding handlers under `backend/routers/` before integrating.
