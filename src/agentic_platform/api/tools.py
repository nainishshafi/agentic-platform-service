"""Tool discovery, registration, and sandboxed invocation routes."""

from fastapi import APIRouter, Depends, Header, HTTPException, status

from agentic_platform.api.deps import apply_verified_token, get_registry
from agentic_platform.core.schemas import (
    ToolDefinition,
    ToolInvocationRequest,
    ToolInvocationResponse,
)
from agentic_platform.core.security import (
    AuthenticationError,
    AuthorizationError,
    RateLimitExceededError,
    SandboxViolationError,
)
from agentic_platform.tools.executor import (
    ToolExecutionTimeoutError,
    ToolNotFoundError,
    ToolRegistry,
    ToolValidationError,
)

router = APIRouter(prefix="/api/v1/tools", tags=["Tools"])

_TOOL_ERROR_STATUS: dict[type[Exception], int] = {
    AuthenticationError: status.HTTP_401_UNAUTHORIZED,
    ToolNotFoundError: status.HTTP_404_NOT_FOUND,
    AuthorizationError: status.HTTP_403_FORBIDDEN,
    RateLimitExceededError: status.HTTP_429_TOO_MANY_REQUESTS,
    ToolValidationError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    SandboxViolationError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ToolExecutionTimeoutError: status.HTTP_504_GATEWAY_TIMEOUT,
}


@router.get("", response_model=list[ToolDefinition])
async def list_tools(
    registry: ToolRegistry = Depends(get_registry),
) -> list[ToolDefinition]:
    """List all registered AI-callable tools and their JSON Schemas."""
    return registry.list_tools()


@router.post("", response_model=ToolDefinition, status_code=status.HTTP_201_CREATED)
async def register_tool(
    definition: ToolDefinition,
    registry: ToolRegistry = Depends(get_registry),
) -> ToolDefinition:
    """Register or update a tool contract."""
    registry.register(definition)
    return definition


@router.post("/{tool_name}/invoke", response_model=ToolInvocationResponse)
async def invoke_tool(
    tool_name: str,
    request: ToolInvocationRequest,
    authorization: str | None = Header(default=None),
    registry: ToolRegistry = Depends(get_registry),
) -> ToolInvocationResponse:
    """Invoke a registered tool with optional Bearer HMAC auth, RBAC, and sandboxing."""
    try:
        verified_request = apply_verified_token(authorization, request)
        return await registry.invoke(tool_name, verified_request)
    except tuple(_TOOL_ERROR_STATUS) as exc:
        raise HTTPException(
            status_code=_TOOL_ERROR_STATUS[type(exc)], detail=str(exc)
        ) from exc
