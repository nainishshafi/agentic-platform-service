# LLM Integrations, Function Calling & MCP — Architecture & Integration Guide

## Why It Appears in the Job Description
The role requires practical exposure to **LLM integrations, AI tool calling, function calling, and developing AI-powered applications**, as well as **Model Context Protocol (MCP)** servers to let LLMs safely interact with backend systems.

## How It Connects to the Core Solution
- **Integration Boundary**: `ToolRegistry` in [`src/agentic_platform/executor.py`](../src/agentic_platform/executor.py) models every tool with a `name`, `description`, and JSON Schema `input_schema` (`ToolDefinition` in [`src/agentic_platform/schemas.py`](../src/agentic_platform/schemas.py)).
- **Direct LLM Function Calling**: `GET /api/v1/tools` maps 1:1 to standard LLM tool/function schemas (`name`, `description`, `parameters`), and `POST /api/v1/tools/{tool_name}/invoke` executes the LLM's chosen tool call with scope checks and sandboxing.
- **MCP Server Adapter**: An MCP server (e.g., Python `mcp` SDK over Streamable HTTP or stdio) can expose `registry.list_tools()` as `tools/list` and forward `tools/call` to `registry.invoke(...)`.

## Production Design & Configuration

### 1. LLM Function-Calling Loop (Python Orchestrator)

```mermaid
sequenceDiagram
    participant User
    participant Orchestrator as AI App / Orchestrator
    participant LLM as LLM API (OpenAI / Gemini / Claude)
    participant Core as Agentic Platform Service (FastAPI)

    User->>Orchestrator: Ask research question
    Orchestrator->>Core: GET /api/v1/tools
    Core-->>Orchestrator: Tool definitions (JSON Schema)
    Orchestrator->>LLM: Prompt + tool schemas
    LLM-->>Orchestrator: tool_call(name="dataset_summary", args={...})
    Orchestrator->>Core: POST /api/v1/tools/dataset_summary/invoke
    Core-->>Orchestrator: Validated output + audit correlation_id
    Orchestrator->>LLM: Tool result message
    LLM-->>User: Grounded final response
```

Example Python adapter converting `GET /api/v1/tools` into LLM function-calling schemas and dispatching a tool call (illustrative excerpt; requires `httpx` and an LLM SDK):

```python
import httpx

BASE_URL = "http://127.0.0.1:8000"

def fetch_llm_tools() -> list[dict]:
    """Convert platform ToolDefinitions into OpenAI-style function-calling schemas."""
    tools = httpx.get(f"{BASE_URL}/api/v1/tools", timeout=5.0).json()
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["input_schema"],
            },
        }
        for tool in tools
        if tool["enabled"]
    ]

def execute_llm_tool_call(agent_id: str, scopes: list[str], name: str, arguments: dict) -> dict:
    """Forward an LLM-selected tool call to the sandboxed backend."""
    resp = httpx.post(
        f"{BASE_URL}/api/v1/tools/{name}/invoke",
        json={"agent_id": agent_id, "caller_scopes": scopes, "arguments": arguments},
        timeout=10.0,
    )
    resp.raise_for_status()
    return resp.json()["output"]
```

### 2. MCP Server Adapter

```mermaid
flowchart LR
    LLM["LLM / Agent Host"] <-->|"MCP (tools/list, tools/call)"| MCP["MCP Server Adapter (Python mcp SDK)"]
    MCP -->|"ToolInvocationRequest"| Reg["ToolRegistry & Sandbox (FastAPI Core)"]
    Reg -->|"Validated Output + Audit"| MCP
```

### 3. MCP Client Config & Recommended LLM System Prompt

Add this entry to an MCP-compatible host configuration (e.g., `mcp_config.json`):

```json
{
  "mcpServers": {
    "agentic-platform": {
      "command": "<path-to-agentic-platform-service>/.venv/Scripts/python.exe",
      "args": ["-m", "agentic_platform.mcp_server"],
      "env": {
        "PYTHONPATH": "<path-to-agentic-platform-service>/src"
      }
    }
  }
}
```

Recommended system prompt when wiring an LLM to the REST or MCP tools:

```text
You are a research platform assistant. Use the registered tools whenever a task
involves numeric statistics (dataset_summary), text normalization (text_transform),
internal research citations (citation_lookup), or record normalization
(transform_research_records). Never fabricate tool outputs; if a tool returns a
validation or scope error, report it clearly or adjust arguments to match its schema.
```

## Best Practices
- **Tight JSON Schemas**: Set `additionalProperties: false`, use `enum`s and `minLength`/`minItems`, and write clear tool/parameter descriptions so the LLM selects the right tool reliably.
- **Never Trust Model JSON Blindly**: Always re-validate LLM-generated arguments server-side (`jsonschema.validate`) before invoking handlers.
- **Bound Agent Loops & Handle Errors Gracefully**: Cap max tool-calling turns per request (e.g., `max_workflow_steps = 10`) and return sanitized `422` validation errors so the LLM can self-correct without leaking stack traces.
- **Idempotency & Human-in-the-Loop**: Keep read tools pure and idempotent; require a `correlation_id` and explicit confirmation for mutating actions.

## Trade-offs & When to Introduce It
- **Keep REST/OpenAPI + direct function calling when**: Building a custom AI application backend where your orchestrator controls the LLM prompt, retry logic, and user auth scopes.
- **Adopt an MCP server layer when**: Multiple external LLM clients (IDE agents, internal chat copilots) need standardized dynamic tool discovery without custom per-client SDKs.
