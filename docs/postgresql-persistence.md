# PostgreSQL & Async Data Persistence — Architecture & Integration Guide

## Why It Appears in the Job Description
The JD lists **relational databases (e.g. PostgreSQL)** alongside **asynchronous programming** to persist tool definitions, workflow job state, and immutable audit logs reliably across horizontally scaled service replicas.

## How It Connects to the Core Solution
- **Integration Boundary**: `AuditStore` ([`src/agentic_platform/security.py`](../src/agentic_platform/security.py)) and `WorkflowManager._jobs` ([`src/agentic_platform/workflows.py`](../src/agentic_platform/workflows.py)) are isolated behind clean state methods (`record`, `list_events`, `submit`, `get_status`), allowing drop-in replacement with async PostgreSQL repositories.
- **Data Flow / Trigger**: FastAPI lifespan initializes an `asyncpg` / SQLAlchemy 2.0 `AsyncEngine` connection pool and injects repositories into `ToolRegistry` and `WorkflowManager`.

## Production Design & Configuration

```sql
CREATE TABLE workflow_jobs (
    job_id       UUID PRIMARY KEY,
    agent_id     TEXT NOT NULL,
    state        TEXT NOT NULL CHECK (state IN ('pending', 'running', 'completed', 'failed')),
    results      JSONB NOT NULL DEFAULT '[]'::jsonb,
    error        TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_events (
    event_id       UUID PRIMARY KEY,
    timestamp      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    agent_id       TEXT NOT NULL,
    tool_name      TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    allowed        BOOLEAN NOT NULL,
    outcome        TEXT NOT NULL,
    detail         TEXT NOT NULL
);
```

## Best Practices
- **Non-Blocking Async Drivers**: Use `asyncpg` or SQLAlchemy 2.0 `AsyncEngine` so database I/O never blocks FastAPI's `asyncio` event loop.
- **Connection Pool Sizing**: Bound pool sizes (`pool_size`, `max_overflow`) per worker and use `pool_pre_ping=True` (or RDS Proxy) to handle transient network drops cleanly.
- **Indexed Audit & Job Queries**: Add B-tree indexes on `(agent_id, created_at)` and `correlation_id` for fast workflow polling and audit lookups, and use `JSONB` for flexible tool `results` payloads.
- **Schema Migrations**: Manage all DDL changes with versioned Alembic migrations rather than `create_all()` in production.

## Trade-offs & When to Introduce It
- **Keep in-memory state when**: Running local unit/integration tests, CI checks, or single-instance prototypes.
- **Adopt PostgreSQL (`asyncpg` + Alembic) when**: Running multiple API replicas, requiring durable workflow recovery after restarts, or retaining compliance audit logs.
