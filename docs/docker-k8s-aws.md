# Docker, Kubernetes & AWS Deployment — Architecture & Integration Guide

## Why It Appears in the Job Description
The JD specifies **containerisation (e.g. Docker)**, **cloud platforms (e.g. AWS)**, and familiarity with **Kubernetes** for deploying scalable backend services in a public-sector digital platform.

## How It Connects to the Core Solution
- **Integration Boundary**: The FastAPI service exposes `GET /health` ([`src/agentic_platform/main.py`](../src/agentic_platform/main.py)) for Kubernetes liveness/readiness probes and loads all runtime settings from environment variables via `pydantic-settings` ([`src/agentic_platform/config.py`](../src/agentic_platform/config.py)).

## Production Design & Configuration

```mermaid
flowchart TB
    ALB["AWS Application Load Balancer / API Gateway"] --> EKS["AWS EKS (Kubernetes)"]
    subgraph EKS
        Pod1["agentic-platform-service Pod"]
        Pod2["agentic-platform-service Pod"]
    end
    Pod1 --> RDS["Amazon RDS (PostgreSQL)"]
    Pod2 --> RDS
    Pod1 --> SM["AWS Secrets Manager"]
```

Example multi-stage `Dockerfile` for the FastAPI service:

```dockerfile
FROM python:3.11-slim AS runtime
WORKDIR /app
COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./src/
ENV PYTHONPATH=/app/src
EXPOSE 8000
CMD ["uvicorn", "agentic_platform.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

## Best Practices
- **Lean, Non-Root Containers**: Use multi-stage `python:3.11-slim` builds, `--no-cache-dir`, and a non-root container user to minimize image size and attack surface.
- **Health Probes & Graceful Shutdown**: Wire Kubernetes `livenessProbe` and `readinessProbe` to `GET /health` and configure `terminationGracePeriodSeconds` so in-flight `asyncio` workflow tasks finish cleanly.
- **Externalized Secrets & Config**: Keep all config in environment variables (`pydantic-settings`) injected from AWS Secrets Manager / Parameter Store—never bake `.env` or credentials into images.
- **Autoscaling & Resource Limits**: Set explicit CPU/memory `requests` and `limits` on pods and pair HPA with structured JSON logging to CloudWatch for observability.

## Trade-offs & When to Introduce It
- **Keep local `uvicorn` when**: Developing features, running fast `pytest` suites, or iterating on API schemas.
- **Adopt Docker + EKS/ECS when**: Deploying to staging/production environments requiring horizontal autoscaling, zero-downtime rolling updates, and isolated VPC networking.
