<p align="center">
  <img src="assets/banner.png" alt="TaskForge — Project Preview" width="100%"/>
</p>

<h1 align="center">TaskForge</h1>

<p align="center">
  <a href="https://readme-typing-svg.demolab.com">
    <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&duration=3000&pause=1000&color=0891B2&center=true&vCenter=true&width=700&lines=Advisory+Per-Host+Locks+%7C+Zero+Concurrent+Conflicts;Idempotent+Webhooks+%7C+State+Machine+Integrity;Approval+Workflow+%7C+Host+Block+Enforcement;5+Services+%7C+docker+compose+up+%7C+Done" alt="Typing SVG"/>
  </a>
</p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12"/></a>
  <a href="https://fastapi.tiangolo.com"><img src="https://img.shields.io/badge/FastAPI-0.129+-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI"/></a>
  <a href="https://www.postgresql.org"><img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL 16"/></a>
  <a href="https://redis.io"><img src="https://img.shields.io/badge/Redis-7-DC382D?style=for-the-badge&logo=redis&logoColor=white" alt="Redis 7"/></a>
  <a href="https://docs.celeryq.dev"><img src="https://img.shields.io/badge/Celery-5.4+-37814A?style=for-the-badge&logo=celery&logoColor=white" alt="Celery"/></a>
  <a href="https://www.docker.com"><img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker Compose"/></a>
</p>

<p align="center">
  <img src="https://skillicons.dev/icons?i=python,fastapi,docker,postgres,redis,bash&theme=dark" alt="Tech Stack Icons"/>
</p>

<div align="center">
<details>
<summary><strong>Navigation</strong></summary>
<br>
<a href="#-the-problem">The Problem</a> · <a href="#-technical-highlights">Technical Highlights</a> · <a href="#-architecture">Architecture</a> · <a href="#-prerequisites">Prerequisites</a> · <a href="#-getting-started">Getting Started</a> · <a href="#-api-reference">API Reference</a> · <a href="#-quick-example">Quick Example</a> · <a href="#-environment-variables">Environment Variables</a> · <a href="#-testing">Testing</a> · <a href="#-project-structure">Project Structure</a>
</details>
</div>

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-the-problem"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:0d1117,50:7f1d1d,100:dc2626&height=80&section=header&text=The%20Problem&fontSize=22&fontColor=ffffff&fontAlignY=42&desc=Why%20fleet%20orchestration%20is%20hard&descSize=11&descColor=fca5a5&descAlignY=64&animation=fadeIn" width="100%" alt="The Problem"/>

<p align="center">
  <a href="https://readme-typing-svg.demolab.com">
    <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=20&duration=2500&pause=2000&color=FF6B6B&center=true&vCenter=true&width=550&height=35&lines=1000%2B+hosts.+Unstable+network.+One+webhook.;Two+workers.+Same+host.+Who+runs%3F;Lost+commands.+Duplicate+jobs.+Chaos.;We+solved+this.+For+real." alt="Problem Statement"/>
  </a>
</p>

Managing a fleet of 1000+ hosts through webhooks is a minefield. Commands arrive as HTTP callbacks — if you lose one, work disappears. If two workers pick the same host, you get conflicts. If a deploy needs approval but nobody gates it, production breaks. TaskForge solves the *hardest problems* in webhook-driven fleet orchestration: **guaranteed per-host exclusivity via advisory locks**, **idempotent job intake**, and **a strict state machine that never allows invalid transitions**.

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-technical-highlights"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:0891b2,50:4f46e5,100:6366f1&height=80&section=header&text=Technical%20Highlights&fontSize=22&fontColor=ffffff&fontAlignY=42&desc=What%20makes%20this%20system%20tick&descSize=11&descColor=c7d2fe&descAlignY=64&animation=fadeIn" width="100%" alt="Technical Highlights"/>

<table>
<tr>
<td width="33%" valign="top">

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=15&duration=2000&pause=999999&color=FF6B6B&vCenter=true&repeat=false&width=280&height=24&lines=%F0%9F%94%92+Advisory+Per-Host+Locks" alt="Advisory Per-Host Locks"/>

PostgreSQL `pg_advisory_xact_lock` ensures that only **one worker** processes a given host at a time. No race conditions. No conflicting commands. Ever.

