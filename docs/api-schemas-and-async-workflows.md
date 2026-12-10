# API Specifications, Data Schemas, Transformation & Async Processing

> Covers **Role & Responsibility #3**: *Define and maintain structured API specifications and data schemas, while developing data transformation and asynchronous processing mechanisms to support efficient AI-driven workflows.*

## How This Project Implements It
- **Structured API Specifications ([`src/agentic_platform/schemas.py`](../src/agentic_platform/schemas.py))**: Pydantic v2 models (`ToolDefinition`, `ToolInvocationRequest`, `WorkflowJobRequest`, `AuditEvent`) automatically generate an OpenAPI 3.1 contract at `GET /openapi.json` and interactive Swagger UI at `/docs`.
- **Runtime JSON Schema Validation ([`src/agentic_platform/executor.py`](../src/agentic_platform/executor.py))**: Every tool defines an explicit `input_schema` validated with `jsonschema.validate(...)` before execution.
- **Data Transformation (`transform_research_records`)**: Normalizes heterogeneous research records (whitespace cleanup, deduplicated lowercase tags, author trimming, canonical IDs) into a uniform JSON schema.
- **Async Processing ([`src/agentic_platform/workflows.py`](../src/agentic_platform/workflows.py))**: `WorkflowManager` schedules multi-step pipelines via `asyncio.create_task`, returning `202 Accepted` immediately and supporting both sequential execution and `asyncio.Semaphore`-bounded `parallel: true` batching.

## Best Practices
- **Contract-First Schemas**: Use `additionalProperties: false`, `enum`s, and `minLength`/`minimum` constraints in JSON Schemas so invalid LLM outputs fail fast with `422`.
- **Bounded Concurrency**: Always guard `asyncio.gather` fan-outs with `asyncio.Semaphore(max_concurrency)` so parallel AI workflows cannot overwhelm downstream services.
- **Non-Blocking I/O**: Keep FastAPI handlers `async def` and avoid blocking sync calls on the event loop; offload CPU-heavy transforms to worker pools when needed.

## Trade-offs & When to Introduce It
- **Keep in-process `asyncio` task queue when**: Running lightweight, short-lived workflows on a single instance.
- **Adopt a durable broker (Redis/Celery/SQS) when**: Workflows must survive process restarts, span minutes/hours, or distribute across worker nodes.
