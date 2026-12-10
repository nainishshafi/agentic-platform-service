"""Async tool registry, JSON Schema validation, and sandboxed execution."""

import asyncio
import time
from collections.abc import Iterable
from typing import Any

import jsonschema

from agentic_platform.core.schemas import (
    ToolDefinition,
    ToolInvocationRequest,
    ToolInvocationResponse,
)
from agentic_platform.core.security import (
    AuditStore,
    AuthorizationError,
    RateLimitExceededError,
    SandboxViolationError,
    SlidingWindowRateLimiter,
    authorize_scopes,
    enforce_sandbox_policy,
)
from agentic_platform.tools.builtin_tools import ToolHandler, load_default_tools


class ToolNotFoundError(KeyError):
    """Raised when a requested tool is not registered."""


class ToolValidationError(ValueError):
    """Raised when tool arguments fail JSON Schema validation."""


class ToolExecutionTimeoutError(TimeoutError):
    """Raised when a tool exceeds its sandboxed execution timeout."""


_ERROR_OUTCOMES: dict[type[Exception], tuple[bool, str]] = {
    RateLimitExceededError: (False, "rate_limited"),
    AuthorizationError: (False, "denied"),
    SandboxViolationError: (False, "sandbox_blocked"),
    ToolValidationError: (True, "validation_failed"),
    ToolExecutionTimeoutError: (True, "timeout"),
}


class ToolRegistry:
    """Registry and async sandboxed executor for AI-callable backend tools."""

    def __init__(
        self,
        audit_store: AuditStore,
        rate_limiter: SlidingWindowRateLimiter | None = None,
        initial_tools: Iterable[tuple[ToolDefinition, ToolHandler]] | None = None,
    ) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self._handlers: dict[str, ToolHandler] = {}
        self._audit = audit_store
        self._rate_limiter = rate_limiter
        tools_to_register = load_default_tools() if initial_tools is None else initial_tools
        for definition, handler in tools_to_register:
            self.register(definition, handler)

    def register(self, definition: ToolDefinition, handler: ToolHandler | None = None) -> None:
        """Register a tool definition and optional async handler."""
        self._tools[definition.name] = definition
        if handler is not None:
            self._handlers[definition.name] = handler
        elif definition.name not in self._handlers:
            async def _echo_handler(args: dict[str, Any]) -> dict[str, Any]:
                return {"echo": args, "note": "Custom registered schema-validated tool."}

            self._handlers[definition.name] = _echo_handler

    def list_tools(self) -> list[ToolDefinition]:
        """Return all registered tool definitions."""
        return list(self._tools.values())

    def get_tool(self, name: str) -> ToolDefinition:
        """Fetch a tool definition or raise ToolNotFoundError."""
        if name not in self._tools:
            raise ToolNotFoundError(f"Tool '{name}' is not registered.")
        return self._tools[name]

    def _validate_invocation(self, tool: ToolDefinition, request: ToolInvocationRequest) -> None:
        """Enforce rate limits, RBAC scopes, sandbox policy, and JSON Schema."""
        if self._rate_limiter is not None:
            self._rate_limiter.check_and_record(request.agent_id)
        authorize_scopes(request.caller_scopes, tool.required_scopes)
        enforce_sandbox_policy(tool, request.arguments)
        try:
            jsonschema.validate(instance=request.arguments, schema=tool.input_schema)
        except jsonschema.ValidationError as exc:
            raise ToolValidationError(exc.message) from exc

    async def invoke(
        self, tool_name: str, request: ToolInvocationRequest
    ) -> ToolInvocationResponse:
        """Validate and execute a registered tool inside an async timeout sandbox."""
        tool = self.get_tool(tool_name)
        allowed, outcome, detail = True, "success", ""
        start = time.perf_counter()

        try:
            self._validate_invocation(tool, request)
            handler = self._handlers[tool_name]
            try:
                output = await asyncio.wait_for(
                    handler(request.arguments), timeout=tool.timeout_seconds
                )
            except TimeoutError as exc:
                raise ToolExecutionTimeoutError(
                    f"Tool '{tool_name}' exceeded {tool.timeout_seconds}s timeout."
                ) from exc

            duration_ms = round((time.perf_counter() - start) * 1000, 3)
            detail = f"Executed in {duration_ms}ms"
            return ToolInvocationResponse(
                tool_name=tool_name,
                correlation_id=request.correlation_id,
                status="success",
                output=output,
                duration_ms=duration_ms,
            )
        except tuple(_ERROR_OUTCOMES) as exc:
            allowed, outcome = _ERROR_OUTCOMES[type(exc)]
            detail = str(exc)
            raise
        finally:
            self._audit.record(
                agent_id=request.agent_id,
                tool_name=tool_name,
                correlation_id=request.correlation_id,
                allowed=allowed,
                outcome=outcome,
                detail=detail,
            )
