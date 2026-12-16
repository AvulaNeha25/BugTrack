# BugTrack

BugTrack is a REST API for reporting, assigning, and resolving bugs. It uses FastAPI, synchronous SQLAlchemy 2.x, Alembic, and Pydantic v2. SQLite is the default database. Authentication uses bcrypt password hashes and PyJWT bearer tokens.

## Windows setup

Run these commands in PowerShell from the repository root with Python 3.11 or later. Calling the virtual environment's Python directly works without changing PowerShell's execution policy.

```powershell
python --version
python -m venv .venv
$bugTrackPython = '.\.venv\Scripts\python.exe'
& $bugTrackPython -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
& $bugTrackPython -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set `JWT_SECRET` in `.env` to the generated value. Then apply the migration and start the server.

```powershell
& $bugTrackPython -m alembic upgrade head
& $bugTrackPython -m uvicorn app.main:app --reload
```

Open [Swagger UI](http://127.0.0.1:8000/docs) for request and response examples. The public [health endpoint](http://127.0.0.1:8000/health) returns `{"status":"ok"}` when the API is responding.

After migrating, create the first admin from a separate PowerShell window at the repository root. Use a new email address. The script prompts for the password and confirmation.

```powershell
.\.venv\Scripts\python.exe -m scripts.create_admin --name "BugTrack Admin" --email "admin@example.com"
```

### Environment variables

PowerShell environment variables take precedence over values in `.env`. Restart the server after changing settings. Keep `.env` and database files local. Git ignores them.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./bugtrack.db` | SQLAlchemy database URL. The development SQLite file is relative to the working directory. |
| `JWT_SECRET` | Set locally | A secret of at least 32 characters. Required to issue and verify bearer tokens. |
| `JWT_EXPIRE_MINUTES` | `30` | Access token lifetime in minutes. Set a positive integer. |

## API endpoints

Call `POST /auth/login` with a JSON body containing `email` and `password`. Send the returned access token as `Authorization: Bearer <token>` on authenticated requests. In Swagger UI, paste the access token into **Authorize**.

| Method | Path | Access | Behavior |
| --- | --- | --- | --- |
| GET | `/health` | Public | Check API liveness. |
| POST | `/auth/register` | Public | Accept `name`, `email`, and `password`. Create an account with role `user`. |
| POST | `/auth/login` | Public | Exchange valid credentials for a bearer token. |
| GET | `/auth/me` | Authenticated | Return the current user's profile. |
| POST | `/bugs` | Authenticated | Accept `title`, `description`, and `priority`. Create an open, unassigned bug. |
| GET | `/bugs` | Authenticated | List bugs, newest first, with optional filters and pagination. |
| GET | `/bugs/{id}` | Authenticated | Get a bug by ID. |
| PUT | `/bugs/{id}` | Reporter or admin | Replace `title`, `description`, and `priority`. Send all three fields. |
| PATCH | `/bugs/{id}/status` | Reporter, assignee, or admin | Accept `status` and apply an allowed transition. |
| PATCH | `/bugs/{id}/assign` | Admin | Set `assigned_to` to a user ID or pass `null` to clear the assignment. |
| DELETE | `/bugs/{id}` | Admin | Soft-delete the bug and return an empty `204` response. |
| POST | `/bugs/{id}/comments` | Authenticated | Accept `content` and add a comment. |
| GET | `/bugs/{id}/comments` | Authenticated | List comments in posting order. |
| GET | `/bugs/{id}/history` | Authenticated | List recorded creation, priority, assignment, and status events in order. |
| GET | `/dashboard/summary` | Authenticated | Return `total`, `by_status`, and `by_priority`, including zero-count categories. |

### Filters and pagination

`GET /bugs` accepts `status`, `priority`, `assigned_to`, `reported_by`, and `search`. Filters combine with AND. `search` matches a case-insensitive substring of the title. Priorities are `LOW`, `MEDIUM`, `HIGH`, and `CRITICAL`.

`page` starts at 1. `page_size` defaults to 20 and accepts 1 through 100. The response contains `items`, `total`, `page`, and `page_size`. `total` counts all matches before pagination. Soft-deleted bugs are excluded from API reads, including comments, history, and dashboard counts.

```powershell
$loginBody = @{
    email = 'admin@example.com'
    password = 'your-admin-password'
} | ConvertTo-Json
$token = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/auth/login' -ContentType 'application/json' -Body $loginBody
$headers = @{ Authorization = "Bearer $($token.access_token)" }
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/bugs?status=OPEN&priority=HIGH&page=1&page_size=20' -Headers $headers
```

### Status transitions

| Current | Allowed next status |
| --- | --- |
| `OPEN` | `IN_PROGRESS` |
| `IN_PROGRESS` | `OPEN`, `RESOLVED` |
| `RESOLVED` | `CLOSED`, `OPEN` |
| `CLOSED` | `OPEN` |

Entering `RESOLVED` sets `resolved_at`. Closing a resolved bug preserves that value, and reopening clears it. Creation and changes to priority, assignment, or status are recorded in the same transaction as the bug write.

Errors use a JSON `detail` field. A `400` covers invalid transitions and duplicate registration, `401` covers invalid credentials or a missing, invalid, or expired token, `403` covers permission failures, and `404` covers missing resources and soft-deleted bugs. A `422` contains a list of field validation errors.

## Architecture

| Path | Responsibility |
| --- | --- |
| `app/main.py`, `app/routers/` | FastAPI setup and routes for auth, bugs, comments, and the dashboard. |
| `app/core/` | Environment settings, password hashing, JWTs, and authorization dependencies. |
| `app/database.py`, `app/models/` | Synchronous SQLAlchemy sessions and models for users, bugs, comments, and bug history. SQLite foreign keys are enabled on each connection. |
| `app/schemas/` | Pydantic request validation and response models. |
| `app/services/bug_service.py` | Status rules and shared bug and history operations. |
| `alembic/` | Database schema migrations. |
| `scripts/create_admin.py`, `tests/` | Admin bootstrap and pytest API tests. |

## Tests

Run from the repository root. FastAPI TestClient uses a temporary SQLite file with tables reset between tests, separate from the development database.

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Switch to MySQL

Use an existing MySQL database and a user with permission to run the migrations. Set `DATABASE_URL` in `.env` to `mysql+pymysql://user:pass@host/db`, replacing the placeholders. Percent-encode special characters in the username or password.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The URL selects the database for subsequent requests. Alembic creates the MySQL schema. Moving existing SQLite records requires a separate data migration. Run the admin bootstrap against the MySQL database if it needs an admin.
