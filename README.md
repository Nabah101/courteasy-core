# Courteasy Core

Courteasy Core is a source-available tennis court booking app for a single club.
Members can find a free court, book a match with other members or guests, and
cancel before play starts. Administrators approve accounts and manage courts.
The interface is in German.

[Try the demo](https://demo.courteasy.de) · [How concurrent bookings work](docs/concurrency.md) · [Contributing](CONTRIBUTING.md)

## Quickstart with Docker Compose

Start Docker and use a recent Docker Compose v2 or later. Run the following
commands from the repository root in a POSIX shell with Python 3 installed.

### 1. Generate local credentials

Run this once on a fresh checkout. It fills the blank fields in
[.env.example](.env.example) with independent random values and refuses to
overwrite an existing `.env`. Keep that file private.

```sh
python3 - <<'PY'
import secrets
from pathlib import Path

with Path(".env").open("x") as output:
    Path(".env").chmod(0o600)
    for line in Path(".env.example").read_text().splitlines():
        print(line + secrets.token_hex(32) if line.endswith("=") else line, file=output)
PY
```

### 2. Start the stack

```sh
docker compose up --build -d --wait
docker compose ps -a
```

Open [Courteasy Core](http://localhost:8095). If the port is busy, change
`WEB_PORT` in `.env` before starting. The web server binds to loopback and
uses HTTP for local development. Use only synthetic data in this setup.

PostgreSQL starts first. The `init` service runs Alembic migrations and seeds
three courts and three accounts for the fictional **TC Wolkenraster**. An
`init` exit code of zero means setup succeeded. The API and web server then start.

| Role | Sign-in address | Password field in `.env` |
| --- | --- | --- |
| Member | `player@example.org` | `SEED_MEMBER_PASSWORD` |
| Playing partner | `partner@example.org` | `SEED_MEMBER_PASSWORD` |
| Administrator | `admin@example.org` | `SEED_ADMIN_PASSWORD` |

### 3. Book a court

Sign in as the member and open **Plätze**. Choose tomorrow and select a
**Frei** slot. Choose **Einzel**, search for **Mitglied 02**, select the
result, then press **Verbindlich buchen**. Both players can see the match
under **Buchungen**. Either player can cancel it before it starts.

To try the approval flow, register a new account and sign in as the
administrator. Open **Profil → Verwaltung** and select **Freigeben**.

For an automated check on a fresh stack, run `python3 scripts/check_compose.py`.
It signs in through the web proxy, creates a solo booking for tomorrow at
12:00 UTC, verifies that it appears and cancels it. The cancelled row remains
in the database.

Stop the stack with `docker compose down`. The named volume retains your data.
On subsequent starts, the seed skips installations with existing users or courts.
Changing the seed passwords in `.env` does not reset existing accounts.

## Booking rules

The calendar uses 30-minute slots and displays 07:00–22:00 in Europe/Berlin.
Members can book today and the next 13 calendar days. Administrators have no
14-day limit.

| Mode | Players including the booker | Duration |
| --- | ---: | --- |
| Solo | 1 | 30 or 60 minutes |
| Einzel · singles | 2 | 30, 60 or 90 minutes |
| Doppel · doubles | 4 | 30, 60, 90 or 120 minutes |

Each member can hold up to 120 minutes of future reservations. Playing
partners count toward their own quotas. Matches involving an administrator
are exempt from the quota. Guests occupy a player position without storing a
name. A member cannot play on two courts at once.

## Architecture

| Layer | Implementation |
| --- | --- |
| Web | React 19, TypeScript, Mantine and Vite. Caddy serves the build and forwards `/api` requests to FastAPI on the same origin. |
| API | FastAPI validates requests, authenticates users with an HTTP-only session cookie and checks roles. [Booking rules](app/core/booking_rules.py) determine the end time on the server. |
| Storage | SQLAlchemy 2 and asyncpg connect to PostgreSQL 16. Alembic manages the schema. Timestamps are stored as UTC instants and local day boundaries account for daylight saving time. |

### What happens if two people book the same slot?

A parallel test exposed a deadlock when both requests held shared court locks
and reached the GiST exclusion check together. The API now locks the court
row exclusively before locking the participating members in ID order.
PostgreSQL enforces the final overlap check. One request succeeds with HTTP
201 and the other receives HTTP 409. Adjacent reservations can share an end
and start time. See the [concurrency notes](docs/concurrency.md) and
[regression tests](tests/test_bookings.py).

## Standalone demo

With a recent Node.js 22 release and npm, run the demo without an API or database.

```sh
cd frontend
npm ci
VITE_DEMO=1 npm run dev
```

Open the URL Vite prints. Switch between member and administrator views.
The demo uses an in-memory adapter and resets on reload. Use the Compose
stack to exercise authentication and database concurrency.

## Verification

The [CI workflow](.github/workflows/ci.yml) runs pytest against PostgreSQL,
checks Python with Ruff, runs frontend tests, lint and type checking, builds
both frontend variants and scans Git history with Gitleaks.

For local backend tests, use Python 3.12 and a dedicated, empty PostgreSQL
database named `core_test`. Set `TEST_DATABASE_URL` to its SQLAlchemy
`postgresql+asyncpg` URL. The test role needs permission to install
`btree_gist` and create disposable databases for migration and concurrency tests.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-dev.txt
ruff check app tests alembic scripts
DATABASE_URL="${TEST_DATABASE_URL:?Set TEST_DATABASE_URL first}" python -m alembic upgrade head
python -m pytest -q
```

Run the frontend checks from the repository root.

```sh
cd frontend
npm ci
npm run lint
npm test
npm run typecheck
npm run build
npm run build:demo
```

## Editions

**Courteasy Core** is the source-available single-club edition. The
[PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0)
permits noncommercial use under its terms. See [LICENSE](LICENSE) for the
required notice.

An extended **commercial edition** is available. For inquiries, visit
[Navid Bahrami’s GitHub profile](https://github.com/Nabah101).

## Credits

The native iOS and Android app of the commercial edition was built by
[@ttuhin03](https://github.com/ttuhin03). It is not part of this repository.
