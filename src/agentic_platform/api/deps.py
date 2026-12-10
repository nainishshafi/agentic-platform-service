"""Shared FastAPI dependencies and Bearer token verification helper."""

from typing import TypeVar

from fastapi import Request
from pydantic import BaseModel

from agentic_platform.core.config import settings
from agentic_platform.core.security import AuditStore, verify_agent_token
from agentic_platform.tools.executor import ToolRegistry
from agentic_platform.workflows.manager import WorkflowManager

_RequestT = TypeVar("_RequestT", bound=BaseModel)


def apply_verified_token(
    authorization: str | None,
    request: _RequestT,
    *,
    secret: str | None = None,
) -> _RequestT:
    """Override agent_id and caller_scopes when a valid Bearer token is provided."""
    hmac_secret = secret if secret is not None else settings.agent_hmac_secret
    verified = verify_agent_token(authorization, hmac_secret)
    if verified is None:
        return request
    agent_id, scopes = verified
    return request.model_copy(update={"agent_id": agent_id, "caller_scopes": scopes})


def get_registry(request: Request) -> ToolRegistry:
    return request.app.state.registry


def get_workflow_manager(request: Request) -> WorkflowManager:
    return request.app.state.workflow_manager


def get_audit_store(request: Request) -> AuditStore:
    return request.app.state.audit_store
