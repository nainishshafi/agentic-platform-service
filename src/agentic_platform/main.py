"""FastAPI application composition root."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from agentic_platform import __version__
from agentic_platform.api import audit, system, tools, workflows
from agentic_platform.core.config import settings
from agentic_platform.core.security import AuditStore, SlidingWindowRateLimiter
from agentic_platform.tools.executor import ToolRegistry
from agentic_platform.workflows.manager import WorkflowManager


def create_app(rate_limit_requests: int | None = None) -> FastAPI:
    """Construct and wire the FastAPI application instance."""
    audit_store = AuditStore()
    rate_limiter = SlidingWindowRateLimiter(
        max_requests=(
            rate_limit_requests
            if rate_limit_requests is not None
            else settings.rate_limit_requests
        ),
        window_seconds=settings.rate_limit_window_seconds,
    )
    registry = ToolRegistry(audit_store=audit_store, rate_limiter=rate_limiter)
    workflow_manager = WorkflowManager(
        registry=registry, max_concurrency=settings.max_concurrent_workflow_steps
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        await workflow_manager.shutdown()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Backend REST API for Agentic AI tool registration, JSON Schema validation, "
            "HMAC token auth, rate limiting, sandboxed execution, and async workflows."
        ),
        lifespan=lifespan,
    )

    app.state.audit_store = audit_store
    app.state.rate_limiter = rate_limiter
    app.state.registry = registry
    app.state.workflow_manager = workflow_manager

    for router in (system.router, tools.router, workflows.router, audit.router):
        app.include_router(router)

    return app


app = create_app()
