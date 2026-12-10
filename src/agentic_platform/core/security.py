"""Access control, HMAC token verification, rate limiting, sandboxing, and audit logging."""

import hashlib
import hmac
import time
from collections import defaultdict, deque
from typing import Any

from agentic_platform.core.schemas import AuditEvent, SandboxTier, ToolDefinition

FORBIDDEN_KEYS = frozenset({"__proto__", "__class__", "__globals__", "constructor"})


class AuthenticationError(PermissionError):
    """Raised when an agent bearer token is malformed or has an invalid signature."""


class AuthorizationError(PermissionError):
    """Raised when an AI agent lacks required scopes for a tool."""


class SandboxViolationError(RuntimeError):
    """Raised when a tool call violates its sandbox policy."""


class RateLimitExceededError(RuntimeError):
    """Raised when an agent exceeds its per-window invocation quota."""


def _sign_payload(payload: str, secret: str) -> str:
    """Compute hex HMAC-SHA256 signature for an agent token payload."""
    return hmac.new(
        secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def create_agent_token(agent_id: str, scopes: list[str], secret: str) -> str:
    """Create an HMAC-SHA256 signed bearer token (`agent_id:scopes_csv:sig`)."""
    payload = f"{agent_id}:{','.join(scopes)}"
    return f"{payload}:{_sign_payload(payload, secret)}"


def verify_agent_token(authorization: str | None, secret: str) -> tuple[str, list[str]] | None:
    """Verify an `Authorization: Bearer <token>` header and return `(agent_id, scopes)`."""
    if authorization is None:
        return None
    if not authorization.startswith("Bearer "):
        raise AuthenticationError("Authorization header must use Bearer scheme.")
    token = authorization.removeprefix("Bearer ").strip()
    if ":" not in token:
        raise AuthenticationError("Malformed agent bearer token.")
    payload, provided_sig = token.rsplit(":", maxsplit=1)
    if ":" not in payload:
        raise AuthenticationError("Malformed agent bearer token.")
    agent_id, scopes_csv = payload.split(":", maxsplit=1)
    if not agent_id:
        raise AuthenticationError("Malformed agent bearer token.")
    expected_sig = _sign_payload(payload, secret)
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise AuthenticationError("Invalid agent bearer token signature.")
    scopes = [s for s in scopes_csv.split(",") if s]
    return agent_id, scopes


def authorize_scopes(caller_scopes: list[str], required_scopes: list[str]) -> None:
    """Verify the caller possesses every scope required by the tool."""
    caller_set = set(caller_scopes)
    missing = [scope for scope in required_scopes if scope not in caller_set]
    if missing:
        raise AuthorizationError(f"Missing required scopes: {', '.join(missing)}")


def _contains_unsafe_input(value: Any) -> str | None:
    """Recursively detect forbidden object keys or path-traversal sequences."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key in FORBIDDEN_KEYS:
                return f"Forbidden argument key '{key}' blocked by sandbox."
            nested = _contains_unsafe_input(item)
            if nested:
                return nested
    elif isinstance(value, list):
        for item in value:
            nested = _contains_unsafe_input(item)
            if nested:
                return nested
    elif isinstance(value, str) and ("../" in value or "..\\" in value):
        return "Path traversal sequence blocked by sandbox."
    return None


def enforce_sandbox_policy(tool: ToolDefinition, arguments: dict[str, Any]) -> None:
    """Apply payload size and unsafe-input guards based on the tool's sandbox tier."""
    if not tool.enabled:
        raise SandboxViolationError(f"Tool '{tool.name}' is currently disabled.")

    serialized_size = len(str(arguments))
    max_bytes = 16_384 if tool.sandbox_tier == SandboxTier.READ_ONLY else 32_768
    if serialized_size > max_bytes:
        raise SandboxViolationError(
            f"Arguments exceed sandbox limit ({serialized_size} > {max_bytes} chars)."
        )

    unsafe_reason = _contains_unsafe_input(arguments)
    if unsafe_reason:
        raise SandboxViolationError(unsafe_reason)


class SlidingWindowRateLimiter:
    """Per-agent sliding-window rate limiter using monotonic timestamps."""

    def __init__(self, max_requests: int = 60, window_seconds: float = 60.0) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, agent_id: str) -> None:
        """Record a call for `agent_id` or raise RateLimitExceededError."""
        now = time.monotonic()
        bucket = self._buckets[agent_id]
        cutoff = now - self._window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self._max_requests:
            raise RateLimitExceededError(
                f"Agent '{agent_id}' exceeded {self._max_requests} requests per {self._window_seconds}s."
            )
        bucket.append(now)


class AuditStore:
    """Bounded in-memory audit log for security and execution events."""

    def __init__(self, max_events: int = 1000) -> None:
        self._events: deque[AuditEvent] = deque(maxlen=max_events)

    def record(
        self,
        *,
        agent_id: str,
        tool_name: str,
        correlation_id: str,
        allowed: bool,
        outcome: str,
        detail: str,
    ) -> AuditEvent:
        """Append a structured audit event and return it."""
        event = AuditEvent(
            agent_id=agent_id,
            tool_name=tool_name,
            correlation_id=correlation_id,
            allowed=allowed,
            outcome=outcome,
            detail=detail,
        )
        self._events.append(event)
        return event

    def list_events(self, limit: int = 50) -> list[AuditEvent]:
        """Return the most recent audit events, newest first."""
        items = list(self._events)
        items.reverse()
        return items[:limit]