</td>
<td width="33%" valign="top">

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=15&duration=2000&pause=999999&color=FF9F43&vCenter=true&repeat=false&width=280&height=24&lines=%F0%9F%94%84+State+Machine+Integrity" alt="State Machine Integrity"/>

Every execution follows a strict state machine with `ALLOWED_TRANSITIONS`. No status is ever set directly — all changes go through `transition_to()`, preventing invalid states.

</td>
<td width="33%" valign="top">

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=15&duration=2000&pause=999999&color=54A0FF&vCenter=true&repeat=false&width=280&height=24&lines=%E2%9C%85+Idempotent+Webhook+Intake" alt="Idempotent Webhook Intake"/>

`ON CONFLICT DO NOTHING` on `external_id` — resubmitting the same webhook returns the existing job with HTTP 200. Zero side effects, zero duplicates.

</td>
</tr>
</table>

**And also:**

- **Error Classification** — HTTP 502/503/504 trigger exponential backoff with jitter; 400/422 fail immediately. No wasted retries on permanent errors.
- **Batch Inserts** — Executions are inserted in configurable batches (default 500) for high-host-count jobs.
- **Dispatch-After-Commit** — Celery tasks are dispatched *after* the DB transaction commits, preventing orphaned queue messages on rollback.
- **Approval Workflow** — Dangerous commands (e.g., DEPLOY) require explicit approval before workers touch any host.
- **Host Block Enforcement** — Block specific command types per host. Blocked executions are marked `BLOCKED` at creation time — they never reach the worker.

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-architecture"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:0d1117,50:164e63,100:0891b2&height=80&section=header&text=Architecture&fontSize=22&fontColor=ffffff&fontAlignY=42&desc=How%20the%20pieces%20fit%20together&descSize=11&descColor=a5f3fc&descAlignY=64&animation=fadeIn" width="100%" alt="Architecture"/>

```
app/
├── api/                  # FastAPI route handlers (thin controllers)
│   ├── webhook.py        # POST /webhook/jobs (idempotent intake)
│   ├── jobs.py           # GET status, GET executions, POST approve/reject
│   └── hosts.py          # PUT/GET/DELETE host blocks
├── services/             # Business logic layer
│   ├── job_service.py    # Job creation, status aggregation, pagination
│   ├── execution_service.py  # Worker processing, state transitions, retries
│   ├── approval_service.py   # Approve/reject with FOR UPDATE locking
│   └── host_service.py       # Block management per host
├── models/               # SQLAlchemy ORM models
├── schemas/              # Pydantic request/response DTOs
├── workers/              # Celery task definitions
├── db/                   # Async + sync session factories
└── main.py               # FastAPI app + middleware + exception handlers
```

### Data Flow Diagram

```mermaid
flowchart TB
    subgraph Client
        U[External System]
    end

    subgraph Application [FastAPI Application]
        WH["/webhook/jobs"]
        JS[Job Service]
        AS[Approval Service]
    end

    subgraph Database [PostgreSQL 16]
        DB[(jobs / executions)]
        LOCK["pg_advisory_xact_lock()"]
    end

    subgraph Broker [Redis 7]
        Q[Celery Task Queue]
    end

    subgraph Worker [Celery Worker]
        W[execute_on_host]
        ES[Execution Service]
    end

    subgraph Agent [Agent Simulator]
        A["POST /execute"]
    end

    U -- "POST /webhook/jobs" --> WH
    WH --> JS
    JS -- "Idempotent INSERT + batch executions" --> DB
    JS -. "Dispatch after commit" .-> Q
    Q --> W
    W --> ES
    ES -- "Advisory lock per host" --> LOCK
    LOCK --> DB
    ES -- "HTTP POST" --> A
    A -- "200 / 4xx / 5xx" --> ES
    U -- "POST /jobs/{id}/approve" --> AS
    AS -- "WAIT_APPROVAL → QUEUED" --> DB
    AS -. "Dispatch after commit" .-> Q

    style LOCK fill:#ff6b6b,stroke:#c0392b,color:#fff
    style Q fill:#ff9f43,stroke:#e67e22,color:#fff
    style DB fill:#54a0ff,stroke:#2e86de,color:#fff
    style W fill:#5f27cd,stroke:#341f97,color:#fff
```

### Execution State Machine

