"""Security audit-log routes."""

from fastapi import APIRouter, Depends, Query

from agentic_platform.api.deps import get_audit_store
from agentic_platform.core.schemas import AuditEvent
from agentic_platform.core.security import AuditStore

router = APIRouter(prefix="/api/v1/audit-logs", tags=["Security"])


@router.get("", response_model=list[AuditEvent])
async def get_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    audit_store: AuditStore = Depends(get_audit_store),
) -> list[AuditEvent]:
    """Retrieve recent security and tool-execution audit events."""
    return audit_store.list_events(limit=limit)
