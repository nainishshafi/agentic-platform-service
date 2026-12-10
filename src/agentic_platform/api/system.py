"""System and browser-redirect routes."""

from fastapi import APIRouter
from fastapi.responses import RedirectResponse

from agentic_platform import __version__
from agentic_platform.core.config import settings

router = APIRouter(tags=["System"])


@router.get("/", include_in_schema=False)
async def root_redirect() -> RedirectResponse:
    """Redirect browser root requests to interactive OpenAPI docs."""
    return RedirectResponse(url="/docs")


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Liveness probe endpoint."""
    return {"status": "ok", "service": settings.app_name, "version": __version__}
