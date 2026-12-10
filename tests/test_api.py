"""Integration tests for the Agentic Platform Service FastAPI endpoints."""

import asyncio
import time

from fastapi.testclient import TestClient

from agentic_platform.core.schemas import SandboxTier, ToolDefinition
from agentic_platform.main import create_app


def test_health_and_openapi_spec() -> None:
    app = create_app()
    client = TestClient(app)

    root = client.get("/", follow_redirects=False)
    assert root.status_code == 307
    assert root.headers["location"] == "/docs"

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    assert "/api/v1/tools/{tool_name}/invoke" in openapi.json()["paths"]


def test_list_and_invoke_dataset_summary_tool() -> None:
    app = create_app()
    client = TestClient(app)

    tools = client.get("/api/v1/tools")
    assert tools.status_code == 200
    names = {t["name"] for t in tools.json()}
    assert {"dataset_summary", "text_transform", "citation_lookup"} <= names

    response = client.post(
        "/api/v1/tools/dataset_summary/invoke",
        json={
            "agent_id": "research-agent-01",
            "caller_scopes": ["tools:read", "data:analyze"],
            "arguments": {"values": [10, 20, 30, 40]},
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["output"] == {
        "count": 4,
        "min": 10.0,
        "max": 40.0,
        "mean": 25.0,
        "median": 25.0,
    }


def test_invoke_denies_missing_scope_and_logs_audit_event() -> None:
    app = create_app()
    client = TestClient(app)

    denied = client.post(
        "/api/v1/tools/dataset_summary/invoke",
        json={
            "agent_id": "unprivileged-agent",
            "caller_scopes": ["tools:read"],
            "arguments": {"values": [1, 2, 3]},
        },
    )
    assert denied.status_code == 403
    assert "data:analyze" in denied.json()["detail"]

    audit = client.get("/api/v1/audit-logs?limit=5")
    assert audit.status_code == 200
    events = audit.json()
    assert events[0]["agent_id"] == "unprivileged-agent"
    assert events[0]["allowed"] is False
    assert events[0]["outcome"] == "denied"


def test_invoke_rejects_invalid_json_schema_arguments() -> None:
    app = create_app()
    client = TestClient(app)

    bad = client.post(
        "/api/v1/tools/text_transform/invoke",
        json={
            "agent_id": "research-agent-01",
            "caller_scopes": ["tools:read"],
            "arguments": {"text": "hello", "unexpected_field": True},
        },
    )
    assert bad.status_code == 422


def test_sandbox_enforces_execution_timeout() -> None:
    app = create_app()

    async def _slow_handler(_args: dict) -> dict:
        await asyncio.sleep(1.0)
        return {"ok": True}

    app.state.registry.register(
        ToolDefinition(
            name="slow_tool",
            description="Simulates a runaway tool call for timeout testing.",
            input_schema={"type": "object", "properties": {}},
            required_scopes=["tools:read"],
            sandbox_tier=SandboxTier.READ_ONLY,
            timeout_seconds=0.15,
        ),
        _slow_handler,
    )

    client = TestClient(app)
    res = client.post(
        "/api/v1/tools/slow_tool/invoke",
        json={
            "agent_id": "research-agent-01",
            "caller_scopes": ["tools:read"],
            "arguments": {},
        },
    )
    assert res.status_code == 504


def test_async_workflow_execution_completes() -> None:
    app = create_app()
    client = TestClient(app)

    submit = client.post(
        "/api/v1/workflows",
        json={
            "agent_id": "orchestrator-agent",
            "caller_scopes": ["tools:read", "research:search"],
            "steps": [
                {
                    "tool_name": "text_transform",
                    "arguments": {"text": "  Agentic   AI   Platform  ", "mode": "lowercase"},
                },
                {
                    "tool_name": "citation_lookup",
                    "arguments": {"topic": "sandbox"},
                },
            ],
        },
    )
    assert submit.status_code == 202
    job_id = submit.json()["job_id"]

    final_status = None
    for _ in range(20):
        poll = client.get(f"/api/v1/workflows/{job_id}")
        assert poll.status_code == 200
        final_status = poll.json()
        if final_status["state"] in {"completed", "failed"}:
            break
        time.sleep(0.05)

    assert final_status is not None
    assert final_status["state"] == "completed"
    assert len(final_status["results"]) == 2
    assert final_status["results"][0]["output"]["transformed_text"] == "agentic ai platform"
    assert final_status["results"][1]["output"]["total"] == 1


def test_transform_research_records_and_parallel_workflow() -> None:
    app = create_app()
    client = TestClient(app)

    submit = client.post(
        "/api/v1/workflows",
        json={
            "agent_id": "batch-agent",
            "caller_scopes": ["tools:read", "data:transform", "data:analyze"],
            "parallel": True,
            "steps": [
                {
                    "tool_name": "transform_research_records",
                    "arguments": {
                        "records": [
                            {
                                "title": "  AI   Governance  ",
                                "authors": [" Dr. Tan ", ""],
                                "year": 2026,
                                "tags": ["AI", "ai", " Safety "],
                            }
                        ]
                    },
                },
                {
                    "tool_name": "dataset_summary",
                    "arguments": {"values": [5, 15, 25]},
                },
            ],
        },
    )
    assert submit.status_code == 202
    job_id = submit.json()["job_id"]

    final_status = None
    for _ in range(20):
        poll = client.get(f"/api/v1/workflows/{job_id}")
        final_status = poll.json()
        if final_status["state"] in {"completed", "failed"}:
            break
        time.sleep(0.05)

    assert final_status is not None
    assert final_status["state"] == "completed"
    transformed = final_status["results"][0]["output"]["records"][0]
    assert transformed["record_id"] == "REC-0001"
    assert transformed["normalized_title"] == "AI Governance"
    assert transformed["authors"] == ["Dr. Tan"]
    assert transformed["tags"] == ["ai", "safety"]
    assert final_status["results"][1]["output"]["mean"] == 15.0


def test_bearer_hmac_token_auth_and_invalid_token_rejected() -> None:
    from agentic_platform.core.config import settings
    from agentic_platform.core.security import create_agent_token

    app = create_app()
    client = TestClient(app)

    valid_token = create_agent_token(
        "verified-agent", ["tools:read", "data:analyze"], settings.agent_hmac_secret
    )
    ok = client.post(
        "/api/v1/tools/dataset_summary/invoke",
        headers={"Authorization": f"Bearer {valid_token}"},
        json={"agent_id": "spoofed", "caller_scopes": [], "arguments": {"values": [1, 2]}},
    )
    assert ok.status_code == 200

    bad = client.post(
        "/api/v1/tools/dataset_summary/invoke",
        headers={"Authorization": "Bearer verified-agent:tools:tampered"},
        json={"agent_id": "spoofed", "caller_scopes": ["tools:read"], "arguments": {"values": [1, 2]}},
    )
    assert bad.status_code == 401

    bad_wf = client.post(
        "/api/v1/workflows",
        headers={"Authorization": "Bearer verified-agent:tools:tampered"},
        json={
            "agent_id": "spoofed",
            "caller_scopes": ["tools:read"],
            "steps": [{"tool_name": "text_transform", "arguments": {"text": "hi"}}],
        },
    )
    assert bad_wf.status_code == 401


def test_sandbox_blocks_path_traversal_and_forbidden_keys() -> None:
    app = create_app()
    client = TestClient(app)

    traversal = client.post(
        "/api/v1/tools/citation_lookup/invoke",
        json={
            "agent_id": "research-agent",
            "caller_scopes": ["tools:read", "research:search"],
            "arguments": {"topic": "../../etc/passwd"},
        },
    )
    assert traversal.status_code == 422

    proto = client.post(
        "/api/v1/tools/text_transform/invoke",
        json={
            "agent_id": "research-agent",
            "caller_scopes": ["tools:read"],
            "arguments": {"text": "hi", "__proto__": {"admin": True}},
        },
    )
    assert proto.status_code == 422


def test_rate_limiter_enforces_quota() -> None:
    app = create_app(rate_limit_requests=2)
    client = TestClient(app)

    payload = {
        "agent_id": "bursty-agent",
        "caller_scopes": ["tools:read"],
        "arguments": {"text": "hello"},
    }
    assert client.post("/api/v1/tools/text_transform/invoke", json=payload).status_code == 200
    assert client.post("/api/v1/tools/text_transform/invoke", json=payload).status_code == 200
    limited = client.post("/api/v1/tools/text_transform/invoke", json=payload)
    assert limited.status_code == 429


def test_mcp_server_lists_and_calls_tools() -> None:
    import json
    from mcp import types
    from agentic_platform.mcp.server import build_mcp_server

    server = build_mcp_server()

    async def _exercise() -> tuple[list[str], dict]:
        list_entry = server.get_request_handler("tools/list")
        call_entry = server.get_request_handler("tools/call")
        assert list_entry is not None
        assert call_entry is not None

        listed = await list_entry.handler(None, types.PaginatedRequestParams())
        tool_names = [t.name for t in listed.tools]

        called = await call_entry.handler(
            None,
            types.CallToolRequestParams(
                name="text_transform",
                arguments={"text": "  MCP   Integration ", "mode": "uppercase"},
            ),
        )
        payload = json.loads(called.content[0].text)
        return tool_names, payload

    names, output = asyncio.run(_exercise())
    assert "transform_research_records" in names
    assert output["transformed_text"] == "MCP INTEGRATION"
