# CloudPulse Frontend Dashboard

React + Vite + TypeScript + Tailwind CSS + Recharts web interface for CloudPulse.

## Environment Variables

Copy `.env.example` to `.env`:

```env
VITE_API_BASE_URL=http://localhost:8000
VITE_POLL_INTERVAL_MS=15000
```

- `VITE_API_BASE_URL` (required): Base URL of the FastAPI backend (e.g., `http://localhost:8000` locally or `https://<backend-host>` in production).
- `VITE_POLL_INTERVAL_MS` (optional): Auto-refresh interval in milliseconds when the browser tab is visible (defaults to `15000`).

## Local Development

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

## Verification Commands

```powershell
npm run typecheck
npm run lint
npm test
npm run build
```

## Authentication & API Integration Notes

- Admin JWT tokens from `POST /api/v1/auth/login` are stored in `sessionStorage` for the active browser session and attached via `Authorization: Bearer <token>`.
- `401 Unauthorized` responses automatically clear the active session and redirect to `/login`.
- Fleet overview summaries and individual machine current utilization cards derive real latest readings from `GET /api/v1/machines`, `GET /api/v1/alerts`, and `GET /api/v1/metrics/{machine_id}/history` (since `GET /api/v1/metrics/summary` and `GET /api/v1/machines/{id}/metrics/current` are not yet implemented in the backend).
