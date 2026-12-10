## CV / Resume Project Entry

**Agentic Platform Service** | *Python, FastAPI, MCP SDK, Pydantic v2, asyncio* *(Project built based on a Software Engineer (Python | Agentic AI) job description)*
- Designed and built a modular Python/FastAPI tool gateway and runnable **MCP stdio server** (`tools/list`, `tools/call`) using a decoupled Hexagonal layout (`api/`, `mcp/`, `tools/`, `workflows/`, `core/`, `data/`) with JSON-driven Strategy dispatch and OpenAPI/JSON Schema validation.
- Implemented defense-in-depth AI security controls—HMAC-SHA256 Bearer token verification, scope-based RBAC, per-agent sliding-window rate limiting, path-traversal/timeout sandboxing, and immutable audit logging—plus graceful FastAPI `lifespan` task draining.
- Built an asynchronous multi-step workflow engine (`asyncio.Semaphore`-bounded concurrency) verified by 15 `pytest` tests (11 integration, 2 AST architecture-boundary fitness, and 2 live-process E2E tests) and authored 8 `docs/` guides covering PostgreSQL, Docker/Kubernetes/AWS, OAuth2/sandboxing, and Node.js/TypeScript interoperability.
