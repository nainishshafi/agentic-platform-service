# Backend Services, Microservices & Research Platform Integration

> Covers **Role & Responsibility #1**: *Design, develop and maintain backend services, APIs and microservices to integrate AI agents with existing platform capabilities and research applications.*

## How This Project Implements It
- **Service Layer ([`src/agentic_platform/main.py`](../src/agentic_platform/main.py))**: Exposes a versioned REST API (`/api/v1/tools`, `/api/v1/workflows`, `/api/v1/audit-logs`) decoupled from internal execution and workflow engines.
- **Pluggable Tool & Platform Adapters ([`src/agentic_platform/executor.py`](../src/agentic_platform/executor.py))**: `ToolRegistry` decouples API routing from backend domain handlers (`citation_lookup`, `dataset_summary`, `transform_research_records`), making existing research services callable by AI agents without exposing internal DBs directly.

## Integrating Existing Research Applications
```mermaid
flowchart LR
    Agent["AI Agent / LLM"] --> Gateway["Agentic Platform Service (FastAPI)"]
    Gateway -->|"Adapter 1 (HTTPS / Bearer)"| Catalog["Research Catalog Microservice"]
    Gateway -->|"Adapter 2 (Async Client)"| Compute["Dataset Analytics Service"]
    Gateway -->|"MCP stdio / HTTP"| Host["LLM Host / IDE"]
```

To connect a live downstream research microservice:
1. Define a `ToolDefinition` contract in `ToolRegistry` with strict `input_schema` and `required_scopes`.
2. Implement an `async def` handler using `httpx.AsyncClient` with explicit timeouts, retries on idempotent `GET`s, and `correlation_id` header forwarding.

## Best Practices
- **Anti-Corruption Layer**: Never expose legacy internal payloads directly to LLMs; translate downstream responses into clean, minimal JSON outputs inside the tool handler.
- **Correlation ID Propagation**: Forward `correlation_id` across every downstream microservice hop for end-to-end tracing.
- **Graceful Degradation**: Map downstream `5xx` or timeout failures to structured `504` / error responses rather than crashing the orchestrator.

## Trade-offs & When to Introduce It
- **Keep handlers in-process when**: Prototyping or running self-contained stateless transformations.
- **Split into dedicated microservices when**: Research workloads have independent scaling profiles (e.g., GPU inference, heavy ETL) or separate team ownership.
