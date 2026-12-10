# Agentic Platform Service

> **Note:** This is a reference/portfolio project built in **~1 hour** based on a **Software Engineer (Python | Agentic AI)** job description to demonstrate a working core implementation in **Python (FastAPI)** alongside architectural documentation for the supporting sub-technologies listed in the JD.

## Overview

AI models should not talk directly to internal databases or microservices. **Agentic Platform Service** acts as a safe, structured **tool gateway and workflow backend** between AI agents/LLMs and backend capabilities:

1. **Tool Discovery (`GET /api/v1/tools`, `POST /api/v1/tools`)**: Registers platform tools (`dataset_summary`, `text_transform`, `citation_lookup`, `transform_research_records`) with strict **JSON Schemas** and **required scopes**.
2. **Validated & Sandboxed Execution (`POST /api/v1/tools/{tool_name}/invoke`)**: Verifies optional HMAC-SHA256 Bearer tokens (`401`), enforces per-agent rate limits (`429`) and RBAC scopes (`403`), validates inputs against JSON Schema and blocks path-traversal/forbidden keys (`422`), executes inside an `asyncio.wait_for` timeout sandbox (`504`), and records every attempt in `GET /api/v1/audit-logs`.
3. **Asynchronous Multi-Step Workflows (`POST /api/v1/workflows`, `GET /api/v1/workflows/{job_id}`)**: Queues multi-step AI data pipelines (`202 Accepted`) and runs them sequentially or concurrently (`parallel: true`, bounded by `asyncio.Semaphore`).
4. **Model Context Protocol (MCP) Server (`src/agentic_platform/mcp/server.py`)**: Exposes the same `ToolRegistry` over stdio (`tools/list`, `tools/call`) for MCP-compatible LLM hosts and IDEs.

The runnable core focuses strictly on **Python** (`FastAPI`, `mcp`, `Pydantic v2`, `jsonschema`, `asyncio`), while every supporting technology and responsibility from the job description is documented under `docs/`.

## Built-In Tools

The service ships with 4 built-in tools (and supports registering custom tools at runtime via `POST /api/v1/tools`):

| Tool Name | Purpose | Required Scopes | Timeout | Input Parameters |
|---|---|---|---|---|
| `dataset_summary` | Compute `count`, `min`, `max`, `mean`, and `median` for numeric research data | `tools:read`, `data:analyze` | `3.0s` | `values` (non-empty array of numbers) |
| `text_transform` | Normalize whitespace and optionally transform casing (`normalize`, `lowercase`, `uppercase`) | `tools:read` | `2.0s` | `text` (string), `mode` (optional enum) |
| `citation_lookup` | Search internal public-sector research catalog entries by topic keyword | `tools:read`, `research:search` | `3.0s` | `topic` (string, min length 2) |
| `transform_research_records` | Normalize heterogeneous research records into a canonical JSON schema | `tools:read`, `data:transform` | `3.0s` | `records` (array of objects with required `title`, optional `id`, `authors`, `year`, `tags`) |

## Productivity & Engineering Impact

- **Define Once, Expose Everywhere**: Registering a tool in `ToolRegistry` automatically exposes it over REST (`/api/v1/tools`), OpenAPI/Swagger (`/docs`), and the MCP stdio server (`tools/list`, `tools/call`) without writing separate per-client adapters.
- **Zero-Boilerplate Security & Guardrails**: Every tool automatically inherits HMAC-SHA256 Bearer auth, sliding-window rate limiting, RBAC scope enforcement, JSON Schema validation, sandbox input/timeout guards, and audit logging.
- **Non-Blocking Parallel Workflows**: Multi-step AI data pipelines run asynchronously (`202 Accepted`) with `asyncio.Semaphore`-bounded concurrency (`parallel: true`) without requiring an external message broker for local development.
- **Zero-Key Local DX**: Runs and tests completely locally (`pytest -v`, `.\start-service.ps1`, `.\start-service.ps1 -Mcp`) with no external LLM API keys or database setup required.

## Tech Stack

### Core Implementation (Runnable)
- **Python 3.11+ & FastAPI**: RESTful API endpoints with automatic OpenAPI 3.1 specification (`/openapi.json` and `/docs`).
- **Model Context Protocol (MCP) Server (`mcp` SDK)**: Runnable stdio MCP server (`src/agentic_platform/mcp/server.py`) exposing `ToolRegistry` via `tools/list` and `tools/call`.
- **Pydantic v2 & `jsonschema`**: Strict request/response contracts, canonical research-record data transformation (`transform_research_records`), and runtime JSON Schema validation.
- **Security, RBAC & Sandboxing**: HMAC-SHA256 Bearer token verification (`Authorization: Bearer`), scope-based RBAC, per-agent sliding-window rate limiting (`429`), path-traversal/forbidden-key blocking (`422`), `asyncio.wait_for` timeouts (`504`), and `AuditStore`.
- **`asyncio`**: Non-blocking tool execution and background multi-step workflow orchestration (sequential or semaphore-bounded `parallel: true`).
- **`pytest` & `TestClient` / `httpx`**: 15 automated tests (11 integration tests, 2 AST architecture-boundary fitness tests, and 2 live-process E2E tests for the FastAPI HTTP server and MCP stdio server).

