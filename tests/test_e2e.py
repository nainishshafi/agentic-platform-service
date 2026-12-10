"""End-to-end tests exercising the live FastAPI HTTP server and MCP stdio server."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agentic_platform.core.config import settings
from agentic_platform.core.security import create_agent_token

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC_DIR)
    return env


def test_e2e_fastapi_live_server() -> None:
    """Boot uvicorn in a real subprocess and exercise the full HTTP workflow."""
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "agentic_platform.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(PROJECT_ROOT),
        env=_subprocess_env(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        with httpx.Client(base_url=base_url, timeout=5.0) as client:
            for _ in range(30):
                try:
                    health = client.get("/health")
                    if health.status_code == 200:
                        break
                except httpx.ConnectError:
                    time.sleep(0.2)
            else:
                raise AssertionError("Live FastAPI server did not become ready in time.")

            root = client.get("/", follow_redirects=False)
            assert root.status_code == 307
            assert root.headers["location"] == "/docs"

            tools = client.get("/api/v1/tools")
            assert tools.status_code == 200
            assert len(tools.json()) == 4

            token = create_agent_token(
                "e2e-agent",
                ["tools:read", "data:analyze"],
                settings.agent_hmac_secret,
            )
            inv = client.post(
                "/api/v1/tools/dataset_summary/invoke",
                headers={"Authorization": f"Bearer {token}"},
                json={"agent_id": "ignored", "caller_scopes": [], "arguments": {"values": [2, 4, 6]}},
            )
            assert inv.status_code == 200
            assert inv.json()["output"]["mean"] == 4.0

            wf = client.post(
                "/api/v1/workflows",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "agent_id": "ignored",
                    "caller_scopes": [],
                    "parallel": True,
                    "steps": [
                        {
                            "tool_name": "text_transform",
                            "arguments": {"text": "  E2E   Live  ", "mode": "uppercase"},
                        }
                    ],
                },
            )
            assert wf.status_code == 202
            job_id = wf.json()["job_id"]

            status_body = None
            for _ in range(20):
                poll = client.get(f"/api/v1/workflows/{job_id}")
                assert poll.status_code == 200
                status_body = poll.json()
                if status_body["state"] in {"completed", "failed"}:
                    break
                time.sleep(0.05)

            assert status_body is not None
            assert status_body["state"] == "completed"
            assert status_body["results"][0]["output"]["transformed_text"] == "E2E LIVE"

            audit = client.get("/api/v1/audit-logs?limit=5")
            assert audit.status_code == 200
            assert any(ev["agent_id"] == "e2e-agent" for ev in audit.json())
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def test_e2e_mcp_stdio_server() -> None:
    """Spawn the MCP server over real stdio and execute tools via ClientSession."""

    async def _run() -> tuple[str, list[str], dict]:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "agentic_platform.mcp.server"],
            env=_subprocess_env(),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                tools = await session.list_tools()
                res = await session.call_tool("citation_lookup", {"topic": "sandbox"})
                return (
                    init.server_info.name,
                    [t.name for t in tools.tools],
                    json.loads(res.content[0].text),
                )

    server_name, tool_names, output = asyncio.run(_run())
    assert server_name == "agentic-platform-mcp"
    assert "citation_lookup" in tool_names
    assert output["total"] == 1
    assert output["matches"][0]["id"] == "RES-2026-01"
