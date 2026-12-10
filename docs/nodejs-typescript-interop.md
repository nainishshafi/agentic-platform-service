# Node.js / TypeScript (Express / Fastify) Interoperability — Architecture & Integration Guide

## Why It Appears in the Job Description
The JD notes that **Node.js / TypeScript** (with frameworks like **Express** or **Fastify**) is welcomed alongside Python, reflecting a polyglot microservices environment where AI/data services in Python interoperate with TypeScript web/integration services.

## How It Connects to the Core Solution
- **Integration Boundary**: Every tool and workflow endpoint in [`src/agentic_platform/main.py`](../src/agentic_platform/main.py) publishes a strict **OpenAPI 3.1** specification at `/openapi.json`, and every tool declares a standard **JSON Schema** `input_schema`.
- **Data Flow / Trigger**: A TypeScript/Fastify BFF (Backend-for-Frontend) or Node.js MCP server can generate typed clients directly from `/openapi.json` (e.g., via `openapi-typescript`) or validate payloads with `ajv` against the exact same JSON Schema.

## Production Design & Configuration
- **Shared Contract**: Treat `GET /openapi.json` and `GET /api/v1/tools` as the single source of truth for cross-language schemas.
- **Service-to-Service**: Propagate `correlation_id` headers/fields across Python and Node.js services for end-to-end distributed tracing.

## Best Practices
- **Contract-First Integration**: Treat FastAPI's `/openapi.json` and `/api/v1/tools` JSON Schemas as the single source of truth; generate TypeScript types automatically (e.g., `openapi-typescript`) rather than hand-maintaining duplicate interfaces.
- **Propagate `correlation_id` & Auth Headers**: Forward `correlation_id` and bearer tokens end-to-end from Node.js/Fastify edge services to Python backend services for unified distributed tracing and RBAC.
- **Validate at Both Boundaries**: Use `ajv` or `zod` in TypeScript edge services for fast fail-fast validation, while keeping `jsonschema` validation in Python as the authoritative security boundary.
- **Timeouts & Circuit Breakers**: Configure explicit HTTP client timeouts and retries (only on idempotent `GET` calls) between Node.js and Python microservices.

## Trade-offs & When to Introduce It
- **Keep Python-only when**: The service is primarily AI orchestration, data transformation, and backend tool execution.
- **Add Node.js / Fastify services when**: You need high-concurrency BFFs, WebSocket/SSE edge gateways, or TypeScript-native SDK integrations.