### Supporting & Sub-Technologies (Documented)
Every **Role & Responsibility** and supporting technology from the job description has a dedicated guide under `docs/`:
- **Backend Services, Microservices & Platform Integration** — See [docs/backend-microservices-integration.md](docs/backend-microservices-integration.md)
- **LLM Integrations, Function Calling & Model Context Protocol (MCP)** — See [docs/mcp-and-agentic-tools.md](docs/mcp-and-agentic-tools.md)
- **API Specifications, Data Schemas, Transformation & Async Processing** — See [docs/api-schemas-and-async-workflows.md](docs/api-schemas-and-async-workflows.md)
- **API Security, Access Control & Sandboxing** — See [docs/security-and-sandboxing.md](docs/security-and-sandboxing.md)
- **Scalability, Integration Testing & Engineering Best Practices** — See [docs/testing-scalability-and-best-practices.md](docs/testing-scalability-and-best-practices.md)
- **PostgreSQL & Async Data Persistence** — See [docs/postgresql-persistence.md](docs/postgresql-persistence.md)
- **Docker, Kubernetes & AWS Deployment** — See [docs/docker-k8s-aws.md](docs/docker-k8s-aws.md)
- **Node.js / TypeScript (Express / Fastify) Interoperability** — See [docs/nodejs-typescript-interop.md](docs/nodejs-typescript-interop.md)

## LLM Integration & Function / Tool Calling

This service acts as the **tool execution backend** for LLM-powered applications (no external LLM API key is required to run or test the core locally):

1. **Tool Discovery (`GET /api/v1/tools`)**: Returns each tool's `name`, `description`, and JSON Schema `input_schema`, which maps directly to the `tools` / `functions` parameter of LLM APIs (OpenAI, Anthropic, Gemini).
2. **LLM Tool Selection**: The LLM decides which tool to call and emits a structured tool-call payload (e.g., `dataset_summary` with `{"values": [10, 20, 30]}`).
3. **Validated & Sandboxed Execution (`POST /api/v1/tools/{tool_name}/invoke`)**: The orchestrator forwards the LLM's arguments along with `agent_id` and `caller_scopes`. The service enforces RBAC scopes, validates arguments against `input_schema`, runs the handler inside an `asyncio` timeout sandbox, and logs an audit event.
4. **Response Grounding**: The structured JSON `output` is passed back to the LLM as a tool-result message so the model can synthesize a grounded final answer.

For a full Python tool-calling loop example and MCP server adapter design, see [docs/mcp-and-agentic-tools.md](docs/mcp-and-agentic-tools.md).

## Architecture

```mermaid
flowchart LR
    Client["AI Agent / API Client"] --> API["FastAPI REST Layer (api/ routers)"]
    Host["LLM Host / IDE"] -->|"stdio (tools/list, tools/call)"| MCP["MCP Server (mcp/server.py)"]
    MCP --> Reg
    API --> Sec["Auth, Rate Limit, RBAC & Sandbox"]
    Sec --> Reg["ToolRegistry (JSON Strategy + asyncio timeout)"]
    API --> WF["WorkflowManager (Async + Lifespan Drain)"]
    WF --> Reg
    Sec -. "documented integration" .-> OAuth["OAuth2 / gVisor Sandbox"]
    WF -. "documented integration" .-> PG["PostgreSQL (asyncpg)"]
    API -. "documented integration" .-> K8s["Docker / EKS / AWS"]
    API -. "OpenAPI contract" .-> Node["Node.js / TypeScript Services"]
```

## Project Structure

```text
agentic-platform-service/
├── src/
│   └── agentic_platform/
│       ├── main.py                  # Composition root (create_app, lifespan, routers)
│       ├── api/                     # FastAPI APIRouter HTTP adapters
│       │   ├── deps.py              # Shared dependencies & Bearer token helper
│       │   ├── system.py            # GET /, GET /health
│       │   ├── tools.py             # Tool discovery, registration & invocation
│       │   ├── workflows.py         # Async workflow submission & polling
│       │   └── audit.py             # Audit log query endpoint
│       ├── core/
│       │   ├── config.py            # Pydantic Settings configuration
│       │   ├── schemas.py           # OpenAPI / Pydantic v2 models & audit contracts
│       │   └── security.py          # HMAC token auth, RBAC, rate limiter, sandbox & AuditStore
│       ├── tools/
│       │   ├── builtin_tools.py     # JSON-driven Strategy tool handlers
│       │   └── executor.py          # ToolRegistry, JSON Schema validation & timeouts
│       ├── workflows/
│       │   └── manager.py           # Async sequential/parallel WorkflowManager
│       ├── mcp/
│       │   └── server.py            # Runnable Python MCP stdio server
│       └── data/
│           ├── tool_definitions.json
│           └── research_catalog.json
├── tests/
│   ├── test_api.py                  # Automated integration tests
│   ├── test_architecture.py         # Hexagonal boundary fitness tests
│   └── test_e2e.py                  # Live FastAPI & MCP stdio E2E tests
├── docs/                            # Role & sub-technology architecture guides
├── start-service.ps1                # Helper script to run HTTP or MCP server
├── .env.example                     # Environment variable template
├── .gitignore
├── pyproject.toml
├── requirements.txt
├── CV_SUMMARY.md                    # Brief CV/resume description
└── README.md
```
