# 0012: MLflow tracing in v1

Date: 2026-11-27 · Status: accepted

## Decision
Trace every document extraction, model call, retry, and check with MLflow, including tokens and cost. MLflow runs in Docker Compose. A dedicated OpenTelemetry GenAI exporter is deferred to v2 (MLflow 3 traces are OpenTelemetry-compatible).

## Consequences
- Fast to adopt; the author already knows MLflow.
- Any individual extraction can be debugged from its trace.