```mermaid
stateDiagram-v2
    [*] --> NEW : Execution created

    NEW --> QUEUED : No approval needed
    NEW --> WAIT_APPROVAL : Requires approval
    NEW --> BLOCKED : Host blocked for command type

    WAIT_APPROVAL --> QUEUED : Job approved
    WAIT_APPROVAL --> CANCELLED : Job rejected

    QUEUED --> RUNNING : Worker picks up task

    RUNNING --> SUCCESS : Agent returns 200
    RUNNING --> FAILED : Permanent error or retries exhausted
    RUNNING --> TIMEOUT : Agent did not respond

    SUCCESS --> [*]
    FAILED --> [*]
    TIMEOUT --> [*]
    CANCELLED --> [*]
    BLOCKED --> [*]
```

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-prerequisites"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:1a1b4b,100:374151&height=60&section=header&text=Prerequisites&fontSize=22&fontColor=ffffff&fontAlignY=50&animation=fadeIn" width="100%" alt="Prerequisites"/>

| Tool | Version | Purpose |
|------|---------|---------|
| [Docker](https://docs.docker.com/get-docker/) | 20.10+ | Containerization |
| [Docker Compose](https://docs.docker.com/compose/) | v2+ | Service orchestration |
| [Python](https://www.python.org/downloads/) | 3.12+ | Local development (optional) |
| [Git](https://git-scm.com/) | 2.x | Version control |

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-getting-started"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:0d1117,50:064e3b,100:059669&height=80&section=header&text=Getting%20Started&fontSize=22&fontColor=ffffff&fontAlignY=42&desc=Up%20and%20running%20in%2060%20seconds&descSize=11&descColor=a7f3d0&descAlignY=64&animation=fadeIn" width="100%" alt="Getting Started"/>

### 1. Clone the repository

```bash
git clone https://github.com/your-username/TaskForge.git
cd TaskForge
```

### 2. Configure environment

```bash
cp .env.example .env
```

> [!TIP]
> The defaults in `.env.example` work out of the box for local development. No changes needed to get started.

### 3. Launch everything (one command)

```bash
docker compose up -d --build
```

This single command builds and starts all 5 services — fully configured with health checks:

| Service | External Port | Description |
|---------|:---:|-------------|
| `db` | `15432` | PostgreSQL 16 with healthcheck |
| `redis` | `6379` | Redis 7 (Celery broker) |
| `api` | `18000` | FastAPI application (runs Alembic migrations on start) |
| `worker` | — | Celery worker (prefork, 4 processes, `acks_late`, `prefetch=1`) |
| `agent` | `8001` | Agent simulator (configurable success/error/timeout rates) |

### 4. Local development (without Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

<p align="center">
  <a href="https://readme-typing-svg.demolab.com">
    <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&size=14&duration=2500&pause=1500&color=059669&center=true&vCenter=true&width=420&height=24&lines=Swagger+UI+%E2%86%92+localhost%3A18000%2Fdocs;ReDoc+%E2%86%92+localhost%3A18000%2Fredoc;Health+Check+%E2%86%92+localhost%3A18000%2Fhealth" alt="Available endpoints"/>
  </a>
</p>

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-api-reference"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:1e3a8a,50:1d4ed8,100:0891b2&height=80&section=header&text=API%20Reference&fontSize=22&fontColor=ffffff&fontAlignY=42&desc=Interactive%20docs%20included&descSize=11&descColor=bae6fd&descAlignY=64&animation=fadeIn" width="100%" alt="API Reference"/>

Once the server is running, explore the full interactive documentation:

| Interface | URL |
|-----------|-----|
| **Swagger UI** | [http://localhost:18000/docs](http://localhost:18000/docs) |
| **ReDoc** | [http://localhost:18000/redoc](http://localhost:18000/redoc) |
| **Health Check** | [http://localhost:18000/health](http://localhost:18000/health) |

### Endpoints Overview

<details>
<summary><strong>Webhook</strong> — Job intake</summary>

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/webhook/jobs` | Submit a job (idempotent by `external_id`). Returns 201 for new, 200 for duplicate. |

**Request body:**
```json
{
  "external_id": "unique-webhook-id",
  "command_type": "PING",
  "host_ids": ["uuid-1", "uuid-2"],
  "payload": {}
}
```

</details>

<details>
<summary><strong>Jobs</strong> — Status and execution monitoring</summary>

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/jobs/{job_id}` | Job status with aggregated execution counts |
| `GET` | `/jobs/{job_id}/executions` | Paginated execution list (`?status=`, `?page=`, `?size=`) |
| `POST` | `/jobs/{job_id}/approve` | Approve a pending job (transitions WAIT_APPROVAL → QUEUED) |
| `POST` | `/jobs/{job_id}/reject` | Reject a pending job (transitions WAIT_APPROVAL → CANCELLED) |

</details>

<details>
<summary><strong>Hosts</strong> — Block management</summary>

| Method | Endpoint | Description |
|--------|----------|-------------|
| `PUT` | `/hosts/{host_id}/blocks` | Set blocked command types (replaces existing) |
| `GET` | `/hosts/{host_id}/blocks` | Get current blocks for a host |
| `DELETE` | `/hosts/{host_id}/blocks/{command_type}` | Remove a specific block |

</details>

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-quick-example"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:0d1117,50:78350f,100:a16207&height=80&section=header&text=Quick%20Example&fontSize=22&fontColor=ffffff&fontAlignY=42&desc=Full%20job%20lifecycle%20in%20curl&descSize=11&descColor=fde68a&descAlignY=64&animation=fadeIn" width="100%" alt="Quick Example"/>

> [!IMPORTANT]
> These examples assume `docker compose up -d` is running and hosts have been seeded in the database.

```bash
# ── 1. Seed test hosts ──────────────────────────────────────
docker exec taskforge-db-1 psql -U postgres -d taskforge -c "
  INSERT INTO hosts (id, name, ip_address) VALUES
    ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'web-1', '10.0.0.1'),
    ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', 'web-2', '10.0.0.2'),
    ('cccccccc-cccc-cccc-cccc-cccccccccccc', 'db-1',  '10.0.0.3')
  ON CONFLICT DO NOTHING;"

# ── 2. Submit a PING job (no approval required) ─────────────
curl -s -X POST http://localhost:18000/webhook/jobs \
  -H "Content-Type: application/json" \
  -d '{
    "external_id": "ping-fleet-001",
    "command_type": "PING",
    "host_ids": [
      "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
      "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
      "cccccccc-cccc-cccc-cccc-cccccccccccc"
    ]
  }'
# → {"job_id": "..."}  (HTTP 201)

# ── 3. Check job status ─────────────────────────────────────
JOB_ID="<job_id from step 2>"
curl -s http://localhost:18000/jobs/$JOB_ID | python -m json.tool
# → { "status": "SUCCESS", "execution_counts": {"SUCCESS": 3}, ... }

# ── 4. Idempotency — resubmit same external_id ──────────────
curl -s -w "\nHTTP %{http_code}" -X POST http://localhost:18000/webhook/jobs \
  -H "Content-Type: application/json" \
  -d '{"external_id": "ping-fleet-001", "command_type": "PING", "host_ids": ["aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"]}'
# → {"job_id": "<same job_id>"}  (HTTP 200 — no new executions)

# ── 5. Submit a DEPLOY job (requires approval) ──────────────
curl -s -X POST http://localhost:18000/webhook/jobs \
  -H "Content-Type: application/json" \
  -d '{
    "external_id": "deploy-v2.1",
    "command_type": "DEPLOY",
    "host_ids": ["aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"]
  }'
# → {"job_id": "..."}  (HTTP 201, executions in WAIT_APPROVAL)

# ── 6. Approve the deploy ───────────────────────────────────
DEPLOY_ID="<job_id from step 5>"
curl -s -X POST http://localhost:18000/jobs/$DEPLOY_ID/approve \
  -H "Content-Type: application/json" \
  -d '{"decided_by": "ops-admin"}'
# → {"status": "approved", "executions_queued": 2}

# ── 7. Set a host block ─────────────────────────────────────
curl -s -X PUT http://localhost:18000/hosts/cccccccc-cccc-cccc-cccc-cccccccccccc/blocks \
  -H "Content-Type: application/json" \
  -d '["DEPLOY"]'
# → ["DEPLOY"]

# ── 8. Submit job to blocked host ────────────────────────────
curl -s -X POST http://localhost:18000/webhook/jobs \
  -H "Content-Type: application/json" \
  -d '{
    "external_id": "deploy-blocked-test",
    "command_type": "DEPLOY",
    "host_ids": ["aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "cccccccc-cccc-cccc-cccc-cccccccccccc"]
  }'
# Check status → host cccc... is BLOCKED, host aaaa... is WAIT_APPROVAL

# ── 9. Check executions with status filter ───────────────────
BLOCKED_JOB="<job_id from step 8>"
curl -s "http://localhost:18000/jobs/$BLOCKED_JOB/executions?status=BLOCKED" | python -m json.tool
# → { "items": [{ "host_id": "cccccccc-...", "status": "BLOCKED" }], "total": 1, ... }
```

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-environment-variables"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:0d1117,50:78350f,100:a16207&height=60&section=header&text=Environment%20Variables&fontSize=22&fontColor=ffffff&fontAlignY=50&animation=fadeIn" width="100%" alt="Environment Variables"/>

> [!WARNING]
> Never commit your `.env` file. It contains database credentials. The `.gitignore` already excludes it.

All variables use the `TASKFORGE_` prefix:

| Variable | Default | Description |
|----------|---------|-------------|
| `TASKFORGE_DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@db:5432/taskforge` | Async database connection (API) |
| `TASKFORGE_SYNC_DATABASE_URL` | `postgresql+psycopg2://postgres:postgres@db:5432/taskforge` | Sync database connection (worker) |
| `TASKFORGE_REDIS_URL` | `redis://redis:6379/0` | Redis broker for Celery |
| `TASKFORGE_AGENT_URL` | `http://agent:8001` | Agent simulator endpoint |
| `TASKFORGE_MAX_RETRIES` | `3` | Max retry attempts per execution |
| `TASKFORGE_DEFAULT_TIMEOUT_SECONDS` | `300` | Agent call timeout (seconds) |
| `TASKFORGE_BATCH_SIZE` | `500` | Execution batch insert size |
| `TASKFORGE_API_POOL_SIZE` | `10` | Async connection pool size |
| `TASKFORGE_API_MAX_OVERFLOW` | `20` | Async pool max overflow |
| `TASKFORGE_WORKER_POOL_SIZE` | `5` | Sync connection pool size |
| `TASKFORGE_WORKER_MAX_OVERFLOW` | `10` | Sync pool max overflow |
| `TASKFORGE_POOL_RECYCLE` | `3600` | Connection recycle interval (seconds) |
| `TASKFORGE_CONNECT_TIMEOUT` | `10` | Database connect timeout (seconds) |
| `TASKFORGE_ERROR_RATE_THRESHOLD` | `0.5` | Error rate monitoring threshold |
| `TASKFORGE_APPROVAL_REQUIRED_COMMANDS` | `["DEPLOY"]` | Commands requiring approval |

**Agent simulator environment variables** (set in `docker-compose.yml`):

| Variable | Default | Description |
|----------|---------|-------------|
| `AGENT_SUCCESS_RATE` | `0.8` | Probability of 200 response |
| `AGENT_ERROR_RATE` | `0.1` | Probability of error response (502/503/400) |
| `AGENT_TIMEOUT_RATE` | `0.1` | Probability of 504 timeout |
| `AGENT_LATENCY_MIN` | `100` | Minimum response latency (ms) |
| `AGENT_LATENCY_MAX` | `500` | Maximum response latency (ms) |

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-testing"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:0d1117,50:14532d,100:16a34a&height=80&section=header&text=Testing&fontSize=22&fontColor=ffffff&fontAlignY=42&desc=160+tests+%E2%80%94+unit+%2B+integration&descSize=11&descColor=bbf7d0&descAlignY=64&animation=fadeIn" width="100%" alt="Testing"/>

```bash
# Run the full suite
pytest tests/ -v

# Run specific test file
pytest tests/test_execution_service.py -v

# Run with short traceback
pytest tests/ --tb=short
```

The test suite includes **160 tests** covering:

- Unit tests for all 4 service modules (job, execution, approval, host)
- API endpoint tests for webhook, jobs, and hosts controllers
- Schema validation tests (Pydantic models)
- Celery task tests (dispatch-after-commit verification)
- State machine transition tests (all valid + invalid paths)
- Idempotency and concurrency safety tests

> [!TIP]
> Tests use mocked database sessions — no running database required. Run `pytest` directly.

<!-- ═══════════════════════════════════════════════════════════ -->

<a id="-project-structure"></a>
<img src="https://capsule-render.vercel.app/api?type=soft&color=0:0d1117,50:312e81,100:4338ca&height=60&section=header&text=Project%20Structure&fontSize=22&fontColor=ffffff&fontAlignY=50&animation=fadeIn" width="100%" alt="Project Structure"/>

```
TaskForge/
│
├── app/
│   ├── api/
│   │   ├── webhook.py            # POST /webhook/jobs (idempotent intake)
│   │   ├── jobs.py               # GET status, GET executions, POST approve/reject
│   │   └── hosts.py              # PUT/GET/DELETE host blocks
│   │
│   ├── services/
│   │   ├── job_service.py        # Job creation, status aggregation, pagination
│   │   ├── execution_service.py  # Worker processing, retries, state transitions
│   │   ├── approval_service.py   # Approve/reject with FOR UPDATE locking
│   │   └── host_service.py       # Block management per host
│   │
│   ├── models/
│   │   ├── base.py               # DeclarativeBase, TimestampMixin, BaseModel
│   │   ├── enums.py              # CommandType, ExecutionStatus, ALLOWED_TRANSITIONS
│   │   ├── job.py                # Job model
│   │   ├── execution.py          # Execution model + composite indexes
│   │   ├── host.py               # Host model + GIN index on tags
│   │   ├── host_block.py         # HostBlock model + unique constraint
│   │   └── approval.py           # Approval model
│   │
│   ├── schemas/
│   │   ├── job.py                # JobCreateSchema, JobStatusResponseSchema
│   │   ├── execution.py          # ExecutionResponseSchema, PaginatedExecutionResponseSchema
│   │   ├── approval.py           # ApprovalRequestSchema, ApproveResponseSchema
│   │   └── common.py             # ErrorResponseSchema
│   │
│   ├── workers/
│   │   ├── celery_app.py         # Celery config (acks_late, prefetch=1, visibility_timeout)
│   │   └── tasks.py              # execute_on_host task (dispatch-after-commit)
│   │
│   ├── db/
│   │   ├── session.py            # Async engine + session factory
│   │   └── sync_session.py       # Sync engine + session factory (worker)
│   │
│   ├── config.py                 # Pydantic Settings (TASKFORGE_ prefix)
│   ├── exceptions.py             # TaskForgeError hierarchy (5 exception types)
│   └── main.py                   # FastAPI app + middleware + exception handlers
│
├── agent/
│   ├── main.py                   # Agent simulator (configurable success/error/timeout rates)
│   ├── Dockerfile                # Agent container
│   └── requirements.txt          # Agent dependencies
│
├── alembic/
│   ├── env.py                    # Migration environment
│   └── versions/
│       └── 001_initial.py        # Initial schema migration
│
├── tests/                        # 160 tests (pytest)
│   ├── conftest.py               # Shared fixtures (FakeSession, client, settings)
│   ├── test_agent.py             # Agent simulator tests
│   ├── test_api.py               # Health endpoint + global exception handlers
│   ├── test_webhook.py           # Webhook endpoint tests
│   ├── test_job_service.py       # Job creation, idempotency, batching
│   ├── test_jobs.py              # Job status, executions, overall status computation
│   ├── test_execution_service.py # State transitions, retries, advisory locks
│   ├── test_approval.py          # Approve/reject workflow, concurrency
│   ├── test_blocks.py            # Block management, enforcement
│   ├── test_schemas.py           # Schema validation
│   └── test_tasks.py             # Celery task tests
│
├── assets/
│   └── banner.png                # Project banner image
│
├── docker-compose.yml            # 5 services: db, redis, api, worker, agent
├── Dockerfile                    # Multi-stage build (api + worker targets)
├── requirements.txt              # Production dependencies
├── requirements-dev.txt          # Development dependencies
├── pyproject.toml                # Project metadata + tool config
└── alembic.ini                   # Alembic migration config
```

<!-- ═══════════════════════════════════════════════════════════ -->

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0d1117,50:1a1b4b,100:0891b2&height=120&section=footer&text=No+host+should+ever+run+two+commands+at+once.&fontSize=14&fontColor=67e8f9&fontAlignY=55&desc=Built+with+advisory+locks%2C+state+machines%2C+and+zero+trust+in+the+network.&descSize=10&descColor=94a3b8&descAlignY=72&animation=twinkling" width="100%" alt="Footer"/>
