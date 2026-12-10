# API Security, Access Control & Sandboxing — Architecture & Integration Guide

## Why It Appears in the Job Description
Public-sector AI platforms require strict **API security**, **access control**, and **sandboxing mechanisms** so LLM agents can only invoke authorized tools within bounded resource limits and with full auditability.

## How It Connects to the Core Solution
- **Integration Boundary**: [`src/agentic_platform/security.py`](../src/agentic_platform/security.py) implements `authorize_scopes`, `enforce_sandbox_policy`, and `AuditStore`, invoked on every call inside `ToolRegistry.invoke`.
- **Data Flow / Trigger**: In production, an API Gateway / OAuth2 middleware validates a signed JWT (`Authorization: Bearer <token>`), extracts verified `caller_scopes` and `agent_id`, and injects them into `ToolInvocationRequest` instead of trusting client-supplied claims.

## Production Design & Configuration

| Control Layer | Core Implementation (This Repo) | Production Hardening |
|---|---|---|
| **Authentication** | `agent_id` + `caller_scopes` in request model | OAuth 2.1 / OIDC JWT verification (RS256/ES256 JWKS) |
| **Authorization** | `authorize_scopes()` per-tool RBAC | Policy engine (OPA / Cedar) with ABAC & data classification tags |
| **Sandboxing** | `asyncio.wait_for()` timeout + payload size limits | Isolated microVMs / gVisor / ephemeral containers for code/tool execution |
| **Auditability** | Bounded in-memory `AuditStore` | Immutable append-only SIEM / CloudWatch / PostgreSQL audit stream |

## Best Practices
- **Derive Scopes Server-Side**: Always extract `caller_scopes` and `agent_id` from a verified OAuth2/JWT token at the API gateway—never trust scopes supplied inside an LLM prompt or untrusted request body.
- **Least-Privilege Per Tool**: Assign minimal `required_scopes` per tool (e.g., `tools:read` vs `data:analyze`) and deny by default when a scope is missing.
- **Defense Against Prompt Injection**: Enforce strict payload size limits, timeouts (`asyncio.wait_for`), and read-only sandbox tiers for untrusted inputs; use container/microVM isolation (gVisor/Firecracker) for arbitrary code execution.
- **Immutable Audit Logging**: Record `agent_id`, `correlation_id`, `tool_name`, `allowed`, and `outcome` for every attempt—both allowed and denied—to support forensics and compliance.

## Trade-offs & When to Introduce It
- **Keep in-process async sandboxing when**: Tools are pure Python business-logic or read-only API/DB queries with strict timeouts.
- **Adopt OS/container-level sandboxing (gVisor/Firecracker) when**: Agents execute untrusted code, shell commands, or arbitrary file transformations.
