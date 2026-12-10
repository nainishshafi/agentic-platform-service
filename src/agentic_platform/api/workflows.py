"""Asynchronous multi-step workflow routes."""

from fastapi import APIRouter, Depends, Header, HTTPException, status

from agentic_platform.api.deps import apply_verified_token, get_workflow_manager
from agentic_platform.core.schemas import WorkflowJobRequest, WorkflowJobStatus
from agentic_platform.core.security import AuthenticationError
from agentic_platform.workflows.manager import WorkflowManager, WorkflowNotFoundError

router = APIRouter(prefix="/api/v1/workflows", tags=["Workflows"])


@router.post("", response_model=WorkflowJobStatus, status_code=status.HTTP_202_ACCEPTED)
async def submit_workflow(
    request: WorkflowJobRequest,
    authorization: str | None = Header(default=None),
    workflow_manager: WorkflowManager = Depends(get_workflow_manager),
) -> WorkflowJobStatus:
    """Queue a multi-step asynchronous AI workflow."""
    try:
        verified_request = apply_verified_token(authorization, request)
    except AuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    return await workflow_manager.submit(verified_request)


@router.get("/{job_id}", response_model=WorkflowJobStatus)
async def get_workflow_status(
    job_id: str,
    workflow_manager: WorkflowManager = Depends(get_workflow_manager),
) -> WorkflowJobStatus:
    """Fetch status and step outputs for a queued workflow."""
    try:
        return workflow_manager.get_status(job_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
