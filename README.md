# QueueLess

QueueLess is a full stack queue and appointment manager built as an interview portfolio project. Customers can discover services, book appointments, join a live queue and follow their position. Staff can serve a FIFO queue and manage appointments.

![QueueLess home page](screenshots/home-page.png)

## Product walkthrough

- Customers register and sign in with JWT authentication.
- Services are discoverable across organizations.
- Appointment bookings prevent overlapping reservations for a service.
- Queue tokens are allocated in order; staff call and complete one entry at a time.
- Authenticated WebSockets send queue state changes to connected customers.
- Staff are assigned to one organization and can only manage that organization's appointments, services, and queues.
- Admins can manage organizations and access all organization records.

See [screenshots](screenshots/) for customer and staff workflows.

## Architecture

```text
React + Vite ── REST / WebSocket ── FastAPI ── SQLAlchemy ── PostgreSQL
     │                                  │
Static host                     Render web service
```

The backend contains auth, organization, service, appointment, and queue API modules. Alembic manages schema changes. Its initial revision can adopt the original pre-Alembic tables and keeps existing data; with one organization it assigns existing staff to that organization. The baseline downgrade is intentionally non-destructive. WebSocket messages are sent to connected clients by the current API process; this is suitable for a single-instance demo. Multi-instance fan-out would need a shared broker such as Redis.

## How a request moves through the system

```mermaid
sequenceDiagram
    participant C as Customer browser
    participant A as FastAPI
    participant D as PostgreSQL
    participant S as Staff browser
    C->>A: Register or log in
    A->>D: Save account / verify Argon2 hash
    A-->>C: Return expiring JWT
    C->>A: Book service with JWT
    A->>D: Lock service, check overlap, insert appointment
    C->>A: Join queue with JWT
    A->>D: Lock service, allocate next token
    A-->>C: Queue entry
    S->>A: Call next with staff JWT
    A->>D: Lock service and advance FIFO entry
    A-->>C: Authenticated WebSocket event
    C->>A: Refresh own queue position
```

### Database records

```text
Organization 1 ── many Services
Service 1 ── many Appointments
Service 1 ── many QueueEntries
User 1 ── many Appointments / QueueEntries
Organization 1 ── many Staff Users
```

Appointment records move from `booked` to `completed` or `cancelled`. Queue entries move from `waiting` to `serving` to `completed`. Services are deactivated instead of deleted, preserving appointment and queue history. All timestamps are stored as timezone-aware UTC values; the browser renders them in the viewer's local timezone.

## Run locally

### Docker (recommended)

Install Docker Desktop, then from the repository root run:

```powershell
docker compose up --build
```

Open the app at `http://localhost:5173` and the API docs at `http://localhost:8000/docs`. Compose starts PostgreSQL, applies migrations, and creates an idempotent sample clinic catalogue.

If the API image fails while pip contacts `pypi.org`, check whether a container can reach the package index:

```powershell
docker run --rm python:3.12-slim python -c "import urllib.request; print(urllib.request.urlopen('https://pypi.org/simple/fastapi/', timeout=15).status)"
```

If that fails with DNS or connection errors, fix Docker Desktop's network/DNS settings (Settings → Docker Engine; use DNS servers allowed by your network), apply the change, restart Docker Desktop, and retry `docker compose up --build`. Changing pip retry counts cannot fix a container with no DNS/network access.

### Run without Docker

1. Start PostgreSQL and create a database.
2. Copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL` and a random `SECRET_KEY`.
3. In a terminal:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
python -m app.seed_demo
uvicorn app.main:app --reload
```

4. In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

The frontend uses `VITE_API_URL` (default `http://127.0.0.1:8000`). The backend uses `CORS_ORIGINS` as a JSON array.

## Demo accounts

There are no seeded passwords or backdoor accounts. Register through the app, then promote that account using the same database the app uses.

With Docker Compose:

For the seeded demo clinic, its organization ID is usually `1`; confirm it from `GET /organizations/` and pass `--organization-id 1`:

```powershell
docker compose exec api python -m app.promote_user your-email@example.com --role staff --organization-id 1
```

Without Docker, run this from `backend` so it reads `backend/.env`:

```powershell
python -m app.promote_user your-email@example.com --role staff --organization-id 1
```

Use `--role admin` to grant organization administration across the project. The command only promotes an existing user. Staff are scoped to one organization. For a hosted database, run it locally with `DATABASE_URL` pointed at that database; never commit connection strings or credentials.

## API overview

| Area | Routes |
| --- | --- |
| Authentication | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` |
| Organizations | `GET /organizations/`, admin-only `POST /organizations/` |
| Services | `GET /organizations/{id}/services`, staff service create/deactivate |
| Appointments | create/list/cancel; staff list/complete |
| Queue | join/status/next/complete and authenticated `WS /queue/{id}/ws` |
| Operations | `GET /health`, `GET /docs` |

## Quality checks

```powershell
cd frontend
npm run lint
npm run build
cd ..\backend
pip install -r requirements-dev.txt
pytest
```

GitHub Actions runs frontend lint/build and backend tests/bytecode checks on pushes and pull requests.

## Zero-cost deployment

The checked-in `render.yaml` defines a Render API service and static frontend. Use [Neon](https://neon.com/) for PostgreSQL. Neon currently lists a $0 no-time-limit tier with a 1 GB storage allowance; its free compute is usage limited and scales to zero. Render's free web services sleep after 15 minutes without inbound traffic, so the first request after idle can take around a minute. Render's free PostgreSQL expires after 30 days, so use Neon as the external database.

1. Create a Neon project and copy its pooled PostgreSQL connection URL.
2. In Render, create a Blueprint from this GitHub repository. Provide the Neon `DATABASE_URL` when prompted. Render generates the API secret and wires the public API URL into the frontend build automatically. The API accepts cross-origin requests without cookies; every private operation still requires its bearer token.
3. Render runs Alembic migrations and seeds the sample catalogue on API startup. Register a user, then promote it to staff using the trusted command above.
4. Check `https://<api-host>/health` and visit the frontend URL.

The exact `onrender.com` names are assigned during setup. Free hosting is appropriate for a portfolio demo, not an availability guarantee: Render sleeps while idle, and Neon can suspend compute when free usage is exhausted. Keep a local backup of any data you care about.

## Security and design notes

- Public registration always creates a customer. Role assignment is an explicit trusted operation.
- Passwords are hashed with Argon2. Tokens expire after 60 minutes.
- Staff/admin authorization is enforced by the API; organization creation is admin-only.
- WebSocket handshakes require a valid token and an active queue membership or staff role.
- Production configuration rejects weak default secrets and SQLite.
- Appointment creation locks its service row while checking overlap. Queue token assignment and advancement serialize on the service row in PostgreSQL.
- CORS is configured per environment; secrets belong in the host's environment settings.

Known scaling work: WebSocket broadcasts are process-local; add Redis pub/sub before running multiple API instances. Add rate limiting and a refresh-token flow before handling sensitive production traffic. The free hosted setup is intended for a public showcase.

## Stack

React 19, Vite, Axios, FastAPI, Pydantic, SQLAlchemy, PostgreSQL, Alembic, JWT, Argon2, WebSockets, Docker, GitHub Actions.
