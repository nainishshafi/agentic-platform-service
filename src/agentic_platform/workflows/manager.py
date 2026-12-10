"""Asynchronous multi-step AI workflow orchestrator with bounded concurrency."""

import asyncio
from collections import OrderedDict
from typing import Any
from uuid import uuid4

from agentic_platform.core.schemas import (
    ToolInvocationRequest,
    WorkflowJobRequest,
    WorkflowJobStatus,
    WorkflowState,
    WorkflowStep,
    utc_now,
)
from agentic_platform.tools.executor import ToolRegistry


class WorkflowNotFoundError(KeyError):
    """Raised when a requested workflow job ID does not exist."""


class WorkflowManager:
    """Runs multi-step tool pipelines asynchronously (sequential or bounded parallel)."""

    def __init__(
        self, registry: ToolRegistry, max_concurrency: int = 3, max_jobs: int = 1000
    ) -> None:
        self._registry = registry
        self._max_concurrency = max_concurrency
        self._max_jobs = max_jobs
        self._jobs: OrderedDict[str, WorkflowJobStatus] = OrderedDict()
        self._tasks: set[asyncio.Task[None]] = set()

    async def submit(self, request: WorkflowJobRequest) -> WorkflowJobStatus:
        """Queue a workflow job and schedule background execution."""
        job_id = str(uuid4())
        status = WorkflowJobStatus(
            job_id=job_id,
            agent_id=request.agent_id,
            state=WorkflowState.PENDING,
        )
        if len(self._jobs) >= self._max_jobs:
            self._jobs.popitem(last=False)
        self._jobs[job_id] = status
        task = asyncio.create_task(self._run_job(job_id, request))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return status

    def get_status(self, job_id: str) -> WorkflowJobStatus:
        """Retrieve current status for a workflow job."""
        if job_id not in self._jobs:
            raise WorkflowNotFoundError(f"Workflow job '{job_id}' not found.")
        return self._jobs[job_id]

    async def _execute_step(
        self, job_id: str, index: int, step: WorkflowStep, request: WorkflowJobRequest
    ) -> dict[str, Any]:
        """Invoke a single workflow step and format its result payload."""
        invocation = await self._registry.invoke(
            step.tool_name,
            ToolInvocationRequest(
                agent_id=request.agent_id,
                caller_scopes=request.caller_scopes,
                arguments=step.arguments,
                correlation_id=f"{job_id}:step-{index}",
            ),
        )
        return {
            "step": index,
            "tool_name": step.tool_name,
            "output": invocation.output,
            "duration_ms": invocation.duration_ms,
        }

    async def _run_job(self, job_id: str, request: WorkflowJobRequest) -> None:
        """Execute workflow steps sequentially or concurrently under a semaphore."""
        job = self._jobs[job_id]
        job.state = WorkflowState.RUNNING
        job.updated_at = utc_now()

        try:
            if request.parallel:
                semaphore = asyncio.Semaphore(self._max_concurrency)

                async def _bounded(idx: int, step: WorkflowStep) -> dict[str, Any]:
                    async with semaphore:
                        return await self._execute_step(job_id, idx, step, request)

                job.results = list(
                    await asyncio.gather(
                        *[_bounded(i, s) for i, s in enumerate(request.steps, start=1)]
                    )
                )
            else:
                for index, step in enumerate(request.steps, start=1):
                    job.results.append(await self._execute_step(job_id, index, step, request))
                    job.updated_at = utc_now()

            job.state = WorkflowState.COMPLETED
            job.updated_at = utc_now()
        except Exception as exc:  # noqa: BLE001 - capture step failure in job status
            job.state = WorkflowState.FAILED
            job.error = str(exc)
            job.updated_at = utc_now()

    async def shutdown(self, timeout: float = 5.0) -> None:
        """Wait briefly for active workflow tasks, cancelling any still running."""
        if not self._tasks:
            return
        pending = list(self._tasks)
        _, still_running = await asyncio.wait(pending, timeout=timeout)
        for task in still_running:
            task.cancel()
        if still_running:
            await asyncio.gather(*still_running, return_exceptions=True)
