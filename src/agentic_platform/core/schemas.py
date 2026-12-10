"""Pydantic v2 API contracts and JSON Schema definitions."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class SandboxTier(str, Enum):
    """Execution isolation policy for AI tool calls."""

    READ_ONLY = "read_only"
    RESTRICTED = "restricted"


class ToolDefinition(BaseModel):
    """Metadata and JSON Schema contract for a registered AI tool."""

    name: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,63}$")
    description: str = Field(..., min_length=5, max_length=500)
    input_schema: dict[str, Any]
    required_scopes: list[str] = Field(default_factory=list)
    sandbox_tier: SandboxTier = SandboxTier.READ_ONLY
    timeout_seconds: float = Field(default=5.0, gt=0.1, le=30.0)
    enabled: bool = True

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "dataset_summary",
                "description": "Compute count, min, max, mean, and median for numeric research data.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "values": {"type": "array", "items": {"type": "number"}, "minItems": 1}
                    },
                    "required": ["values"],
                    "additionalProperties": False,
                },
                "required_scopes": ["tools:read", "data:analyze"],
                "sandbox_tier": "read_only",
                "timeout_seconds": 3.0,
                "enabled": True,
            }
        }
    )


class ToolInvocationRequest(BaseModel):
    """Request payload for an AI agent invoking a backend tool."""

    agent_id: str = Field(..., min_length=1, max_length=100)
    caller_scopes: list[str] = Field(default_factory=list)
    arguments: dict[str, Any] = Field(default_factory=dict)
    correlation_id: str = Field(default_factory=lambda: str(uuid4()))

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "agent_id": "research-agent-01",
                "caller_scopes": ["tools:read", "data:analyze"],
                "arguments": {"values": [10, 20, 30, 40]},
            }
        }
    )


class ToolInvocationResponse(BaseModel):
    """Structured response returned after sandboxed tool execution."""

    tool_name: str
    correlation_id: str
    status: str
    output: dict[str, Any]
    duration_ms: float
    executed_at: datetime = Field(default_factory=utc_now)


class WorkflowStep(BaseModel):
    """Single step in an asynchronous AI data workflow."""

    tool_name: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,63}$")
    arguments: dict[str, Any] = Field(default_factory=dict)


class WorkflowJobRequest(BaseModel):
    """Request to queue an asynchronous multi-step workflow."""

    agent_id: str = Field(..., min_length=1, max_length=100)
    caller_scopes: list[str] = Field(default_factory=list)
    steps: list[WorkflowStep] = Field(..., min_length=1, max_length=10)
    parallel: bool = False

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "agent_id": "orchestrator-agent",
                "caller_scopes": ["tools:read", "data:transform", "data:analyze"],
                "parallel": True,
                "steps": [
                    {
                        "tool_name": "text_transform",
                        "arguments": {"text": "  Agentic   AI   Platform  ", "mode": "lowercase"},
                    },
                    {"tool_name": "dataset_summary", "arguments": {"values": [10, 20, 30]}},
                ],
            }
        }
    )


class WorkflowState(str, Enum):
    """Lifecycle states for an asynchronous workflow job."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class WorkflowJobStatus(BaseModel):
    """Current state and step results of an async workflow job."""

    job_id: str
    agent_id: str
    state: WorkflowState
    results: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class AuditEvent(BaseModel):
    """Immutable audit record for access control and tool execution."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = Field(default_factory=utc_now)
    agent_id: str
    tool_name: str
    correlation_id: str
    allowed: bool
    outcome: str
    detail: str
